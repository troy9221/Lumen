"""Shared helpers. Intentional overlap with Hikka/Heroku `utils` so modules work."""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import random
import re
import string
import time
from pathlib import Path
import shlex
from typing import Any, Iterable, List, Optional, Union
from urllib.parse import urlparse

from telethon.tl.custom.message import Message
from telethon.tl.functions.account import UpdateNotifySettingsRequest
from telethon.tl.functions.channels import CreateChannelRequest
from telethon.tl.types import InputPeerNotifySettings

_START = time.time()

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


async def answer(message: Message, response: Any, **kwargs) -> Optional[Message]:
    """Reply or edit, Hikka-style. File-like objects are sent as documents."""
    if message is None:
        return None
    kwargs.pop("reply_markup", None)
    kwargs.pop("disable_security", None)
    asfile = kwargs.pop("asfile", False)

    if not isinstance(response, str) or asfile:
        kwargs.pop("link_preview", None)
        kwargs.pop("parse_mode", None)
        caption = kwargs.pop("caption", "") or None
        try:
            if message.out:
                await message.delete()
        except Exception:
            logger.debug("delete before file send failed", exc_info=True)
        return await message.client.send_file(
            message.peer_id,
            response,
            caption=caption,
            reply_to=getattr(message, "reply_to_msg_id", None),
            **kwargs,
        )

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


async def asset_channel(
    client,
    title: str,
    description: str,
    *,
    channel: bool = False,
    silent: bool = False,
    archive: bool = False,
    invite_bot: bool = False,
    **kwargs,
):
    """Find or create a channel/supergroup by title (Hikka-compatible)."""
    async for dialog in client.iter_dialogs():
        if dialog.title == title:
            return dialog.entity, False
    created = await client(
        CreateChannelRequest(title, description, megagroup=not channel)
    )
    peer = created.chats[0]
    if silent:
        with contextlib.suppress(Exception):
            await dnd(client, peer, archive)
    elif archive:
        with contextlib.suppress(Exception):
            await client.edit_folder(peer, 1)
    return peer, True


async def dnd(client, peer, archive: bool = False) -> bool:
    try:
        await client(
            UpdateNotifySettingsRequest(
                peer=peer,
                settings=InputPeerNotifySettings(mute_until=2**31 - 1),
            )
        )
        if archive:
            await client.edit_folder(peer, 1)
        return True
    except Exception:
        logger.debug("dnd failed", exc_info=True)
        return False


def get_platform_name() -> str:
    return "Lumen"


def rand(length: int = 10) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(max(1, length)))


def check_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url))
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def get_base_dir() -> str:
    return str(Path(__file__).resolve().parent.parent)


def get_dir(mod: str) -> str:
    return str(Path(get_base_dir()) / mod)


def get_topic(message: Message) -> Optional[int]:
    reply = getattr(message, "reply_to", None)
    if reply is None:
        return None
    return getattr(reply, "reply_to_top_id", None) or getattr(reply, "forum_topic", None) or None


def array_sum(array: Iterable) -> list:
    out: list = []
    for row in array or []:
        if isinstance(row, (list, tuple)):
            out.extend(row)
        else:
            out.append(row)
    return out


def chunks(items, n: int):
    seq = list(items)
    return [seq[i : i + n] for i in range(0, len(seq), n)]


def uptime() -> int:
    return int(time.time() - _START)


def formatted_uptime() -> str:
    seconds = uptime()
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


async def run_sync(func, *args, **kwargs):
    """Run a blocking function in a thread (Hikka-compatible, awaitable)."""
    loop = asyncio.get_running_loop()
    if kwargs:
        return await loop.run_in_executor(None, lambda: func(*args, **kwargs))
    return await loop.run_in_executor(None, func, *args)


def get_entity_url(entity, /) -> str:
    username = getattr(entity, "username", None)
    if username:
        return f"https://t.me/{username}"
    entity_id = getattr(entity, "id", None)
    return f"tg://user?id={entity_id}" if entity_id else ""


def remove_html(text: str, escape: bool = False, keep_emojis: bool = False) -> str:
    cleaned = re.sub(r"<[^>]+>", "", str(text))
    return html.escape(cleaned) if escape else cleaned


def get_args_html(message: Message) -> str:
    text = getattr(message, "text", None) or getattr(message, "raw_text", "") or ""
    parts = str(text).split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


escape_html = escape_html
get_args_raw = get_args_raw
get_args = get_args
get_args_html = get_args_html
