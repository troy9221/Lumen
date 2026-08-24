"""Dragon / Pyrogram compatibility: load `@Client.on_message` modules via Telethon."""

from __future__ import annotations

import asyncio
import builtins
import importlib
import inspect
import logging
import os
import subprocess
import sys
import traceback
import types as pytypes
import typing
from types import SimpleNamespace

from . import __version_str__
from .database import Database

logger = logging.getLogger(__name__)

DRAGON_EMOJI = "🐲"

native_import = builtins.__import__
_PATCHED = False


class DragonModule:
    """Hikka-compatible wrapper around a Dragon/Pyrogram module."""

    strings = {"name": "Dragon"}

    def __init__(self):
        self.name = "Unknown"
        self.url = None
        self.commands = {}
        self.watchers = {}
        self.inline_handlers = {}
        self.callback_handlers = {}
        self.handlers = []
        self.origin = "dragon"

    async def client_ready(self, *args, **kwargs):
        pass

    async def on_unload(self):
        pass

    async def on_dlmod(self, *args, **kwargs):
        pass

    def config_complete(self):
        pass


class DragonDb:
    def __init__(self, db: Database):
        self.db = db

    def get(self, module: str, variable: str, default=None):
        return self.db.get(f"dragon.{module}", variable, default)

    def set(self, module: str, variable: str, value) -> bool:
        return self.db.set(f"dragon.{module}", variable, value)

    def get_collection(self, module: str) -> dict:
        return dict(super(Database, self.db).get(f"dragon.{module}", {}) or {})

    def remove(self, module: str, variable: str):
        bucket = dict(super(Database, self.db).get(f"dragon.{module}", {}) or {})
        value = bucket.pop(variable, None)
        super(Database, self.db).__setitem__(f"dragon.{module}", bucket)
        self.db.save()
        return value

    def close(self):
        pass


class DragonDbWrapper:
    def __init__(self, db: DragonDb):
        self.db = db


class ModulesHelpDict(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.notifier = None

    def append(self, obj: dict):
        module_name = list(obj.keys())[0]
        commands = {}
        for cmd in obj[module_name]:
            name = list(cmd.keys())[0]
            commands[name] = cmd[name]
        self[module_name] = commands

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        if self.notifier:
            self.notifier.notify(key, value)

    def get_notifier(self):
        return _Notifier(self)


class _Notifier:
    def __init__(self, modules_help: ModulesHelpDict):
        self.modules_help = modules_help
        self.cache = {}

    def __enter__(self):
        self.modules_help.notifier = self
        return self

    def __exit__(self, *_):
        self.modules_help.notifier = None

    def notify(self, key: str, value: dict):
        self.cache[key] = value

    @property
    def modname(self):
        return next(iter(self.cache), "Unknown")

    @property
    def commands(self):
        if self.modname not in self.cache:
            return {}
        return {
            (key.split()[0]): (
                ((key.split()[1] + " - ") if len(key.split()) > 1 else "") + value
            )
            for key, value in self.cache[self.modname].items()
        }


class DragonMisc:
    def __init__(self, client):
        self.client = client
        self.modules_help = ModulesHelpDict()
        self.requirements_list = []
        self.python_version = f"{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}"
        self.gitrepo = None
        self.commits_since_tag = 0
        self.userbot_version = __version_str__

    @property
    def prefix(self):
        return self.client.loader.get_prefix("dragon")


class DragonConfig:
    def __init__(self, client):
        self.api_id = client.api_id
        self.api_hash = client.api_hash
        self.db_type = ""
        self.db_url = ""
        self.db_name = ""
        self.test_server = False


class DragonScripts:
    def __init__(self, misc: DragonMisc):
        self.interact_with_to_delete = []
        self.misc = misc

    @staticmethod
    def text(message):
        return getattr(message, "text", None) or getattr(message, "caption", None)

    @staticmethod
    def restart():
        os.execl(sys.executable, sys.executable, "-m", "lumen", *sys.argv[1:])

    @staticmethod
    def format_exc(e: Exception, hint: str = None):
        traceback.print_exc()
        hint_text = f"\n\n<b>Hint: {hint}</b>" if hint else ""
        return f"<b>Error!</b>\n<code>{e.__class__.__name__}: {e}</code>" + hint_text

    @staticmethod
    def with_reply(func):
        async def wrapped(client, message):
            if not getattr(message, "reply_to_message", None):
                await message.edit("<b>Reply to message is required</b>")
            else:
                return await func(client, message)

        return wrapped

    def format_module_help(self, module_name: str):
        commands = self.misc.modules_help.get(module_name, {})
        lines = [f"{DRAGON_EMOJI} <b>Help for</b> <code>{module_name}</code>\n"]
        for command, desc in commands.items():
            lines.append(f"<code>{self.misc.prefix}{command}</code> — <i>{desc}</i>")
        return "\n".join(lines)

    def import_library(self, library_name: str, package_name: typing.Optional[str] = None):
        package_name = package_name or library_name
        self.misc.requirements_list.append(package_name)
        try:
            return importlib.import_module(library_name)
        except ImportError:
            completed = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "-q", package_name],
                check=False,
            )
            if completed.returncode != 0:
                raise RuntimeError(f"Failed to install {package_name}")
            return importlib.import_module(library_name)


class DragonCompat:
    def __init__(self, client):
        self.client = client
        self.db = DragonDbWrapper(DragonDb(client.loader.db))
        self.misc = DragonMisc(client)
        self.scripts = DragonScripts(self.misc)
        self.config = DragonConfig(client)


class ImportLock:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.current_client = None

    def __call__(self, client) -> "ImportLock":
        self.current_client = client
        return self

    async def __aenter__(self):
        await self.lock.acquire()

    async def __aexit__(self, *_):
        self.current_client = None
        self.lock.release()


import_lock = ImportLock()


def patched_import(name: str, *args, **kwargs):
    caller = inspect.currentframe().f_back
    caller_name = (caller.f_globals.get("__name__") if caller else "") or ""
    if name.startswith("utils") and caller_name.startswith("dragon"):
        if not import_lock.current_client:
            raise RuntimeError("Dragon client not set")
        rest = name.split(".", maxsplit=1)
        if len(rest) > 1 and rest[1] in {"db", "misc", "scripts", "config"}:
            return getattr(import_lock.current_client.dragon_compat, rest[1])
        raise ImportError(f"Unknown module {name}")
    if name.startswith("telethon"):
        return native_import("telethon" + name[8:], *args, **kwargs)
    return native_import(name, *args, **kwargs)


def apply_compat(client) -> None:
    global _PATCHED
    client.dragon_compat = DragonCompat(client)
    if not _PATCHED:
        builtins.__import__ = patched_import
        _PATCHED = True


class PyroMessage:
    """Duck-typed Pyrogram Message backed by a Telethon message."""

    def __init__(self, tl_message, client):
        self._tl = tl_message
        self._client = client
        self.text = tl_message.raw_text
        self.caption = tl_message.raw_text if tl_message.media else None
        self.id = tl_message.id
        self.message_id = tl_message.id
        self.outgoing = bool(tl_message.out)
        self.date = tl_message.date
        self.media = tl_message.media
        self.document = getattr(tl_message, "document", None)
        self.photo = getattr(tl_message, "photo", None)
        self.chat = SimpleNamespace(id=tl_message.chat_id, type="private")
        sender_id = tl_message.sender_id or 0
        self.from_user = SimpleNamespace(id=sender_id, is_self=bool(tl_message.out))
        self.reply_to_message = None

    @property
    def command(self):
        text = self.text or ""
        if not text:
            return None
        prefix = self._client.loader.get_prefix("dragon")
        if not text.startswith(prefix):
            return None
        body = text[len(prefix) :].strip()
        return body.split() if body else None

    async def edit(self, text, **kwargs):
        parse_mode = kwargs.pop("parse_mode", "html")
        return await self._tl.edit(text, parse_mode=parse_mode)

    async def reply(self, text, **kwargs):
        parse_mode = kwargs.pop("parse_mode", "html")
        return await self._tl.reply(text, parse_mode=parse_mode)

    async def delete(self, *args, **kwargs):
        await self._tl.delete()

    async def download(self, *args, **kwargs):
        return await self._tl.download_media(*args, **kwargs)


class PyroProxy:
    """Minimal Pyrogram Client stand-in that talks to Telethon."""

    def __init__(self, tl_client):
        self._tl = tl_client
        self.handlers: list[tuple] = []
        self.me = SimpleNamespace(id=getattr(tl_client, "tg_id", 0), is_self=True)

    async def start(self):
        self.me = await self._tl.get_me()
        return self

    async def stop(self):
        return None

    def add_handler(self, handler, group: int = 0):
        item = (handler, group)
        self.handlers.append(item)
        return item

    def remove_handler(self, handler, group: int = 0):
        self.handlers = [item for item in self.handlers if item[0] is not handler]

    async def feed(self, tl_message):
        wrapped = PyroMessage(tl_message, self._tl)
        reply = await tl_message.get_reply_message()
        if reply:
            wrapped.reply_to_message = PyroMessage(reply, self._tl)
        for handler, _group in list(self.handlers):
            callback = getattr(handler, "callback", handler)
            filters = getattr(handler, "filters", None)
            try:
                if filters is not None:
                    ok = filters(self, wrapped)
                    if inspect.isawaitable(ok):
                        ok = await ok
                    if not ok:
                        continue
                await callback(self, wrapped)
            except Exception:
                logger.exception("Dragon handler crashed")

    async def send_message(self, chat_id, text, **kwargs):
        return await self._tl.send_message(chat_id, text, parse_mode=kwargs.get("parse_mode", "html"))

    async def edit_message_text(self, chat_id, message_id, text, **kwargs):
        return await self._tl.edit_message(chat_id, message_id, text)

    async def delete_messages(self, chat_id, message_ids, **kwargs):
        if not isinstance(message_ids, (list, tuple)):
            message_ids = [message_ids]
        return await self._tl.delete_messages(chat_id, message_ids)

    async def send_photo(self, chat_id, photo, **kwargs):
        return await self._tl.send_file(chat_id, photo, caption=kwargs.get("caption"))

    async def send_document(self, chat_id, document, **kwargs):
        return await self._tl.send_file(chat_id, document, caption=kwargs.get("caption"))

    async def get_me(self):
        return await self._tl.get_me()

    async def get_chat(self, chat_id):
        return await self._tl.get_entity(chat_id)

    async def get_users(self, user_ids):
        return await self._tl.get_entity(user_ids)

    async def download_media(self, message, *args, **kwargs):
        tl = getattr(message, "_tl", message)
        return await self._tl.download_media(tl, *args, **kwargs)

    async def resolve_peer(self, peer):
        return await self._tl.get_input_entity(peer)


def is_dragon_source(source: str) -> bool:
    return "@Client.on_message" in source
