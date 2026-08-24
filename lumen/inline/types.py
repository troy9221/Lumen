"""Inline types matching Hikka/Heroku `hikka.inline.types`."""

from __future__ import annotations

from typing import Any, Optional

from aiogram.types import CallbackQuery
from aiogram.types import InlineQuery as AiogramInlineQuery
from aiogram.types import InlineQueryResultArticle, InputTextMessageContent


class InlineUnit:
    """Mixin marker used by Hikka inline internals."""


class BotMessage:
    pass


class InlineMessage:
    def __init__(self, inline_manager, unit_id: str, inline_message_id: Optional[str]):
        self.inline_manager = inline_manager
        self.unit_id = unit_id
        self.inline_message_id = inline_message_id
        self._units = inline_manager._units
        self.form = (
            {"id": unit_id, **self._units[unit_id]} if unit_id in self._units else {}
        )

    async def edit(self, *args, **kwargs) -> "InlineMessage":
        kwargs.pop("unit_id", None)
        kwargs.pop("inline_message_id", None)
        await self.inline_manager._edit_unit(
            *args,
            unit_id=self.unit_id,
            inline_message_id=self.inline_message_id,
            **kwargs,
        )
        return self

    async def delete(self) -> bool:
        return await self.inline_manager._delete_unit_message(self, unit_id=self.unit_id)

    async def unload(self) -> bool:
        return await self.inline_manager._unload_unit(unit_id=self.unit_id)


class BotInlineMessage:
    def __init__(self, inline_manager, unit_id: str, chat_id: Optional[int], message_id: Optional[int]):
        self.inline_manager = inline_manager
        self.unit_id = unit_id
        self.chat_id = chat_id
        self.message_id = message_id
        self._units = inline_manager._units
        self.form = (
            {"id": unit_id, **self._units[unit_id]} if unit_id in self._units else {}
        )

    async def edit(self, *args, **kwargs):
        kwargs.pop("unit_id", None)
        kwargs.pop("message_id", None)
        kwargs.pop("chat_id", None)
        return await self.inline_manager._edit_unit(
            *args,
            unit_id=self.unit_id,
            chat_id=self.chat_id,
            message_id=self.message_id,
            **kwargs,
        )

    async def delete(self) -> bool:
        return await self.inline_manager._delete_unit_message(
            self,
            unit_id=self.unit_id,
            chat_id=self.chat_id,
            message_id=self.message_id,
        )

    async def unload(self, *args, **kwargs) -> bool:
        kwargs.pop("unit_id", None)
        return await self.inline_manager._unload_unit(*args, unit_id=self.unit_id, **kwargs)


class InlineCall(InlineMessage):
    def __init__(self, call: CallbackQuery, inline_manager, unit_id: Optional[str]):
        self.id = getattr(call, "id", None)
        self.from_user = getattr(call, "from_user", None)
        self.message = getattr(call, "message", None)
        self.inline_message_id = getattr(call, "inline_message_id", None)
        self.chat_instance = getattr(call, "chat_instance", None)
        self.data = getattr(call, "data", None)
        self.game_short_name = getattr(call, "game_short_name", None)
        self.original_call = call
        InlineMessage.__init__(self, inline_manager, unit_id or "", self.inline_message_id)

    async def answer(self, *args, **kwargs):
        return await self.original_call.answer(*args, **kwargs)


class BotInlineCall(BotInlineMessage):
    def __init__(self, call: CallbackQuery, inline_manager, unit_id: Optional[str]):
        self.id = getattr(call, "id", None)
        self.from_user = getattr(call, "from_user", None)
        self.message = getattr(call, "message", None)
        self.chat = getattr(call.message, "chat", None) if call.message else None
        self.chat_instance = getattr(call, "chat_instance", None)
        self.data = getattr(call, "data", None)
        self.original_call = call
        BotInlineMessage.__init__(
            self,
            inline_manager,
            unit_id or "",
            call.message.chat.id if call.message else None,
            call.message.message_id if call.message else None,
        )

    async def answer(self, *args, **kwargs):
        return await self.original_call.answer(*args, **kwargs)


class InlineQuery:
    def __init__(self, inline_query: AiogramInlineQuery):
        self.id = getattr(inline_query, "id", None)
        self.from_user = getattr(inline_query, "from_user", None)
        self.query = getattr(inline_query, "query", None)
        self.offset = getattr(inline_query, "offset", None)
        self.chat_type = getattr(inline_query, "chat_type", None)
        self.location = getattr(inline_query, "location", None)
        self.inline_query = inline_query
        parts = (inline_query.query or "").split(maxsplit=1)
        self.args = parts[1] if len(parts) > 1 else ""

    async def answer(self, results, *args, **kwargs):
        return await self.inline_query.answer(results, *args, **kwargs)

    @staticmethod
    def _get_res(title: str, description: str) -> list:
        return [
            InlineQueryResultArticle(
                id="err",
                title=title,
                description=description,
                input_message_content=InputTextMessageContent(
                    message_text="😶‍🌫️ <i>There is nothing here...</i>",
                    parse_mode="HTML",
                ),
            )
        ]

    async def e400(self):
        await self.answer(self._get_res("🚫 400", "Bad request"), cache_time=0)

    async def e403(self):
        await self.answer(self._get_res("🚫 403", "No permissions"), cache_time=0)

    async def e404(self):
        await self.answer(self._get_res("🚫 404", "No results"), cache_time=0)

    async def e426(self):
        await self.answer(self._get_res("🚫 426", "Update required"), cache_time=0)

    async def e500(self):
        await self.answer(self._get_res("🚫 500", "Internal error"), cache_time=0)
