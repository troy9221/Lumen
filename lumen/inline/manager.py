"""Inline bot: forms, galleries, callbacks, BotFather token."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import time
from typing import Any, Optional, Union

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.types import (
    CallbackQuery,
    ChosenInlineResult,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery as AiogramInlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultGif,
    InlineQueryResultPhoto,
    InlineQueryResultVideo,
    InputTextMessageContent,
    LinkPreviewOptions,
    Message as AiogramMessage,
)
from telethon.errors import YouBlockedUserError
from telethon.tl.custom.message import Message
from telethon.tl.functions.contacts import UnblockRequest

from .. import utils
from .types import BotInlineCall, InlineCall, InlineMessage, InlineQuery

logger = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"(\d{8,}:[A-Za-z0-9_-]+)")


class Translator:
    _keys = {
        "inline.opening_form": " Opening form…",
        "inline.inline403": "<b>В этом чате нельзя отправлять inline</b>",
        "inline.invoke_failed": "<b>Не удалось открыть форму</b>",
    }

    def getkey(self, key: str) -> str:
        return self._keys.get(key, key)


class InlineManager:
    def __init__(self, client, db, allmodules):
        self._client = client
        self.client = client
        self._db = db
        self._allmodules = allmodules
        self.translator = getattr(allmodules, "translator", None) or Translator()
        allmodules.translator = self.translator

        self._units: dict[str, dict] = {}
        self._custom_map: dict[str, dict] = {}
        self.fsm: dict[str, str] = {}
        self._web_auth_tokens: list[str] = []
        self._markup_ttl = 60 * 60 * 24
        self.init_complete = False
        self._token = (
            os.getenv("LUMEN_BOT_TOKEN")
            or db.get("lumen.inline", "bot_token", False)
            or db.get("hikka.inline", "bot_token", False)
        )
        self._me: Optional[int] = None
        self._name: str = "Lumen"
        self._dp: Optional[Dispatcher] = None
        self._task = None
        self.bot: Optional[Bot] = None
        self._bot: Optional[Bot] = None
        self.bot_id: Optional[int] = None
        self.bot_username: Optional[str] = None

    async def start(self):
        await self.register_manager()

    async def register_manager(self, after_break: bool = False, ignore_token_checks: bool = False):
        self._me = getattr(self._client, "tg_id", None)
        me = getattr(self._client, "hikka_me", None)
        if me is not None:
            self._name = getattr(me, "first_name", None) or "Lumen"
        if not ignore_token_checks:
            if not await self._assert_token():
                self.init_complete = False
                logger.warning("Inline bot token not configured")
                return False

        self.bot = Bot(token=self._token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
        self._bot = self.bot
        self._dp = Dispatcher()
        try:
            bot_me = await self.bot.get_me()
        except TelegramUnauthorizedError:
            logger.warning("Inline token expired, creating a new one")
            self._db.set("lumen.inline", "bot_token", None)
            self._token = None
            if not after_break:
                return await self.register_manager(True)
            self.init_complete = False
            return False

        self.bot_username = bot_me.username
        self.bot_id = bot_me.id
        self.init_complete = True

        with contextlib.suppress(Exception):
            msg = await self._client.send_message(self.bot_username, "/start lumen init")
            await asyncio.sleep(0.3)
            await self._client.delete_messages(self.bot_username, msg)

        self._dp.inline_query.register(self._inline_handler)
        self._dp.callback_query.register(self._callback_query_handler)
        self._dp.chosen_inline_result.register(self._chosen_inline_handler)
        self._dp.message.register(self._message_handler)
        self._task = asyncio.ensure_future(self._dp.start_polling(self.bot))
        logger.info("Inline bot @%s is up", self.bot_username)
        return True

    async def _assert_token(self, create_new_if_needed: bool = True) -> bool:
        if self._token:
            return True
        logger.info("Looking up BotFather token")
        try:
            entity = await self._client.get_entity("BotFather")
        except Exception:
            logger.exception("Can't resolve @BotFather")
            return False
        try:
            async with self._client.conversation(entity, exclusive=False) as conv:
                try:
                    await asyncio.sleep(0.4)
                    sent = await conv.send_message("/token")
                except YouBlockedUserError:
                    await self._client(UnblockRequest(id=entity))
                    await asyncio.sleep(0.4)
                    sent = await conv.send_message("/token")
                response = await conv.get_response()
                await asyncio.sleep(0.2)
                with contextlib.suppress(Exception):
                    await sent.delete()
                    await response.delete()
                text = response.raw_text or ""
                match = TOKEN_RE.search(text)
                if match:
                    self._token = match.group(1)
                    self._db.set("lumen.inline", "bot_token", self._token)
                    return True
                if getattr(response, "reply_markup", None) and getattr(response.reply_markup, "rows", None):
                    button = response.reply_markup.rows[0].buttons[0]
                    await asyncio.sleep(0.4)
                    await conv.send_message(button.text)
                    token_msg = await conv.get_response()
                    match = TOKEN_RE.search(token_msg.raw_text or "")
                    with contextlib.suppress(Exception):
                        await token_msg.delete()
                    if match:
                        self._token = match.group(1)
                        self._db.set("lumen.inline", "bot_token", self._token)
                        return True
        except Exception:
            logger.exception("BotFather /token failed")
        return await self._create_bot() if create_new_if_needed else False

    async def _create_bot(self) -> bool:
        uid = utils.rand(6).lower()
        username = f"lumen_{uid}_bot"
        try:
            async with self._client.conversation("BotFather", exclusive=False) as conv:
                await asyncio.sleep(0.4)
                await conv.send_message("/newbot")
                await conv.get_response()
                await asyncio.sleep(0.4)
                await conv.send_message(f"Lumen of {self._name}"[:64])
                await conv.get_response()
                await asyncio.sleep(0.4)
                await conv.send_message(username)
                last = await conv.get_response()
                match = TOKEN_RE.search(last.raw_text or "")
                if not match:
                    logger.error("BotFather did not return a token: %s", last.raw_text)
                    return False
                self._token = match.group(1)
                self._db.set("lumen.inline", "bot_token", self._token)
                with contextlib.suppress(Exception):
                    await asyncio.sleep(0.3)
                    await conv.send_message("/setinline")
                    await conv.get_response()
                    await conv.send_message(f"@{username}")
                    await conv.get_response()
                    await conv.send_message("lumen")
                    await conv.get_response()
                logger.info("Created inline bot @%s", username)
                return True
        except Exception:
            logger.exception("Can't create inline bot")
            return False

    def _normalize_markup(self, reply_markup):
        if isinstance(reply_markup, dict):
            return [[reply_markup]]
        if isinstance(reply_markup, list) and any(isinstance(i, dict) for i in reply_markup):
            return [reply_markup]
        return reply_markup or []

    def _validate_markup(self, buttons):
        if buttons is None:
            return []
        if not isinstance(buttons, (list, dict)):
            return []
        return self._normalize_markup(buttons)

    def sanitise_text(self, text: str) -> str:
        return re.sub(r"</?emoji.*?>", "", str(text or ""))

    def _generate_markup(self, markup_obj=None) -> Optional[InlineKeyboardMarkup]:
        if not markup_obj:
            return None
        if isinstance(markup_obj, InlineKeyboardMarkup):
            return markup_obj
        map_ = self._units[markup_obj]["buttons"] if isinstance(markup_obj, str) else markup_obj
        map_ = self._normalize_markup(map_)
        keyboard = []
        for row in map_:
            line = []
            for button in row:
                if not isinstance(button, dict):
                    continue
                if "callback" in button and "_callback_data" not in button:
                    button["_callback_data"] = utils.rand(24)
                    self._custom_map[button["_callback_data"]] = {
                        "handler": button["callback"],
                        "args": button.get("args") or [],
                        "kwargs": button.get("kwargs") or {},
                    }
                if "url" in button:
                    line.append(InlineKeyboardButton(text=button["text"], url=button["url"]))
                elif "callback" in button or "data" in button:
                    line.append(
                        InlineKeyboardButton(
                            text=button["text"],
                            callback_data=button.get("_callback_data") or button.get("data"),
                        )
                    )
                elif "input" in button:
                    query = button.setdefault("_switch_query", utils.rand(10))
                    line.append(
                        InlineKeyboardButton(
                            text=button["text"],
                            switch_inline_query_current_chat=query + " ",
                        )
                    )
                elif button.get("action") == "close":
                    data = utils.rand(24)
                    button["_callback_data"] = data
                    self._custom_map[data] = {"handler": self._close_unit_handler}
                    line.append(InlineKeyboardButton(text=button["text"], callback_data=data))
            if line:
                keyboard.append(line)
        return InlineKeyboardMarkup(inline_keyboard=keyboard) if keyboard else None

    generate_markup = _generate_markup

    async def _close_unit_handler(self, call: InlineCall):
        with contextlib.suppress(Exception):
            await call.edit("☑️")
        await call.unload()

    def _allowed(self, unit: dict, user_id: int) -> bool:
        if unit.get("disable_security"):
            return True
        allow = set(unit.get("always_allow") or [])
        allow.add(self._me)
        if unit.get("force_me"):
            return user_id == self._me
        return user_id in allow

    async def form(
        self,
        text: str,
        message: Union[Message, int],
        reply_markup=None,
        *,
        force_me: bool = False,
        always_allow=None,
        manual_security: bool = False,
        disable_security: bool = False,
        ttl: Optional[int] = None,
        on_unload=None,
        photo=None,
        gif=None,
        file=None,
        mime_type=None,
        video=None,
        location=None,
        audio=None,
        silent: bool = False,
        **kwargs,
    ):
        if not self.init_complete or not self.bot_username:
            if isinstance(message, Message):
                return await utils.answer(message, text)
            return False

        reply_markup = self._validate_markup(reply_markup or [])
        unit_id = utils.rand(16)
        ready = asyncio.Event()
        self._units[unit_id] = {
            "type": "form",
            "text": self.sanitise_text(text),
            "buttons": reply_markup,
            "caller": message,
            "uid": unit_id,
            "on_unload": on_unload,
            "future": ready,
            "force_me": force_me,
            "disable_security": disable_security,
            "always_allow": always_allow or [],
            **({"photo": photo} if photo else {}),
            **({"gif": gif} if gif else {}),
            **({"video": video} if video else {}),
            **({"ttl": time.time() + ttl} if ttl else {}),
        }
        try:
            results = await self._client.inline_query(self.bot_username, unit_id)
            chat = utils.get_chat_id(message) if isinstance(message, Message) else message
            sent = await results[0].click(
                chat,
                reply_to=getattr(message, "reply_to_msg_id", None) if isinstance(message, Message) else None,
            )
        except Exception:
            logger.exception("Can't send inline form")
            self._units.pop(unit_id, None)
            if isinstance(message, Message):
                await utils.answer(message, self.translator.getkey("inline.invoke_failed"))
            return False

        with contextlib.suppress(Exception):
            await asyncio.wait_for(ready.wait(), timeout=8)

        self._units[unit_id]["chat"] = utils.get_chat_id(sent) if sent else None
        self._units[unit_id]["message_id"] = getattr(sent, "id", None)
        if isinstance(message, Message) and message.out:
            with contextlib.suppress(Exception):
                await message.delete()
        return InlineMessage(self, unit_id, self._units[unit_id].get("inline_message_id"))

    async def gallery(self, message, caption: str = "", photos=None, **kwargs):
        photos = photos or []
        if photos:
            first = photos[0] if isinstance(photos[0], str) else getattr(photos[0], "url", None)
            return await self.form(caption or " ", message, photo=first, **kwargs)
        return await self.form(caption or "gallery", message, **kwargs)

    async def list(self, message, strings=None, **kwargs):
        strings = strings or []
        text = "\n".join(str(item) for item in strings[:30]) or "—"
        return await self.form(text, message, **kwargs)

    async def query(self, *args, **kwargs):
        return None

    def ssplit(self, text: str, *args, **kwargs):
        return [text]

    async def _invoke_unit(self, unit_id: str, message):
        results = await self._client.inline_query(self.bot_username, unit_id)
        chat = utils.get_chat_id(message) if isinstance(message, Message) else message
        return await results[0].click(chat)

    async def _inline_handler(self, inline_query: AiogramInlineQuery):
        query = inline_query.query or ""
        if query in self._units and self._units[query]["type"] == "form":
            form = self._units[query]
            markup = self.generate_markup(form["uid"])
            if form.get("photo"):
                await inline_query.answer(
                    [
                        InlineQueryResultPhoto(
                            id=utils.rand(16),
                            photo_url=form["photo"],
                            thumbnail_url=form["photo"],
                            caption=form.get("text"),
                            parse_mode="HTML",
                            reply_markup=markup,
                        )
                    ],
                    cache_time=0,
                )
                return
            if form.get("gif"):
                await inline_query.answer(
                    [
                        InlineQueryResultGif(
                            id=utils.rand(16),
                            gif_url=form["gif"],
                            thumbnail_url=form["gif"],
                            caption=form.get("text"),
                            parse_mode="HTML",
                            reply_markup=markup,
                        )
                    ],
                    cache_time=0,
                )
                return
            if form.get("video"):
                await inline_query.answer(
                    [
                        InlineQueryResultVideo(
                            id=utils.rand(16),
                            video_url=form["video"],
                            thumbnail_url=form["video"],
                            title="Lumen",
                            mime_type="video/mp4",
                            caption=form.get("text"),
                            parse_mode="HTML",
                            reply_markup=markup,
                        )
                    ],
                    cache_time=0,
                )
                return
            await inline_query.answer(
                [
                    InlineQueryResultArticle(
                        id=utils.rand(16),
                        title="Lumen",
                        description="form",
                        input_message_content=InputTextMessageContent(
                            message_text=form.get("text") or "·",
                            parse_mode="HTML",
                            link_preview_options=LinkPreviewOptions(is_disabled=True),
                        ),
                        reply_markup=markup,
                    )
                ],
                cache_time=0,
            )
            return

        cmd = query.split()[0].lower() if query else ""
        handler = self._allmodules.inline_handlers.get(cmd)
        if handler:
            instance = InlineQuery(inline_query)
            try:
                result = await handler(instance)
            except Exception:
                logger.exception("inline handler crashed")
                await instance.e500()
                return
            if not result:
                return
            if isinstance(result, dict):
                result = [result]
            articles = []
            for res in result:
                articles.append(
                    InlineQueryResultArticle(
                        id=utils.rand(16),
                        title=self.sanitise_text(res.get("title") or "Lumen"),
                        description=self.sanitise_text(res.get("description") or ""),
                        input_message_content=InputTextMessageContent(
                            message_text=self.sanitise_text(res.get("message") or "·"),
                            parse_mode="HTML",
                            link_preview_options=LinkPreviewOptions(is_disabled=True),
                        ),
                        reply_markup=self.generate_markup(res.get("reply_markup")),
                    )
                )
            await inline_query.answer(articles, cache_time=0)
            return

        await inline_query.answer([], cache_time=5)

    async def _chosen_inline_handler(self, chosen: ChosenInlineResult):
        query = chosen.query or ""
        unit = self._units.get(query)
        if unit and isinstance(unit.get("future"), asyncio.Event):
            unit["inline_message_id"] = chosen.inline_message_id
            unit["future"].set()

    async def _callback_query_handler(self, call: CallbackQuery):
        data = call.data or ""
        mapped = self._custom_map.get(data)
        unit_id = None
        unit = {}
        for uid, candidate in self._units.items():
            for button in utils.array_sum(candidate.get("buttons") or []):
                if isinstance(button, dict) and button.get("_callback_data") == data:
                    unit_id = uid
                    unit = candidate
                    mapped = mapped or {
                        "handler": button.get("callback"),
                        "args": button.get("args") or [],
                        "kwargs": button.get("kwargs") or {},
                    }
                    break

        wrapper_cls = BotInlineCall if getattr(getattr(call, "message", None), "chat", None) else InlineCall
        wrapped = wrapper_cls(call, self, unit_id)

        if mapped and mapped.get("handler"):
            if unit and not self._allowed(unit, call.from_user.id):
                await call.answer("⛔️", show_alert=True)
                return
            try:
                await mapped["handler"](wrapped, *mapped.get("args", []), **mapped.get("kwargs", {}))
            except Exception:
                logger.exception("inline callback crashed")
                with contextlib.suppress(Exception):
                    await call.answer("Error", show_alert=True)
            return

        for func in list(self._allmodules.callback_handlers.values()):
            try:
                await func(wrapped)
            except Exception:
                logger.exception("module callback handler crashed")

        with contextlib.suppress(Exception):
            await call.answer()

    async def _message_handler(self, message: AiogramMessage):
        if getattr(message.chat, "type", None) != "private":
            return
        if (message.text or "") == "/start lumen init":
            return
        for mod in self._allmodules.modules:
            watcher = getattr(mod, "aiogram_watcher", None)
            if not watcher:
                continue
            try:
                await watcher(message)
            except Exception:
                logger.exception("aiogram_watcher crashed")

    async def _edit_unit(
        self,
        text: Optional[str] = None,
        reply_markup=None,
        *,
        photo=None,
        file=None,
        video=None,
        audio=None,
        gif=None,
        mime_type=None,
        unit_id=None,
        inline_message_id=None,
        chat_id=None,
        message_id=None,
        **kwargs,
    ) -> bool:
        if not self.bot:
            return False
        markup = self.generate_markup(reply_markup) if reply_markup is not None else None
        if unit_id and unit_id in self._units and reply_markup is not None:
            self._units[unit_id]["buttons"] = self._validate_markup(reply_markup)
            if text is not None:
                self._units[unit_id]["text"] = self.sanitise_text(text)
            markup = self.generate_markup(unit_id)
        try:
            if inline_message_id:
                await self.bot.edit_message_text(
                    text=self.sanitise_text(text or "·"),
                    inline_message_id=inline_message_id,
                    reply_markup=markup,
                    parse_mode="HTML",
                )
            elif chat_id and message_id:
                await self.bot.edit_message_text(
                    text=self.sanitise_text(text or "·"),
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=markup,
                    parse_mode="HTML",
                )
            return True
        except Exception:
            logger.debug("edit_unit failed", exc_info=True)
            return False

    async def _delete_unit_message(self, *_args, unit_id=None, chat_id=None, message_id=None, **kwargs) -> bool:
        unit = self._units.get(unit_id or "", {})
        chat_id = chat_id or unit.get("chat")
        message_id = message_id or unit.get("message_id")
        if chat_id and message_id:
            with contextlib.suppress(Exception):
                await self._client.delete_messages(chat_id, message_id)
        return await self._unload_unit(unit_id=unit_id)

    async def _unload_unit(self, *_args, unit_id=None, **kwargs) -> bool:
        unit = self._units.pop(unit_id, None) if unit_id else None
        if unit and callable(unit.get("on_unload")):
            with contextlib.suppress(Exception):
                result = unit["on_unload"]()
                if asyncio.iscoroutine(result):
                    await result
        return bool(unit)

    async def check_inline_security(self, *, func=None, user: int = 0) -> bool:
        return user == self._me
