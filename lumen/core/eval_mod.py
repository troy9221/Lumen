"""Owner-only Python evaluator."""

from __future__ import annotations

import contextlib
import traceback

import telethon
from meval import meval
from telethon.tl.custom.message import Message

from .. import loader, utils

EXEC_TIMEOUT = 30


@loader.tds
class Evaluator(loader.Module):
    """Выполнение Python-кода. Только владелец аккаунта."""

    strings = {"name": "Evaluator"}

    @loader.command(alias="eval")
    async def e(self, message: Message):
        """<код> — выполнить Python"""
        code = utils.get_args_raw(message)
        if not code:
            await utils.answer(message, "<b>Укажите код</b>")
            return
        try:
            result = await meval(code, globals(), **await self.getattrs(message))
        except Exception:
            err = traceback.format_exc()
            await utils.answer(
                message,
                "<b>🚫 eval</b>\n<code>{}</code>\n\n<code>{}</code>".format(
                    utils.escape_html(code),
                    utils.escape_html(self.censor(err)),
                ),
            )
            return

        if callable(getattr(result, "stringify", None)):
            with contextlib.suppress(Exception):
                result = str(result.stringify())

        await utils.answer(
            message,
            "<b>🎬 eval</b>\n<code>{}</code>\n\n<b>📂 result</b>\n<code>{}</code>".format(
                utils.escape_html(code),
                utils.escape_html(self.censor(str(result))),
            ),
        )

    def censor(self, ret: str) -> str:
        me = getattr(self._client, "hikka_me", None)
        phone = getattr(me, "phone", None)
        if phone:
            ret = ret.replace(str(phone), "&lt;phone&gt;")
        token = self._db.get("lumen.inline", "bot_token", False) or self._db.get(
            "hikka.inline", "bot_token", False
        )
        if token:
            prefix, _, _rest = str(token).partition(":")
            ret = ret.replace(str(token), f"{prefix}:{'*' * 26}")
        with contextlib.suppress(Exception):
            saved = self._client.session.save()
            if saved:
                ret = ret.replace(str(saved), "StringSession(**************************)")
        return ret

    async def getattrs(self, message: Message) -> dict:
        reply = await message.get_reply_message()
        return {
            "message": message,
            "client": self._client,
            "reply": reply,
            "r": reply,
            "event": message,
            "chat": message.to_id,
            "hikkatl": telethon,
            "herokutl": telethon,
            "telethon": telethon,
            "utils": utils,
            "loader": loader,
            "c": self._client,
            "m": message,
            "lookup": self.lookup,
            "self": self,
            "db": self.db,
            "f": telethon.tl.functions,
        }
