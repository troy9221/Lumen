"""Module types, config, and Hikka-like decorators."""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import typing

from . import validators
from .database import Database

logger = logging.getLogger(__name__)


class LoadError(Exception):
    pass


class SelfUnload(Exception):
    pass


class SelfUnsuspend(Exception):
    pass


class StopLoop(Exception):
    pass


class ConfigValue:
    def __init__(
        self,
        option: str,
        default: typing.Any = None,
        doc: typing.Any = None,
        validator: typing.Any = None,
        **kwargs,
    ):
        self.option = option
        self.default = default
        self.doc = doc
        self.validator = validator
        self.value = default


class ModuleConfig(dict):
    def __init__(self, *values):
        super().__init__()
        self._values: dict[str, ConfigValue] = {}
        items = values
        if len(values) == 1 and isinstance(values[0], (list, tuple)):
            items = values[0]
        for item in items:
            if isinstance(item, ConfigValue):
                self._values[item.option] = item
                super().__setitem__(item.option, item.value)
            elif isinstance(item, (list, tuple)) and item:
                key = item[0]
                default = item[1] if len(item) > 1 else None
                cfg = ConfigValue(key, default, item[2] if len(item) > 2 else "")
                self._values[key] = cfg
                super().__setitem__(key, default)

    def getdoc(self, key: str) -> str:
        item = self._values.get(key)
        doc = getattr(item, "doc", "") if item else ""
        return doc() if callable(doc) else (doc or "")

    @property
    def config(self):
        return self._values

    def __setitem__(self, key, value):
        if key in self._values and self._values[key].validator:
            value = self._values[key].validator.validate(value)
        if key in self._values:
            self._values[key].value = value
        super().__setitem__(key, value)
        persist = getattr(self, "_persist", None)
        if persist:
            db, owner = persist
            db.set(owner, "__config__", dict(self))


class InfiniteLoop:
    def __init__(self, func, interval, autostart=False, wait_before=False, stop_clause=None):
        self.func = func
        self.interval = interval
        self.autostart = autostart
        self.wait_before = wait_before
        self.stop_clause = stop_clause
        self.status = False
        self.module_instance = None
        self._task = None

    def start(self, *args, **kwargs):
        if not self._task:
            self._task = asyncio.create_task(self._run())

    def stop(self, *args, **kwargs):
        self.status = False
        if self._task:
            self._task.cancel()
            self._task = None

    async def _run(self):
        self.status = True
        while self.status and self.module_instance:
            if self.wait_before:
                await asyncio.sleep(self.interval)
            try:
                await self.func(self.module_instance)
            except StopLoop:
                break
            except Exception:
                logger.exception("Loop crashed in %s", self.func)
            if not self.wait_before:
                await asyncio.sleep(self.interval)


def _mark(flag: str, *args, **kwargs):
    def decorator(func):
        setattr(func, flag, True)
        for key, value in kwargs.items():
            setattr(func, key, value)
        return func

    if args and callable(args[0]) and len(args) == 1 and not kwargs:
        return decorator(args[0])
    return decorator


def command(*args, **kwargs):
    return _mark("is_command", *args, **kwargs)


def watcher(*args, **kwargs):
    return _mark("is_watcher", *args, **kwargs)


def debug_method(*args, **kwargs):
    return _mark("is_debug_method", *args, **kwargs)


def inline_handler(*args, **kwargs):
    return _mark("is_inline_handler", *args, **kwargs)


def callback_handler(*args, **kwargs):
    return _mark("is_callback_handler", *args, **kwargs)


def loop(interval: int = 5, autostart: bool = False, wait_before: bool = False, stop_clause=None):
    def wrapped(func):
        return InfiniteLoop(func, interval, autostart, wait_before, stop_clause)

    return wrapped


def tds(cls):
    """Hikka @loader.tds — translatable docstrings (no-op, class returned as-is)."""
    return cls


def owner(func):
    func.security = "owner"
    return func


def unrestricted(func):
    func.security = "unrestricted"
    return func


# Deprecated Hikka security aliases
sudo = owner
support = owner
group_admin = owner
group_owner = owner
group_member = owner
pm = owner
inline_everyone = unrestricted
group_admin_add_admins = owner
group_admin_change_info = owner
group_admin_ban_users = owner
group_admin_delete_messages = owner
group_admin_pin_messages = owner
group_admin_invite_users = owner


class Module:
    """Base class for Lumen, Hikka and Heroku modules."""

    strings: dict = {"name": "Unknown"}

    def config_complete(self):
        pass

    async def client_ready(self, client=None, db=None):
        pass

    async def on_unload(self):
        pass

    async def on_dlmod(self, client=None, db=None):
        pass

    def internal_init(self):
        self.db = self.allmodules.db
        self._db = self.allmodules.db
        self.client = self.allmodules.client
        self._client = self.allmodules.client
        self.lookup = self.allmodules.lookup
        self.get_prefix = self.allmodules.get_prefix
        self.inline = self.allmodules.inline
        self.allclients = self.allmodules.allclients
        self.invoke = getattr(self.allmodules, "invoke", None)
        tg_id = getattr(self._client, "tg_id", None) or getattr(self._client, "_tg_id", 0)
        self.tg_id = tg_id
        self._tg_id = tg_id

    def get(self, key: str, default=None):
        return self._db.get(self.__class__.__name__, key, default)

    def set(self, key: str, value):
        return self._db.set(self.__class__.__name__, key, value)

    def pointer(self, key: str, default=None, item_type=None):
        return self._db.pointer(self.__class__.__name__, key, default, item_type)

    async def invoke(self, command: str, args=None, peer=None, message=None, edit: bool = False):
        return await self.allmodules.invoke(command, message or args)

    def name(self) -> str:
        return self.strings.get("name", self.__class__.__name__) if isinstance(self.strings, dict) else self.__class__.__name__


# Hikka / Heroku aliases
command = command
LoadError = LoadError
SelfUnload = SelfUnload
InfiniteLoop = InfiniteLoop
Library = Module
LibraryConfig = ModuleConfig

from .dragon import DragonModule  # noqa: E402
