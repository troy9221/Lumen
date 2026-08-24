"""Shared helpers. Intentional overlap with Hikka/Heroku `utils` so modules work."""

from __future__ import annotations

import html
import logging
import shlex
from typing import Any, List, Optional, Union

from telethon.tl.custom.message import Message

logger = logging.getLogger(__name__)


def escape_html(text: Any) -> str:
    return html.escape(str(text), quote=True)


def get_chat_id(message: Message) -> int:
    return message.chat_id


def get_args_raw(message: Union[Message, str]) -> str:
    text = getattr(message, "raw_text", None) or getattr(message, "message", message) or ""
    if not isinstance(text, str):
        return ""
    parts = text.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


def get_args(message: Union[Message, str]) -> List[str]:
    raw = get_args_raw(message)
    if not raw:
        return []
    try:
        return [p for p in shlex.split(raw) if p]
    except ValueError:
        return raw.split()


def get_args_split_by(message: Union[Message, str], separator: str) -> List[str]:
    raw = get_args_raw(message)
    return [chunk.strip() for chunk in raw.split(separator) if chunk.strip()]


async def answer(message: Message, response: str, **kwargs) -> Optional[Message]:
    """Reply or edit, Hikka-style. Extra kwargs (reply_markup, asfile) are ignored if unsupported."""
    if message is None:
        return None
    kwargs.pop("reply_markup", None)
    kwargs.pop("asfile", None)
    kwargs.pop("disable_security", None)
    kwargs.setdefault("link_preview", False)
    parse_mode = kwargs.pop("parse_mode", "html")
    text = str(response)
    if len(text) > 4096:
        text = text[:4093] + "..."

    try:
        if message.out and not getattr(message, "fwd_from", None):
            return await message.edit(text, parse_mode=parse_mode, **kwargs)
    except Exception:
        logger.debug("edit failed, sending new message", exc_info=True)

    return await message.reply(text, parse_mode=parse_mode, **kwargs)


def get_platform_name() -> str:
    return "Lumen"


escape_html = escape_html
get_args_raw = get_args_raw
get_args = get_args
