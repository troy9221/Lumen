"""Discover, import and lifecycle-manage modules (native + Hikka/Heroku)."""

from __future__ import annotations

import importlib.util
import inspect
import logging
import sys
import types as pytypes
import uuid
from pathlib import Path
from typing import Optional

from . import types as ltypes
from . import validators
from .database import Database
from .types import InfiniteLoop, Module

logger = logging.getLogger(__name__)

RESERVED = {
    "client_ready",
    "config_complete",
    "internal_init",
    "on_unload",
    "on_dlmod",
    "strings",
    "config",
    "lookup",
    "invoke",
}


class Modules:
    def __init__(self, client, db: Database, inline, allclients: list | None = None):
        self.client = client
        self.db = db
        self.inline = inline
        self.allclients = allclients or [client]
        self.modules: list[Module] = []
        self.commands: dict = {}
        self.watchers: list = []
        self.aliases: dict = dict(db.get("lumen.loader", "aliases", {}) or {})

    def get_prefix(self) -> str:
        return str(self.db.get("lumen.loader", "prefix", ".") or ".")

    def lookup(self, name: str, include_dragon: bool = False):
        name_l = name.lower()
        for mod in self.modules:
            names = {
                mod.__class__.__name__.lower(),
                str(getattr(mod, "strings", {}).get("name", "")).lower(),
            }
            if name_l in names:
                return mod
        return None

    def register_module(self, instance: Module, *, origin: str = "core"):
        instance.allmodules = self
        instance.origin = origin
        instance.internal_init()
        if not hasattr(instance, "config") or instance.config is None:
            instance.config = ltypes.ModuleConfig()
        instance.config_complete()

        for loop in self._iter_loops(instance):
            loop.module_instance = instance
            if loop.autostart:
                loop.start()

        self.modules.append(instance)
        self._index()
        return instance

    def _iter_loops(self, instance):
        seen: set[int] = set()
        for obj in (instance, type(instance)):
            for value in vars(obj).values():
                if isinstance(value, InfiniteLoop) and id(value) not in seen:
                    seen.add(id(value))
                    yield value

    def _index(self):
        self.commands.clear()
        self.watchers.clear()
        for instance in self.modules:
            for name, method in inspect.getmembers(instance, predicate=callable):
                if name in RESERVED or name.startswith("_"):
                    continue
                if isinstance(method, InfiniteLoop):
                    continue
                if getattr(method, "is_command", False) or name.endswith("cmd"):
                    cmd = name[:-3] if name.endswith("cmd") and not getattr(method, "is_command", False) else name
                    cmd = getattr(method, "name", cmd) or cmd
                    self.commands[cmd.lower()] = method
                if getattr(method, "is_watcher", False) or name == "watcher":
                    self.watchers.append(method)
            # aliases
            for src, dst in list(self.aliases.items()):
                if dst in self.commands:
                    self.commands[src] = self.commands[dst]

    async def send_ready(self):
        for instance in list(self.modules):
            ready = getattr(instance, "client_ready", None)
            if not ready:
                continue
            try:
                spec = inspect.signature(ready)
                if len(spec.parameters) > 1:
                    await ready(self.client, self.db)
                else:
                    await ready()
            except Exception:
                logger.exception("client_ready failed in %s", instance.__class__.__name__)

    async def unload(self, name: str) -> bool:
        instance = self.lookup(name)
        if not instance:
            return False
        origin = getattr(instance, "origin", "")
        if origin == "core":
            raise ltypes.LoadError("Нельзя выгрузить встроенный модуль")
        try:
            await instance.on_unload()
        except Exception:
            logger.exception("on_unload")
        for loop in self._iter_loops(instance):
            loop.stop()
        self.modules.remove(instance)
        self._index()
        return True

    def load_file(self, path: Path, origin: str = "file") -> Module:
        path = Path(path)
        source = path.read_text(encoding="utf-8")
        return self.load_source(source, origin=str(path), filename=path.stem)

    def load_source(self, source: str, origin: str, filename: str) -> Module:
        from .compat import ensure_shims

        ensure_shims()
        uid = uuid.uuid4().hex[:8]
        mod_name = f"hikka.modules.lumen_{filename}_{uid}"
        spec = importlib.util.spec_from_loader(mod_name, loader=None)
        module = importlib.util.module_from_spec(spec) if spec is not None else pytypes.ModuleType(mod_name)
        module.__file__ = origin
        module.__package__ = "hikka.modules"
        sys.modules[mod_name] = module
        compiled = compile(source, origin, "exec")
        exec(compiled, module.__dict__)  # noqa: S102 — intentional module loader

        found = [
            obj
            for obj in module.__dict__.values()
            if inspect.isclass(obj) and issubclass(obj, Module) and obj is not Module
        ]
        if not found:
            raise ltypes.LoadError("В файле нет класса Module")

        instance = found[-1]()
        instance.__module_file__ = origin
        self.register_module(instance, origin=origin)
        return instance


# Facade that Hikka modules import as `loader`
tds = ltypes.tds
command = ltypes.command
command = command
watcher = ltypes.watcher
loop = ltypes.loop
inline_handler = ltypes.inline_handler
callback_handler = ltypes.callback_handler
owner = ltypes.owner
unrestricted = ltypes.unrestricted
sudo = ltypes.sudo
support = ltypes.support
group_admin = ltypes.group_admin
group_owner = ltypes.group_owner
group_member = ltypes.group_member
pm = ltypes.pm
inline_everyone = ltypes.inline_everyone
group_admin_add_admins = ltypes.group_admin_add_admins
group_admin_change_info = ltypes.group_admin_change_info
group_admin_ban_users = ltypes.group_admin_ban_users
group_admin_delete_messages = ltypes.group_admin_delete_messages
group_admin_pin_messages = ltypes.group_admin_pin_messages
group_admin_invite_users = ltypes.group_admin_invite_users

Module = ltypes.Module
ModuleConfig = ltypes.ModuleConfig
ConfigValue = ltypes.ConfigValue
LoadError = ltypes.LoadError
LoadError = LoadError
SelfUnload = ltypes.SelfUnload
SelfUnload = SelfUnload
StopLoop = ltypes.StopLoop
validators = validators
