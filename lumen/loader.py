"""Discover, import and lifecycle-manage modules (native + Hikka/Heroku)."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import inspect
import logging
import sys
import types as pytypes
import uuid
from pathlib import Path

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


def _callable_flag(obj, key: str, default=None):
    """Read decorator flags from a bound method or its underlying function."""
    for candidate in (obj, getattr(obj, "__func__", None)):
        if candidate is None:
            continue
        if hasattr(candidate, key):
            return getattr(candidate, key)
    return default


def _module_ids(instance) -> set[str]:
    ids = {instance.__class__.__name__.lower()}
    strings = getattr(instance, "strings", None)
    if isinstance(strings, dict) and strings.get("name"):
        ids.add(str(strings["name"]).lower().strip())
    return {item for item in ids if item and item != "unknown"}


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
        self.inline_handlers: dict = {}
        self.callback_handlers: dict = {}
        self.dragon_modules: list = []
        self.translator = None
        self.user_modules_dir = None

    def get_prefix(self, what: str | None = None) -> str:
        main = str(self.db.get("lumen.loader", "prefix", ".") or ".")
        if what == "dragon":
            return str(self.db.get("lumen.loader", "dragon_prefix") or main)
        return main

    def lookup(self, name: str, include_dragon: bool = False):
        name_l = name.lower()
        for mod in self.modules:
            names = {
                mod.__class__.__name__.lower(),
                str(getattr(mod, "strings", {}).get("name", "")).lower(),
            }
            if name_l in names:
                return mod
        if include_dragon:
            for mod in self.dragon_modules:
                if name_l in {str(getattr(mod, "name", "")).lower(), mod.__class__.__name__.lower()}:
                    return mod
        return None

    def register_module(self, instance: Module, *, origin: str = "core"):
        incoming = _module_ids(instance)
        for existing in list(self.modules):
            if getattr(existing, "origin", "") == "core":
                continue
            if incoming & _module_ids(existing):
                for loop in self._iter_loops(existing):
                    loop.stop()
                unload = getattr(existing, "on_unload", None)
                if unload and asyncio.iscoroutinefunction(unload):
                    with contextlib.suppress(RuntimeError):
                        asyncio.get_running_loop().create_task(existing.on_unload())
                with contextlib.suppress(ValueError):
                    self.modules.remove(existing)

        instance.allmodules = self
        instance.origin = origin
        instance.internal_init()
        if not hasattr(instance, "config") or instance.config is None:
            instance.config = ltypes.ModuleConfig()
        instance.config_complete()
        if isinstance(getattr(instance, "config", None), ltypes.ModuleConfig):
            saved = instance.db.get(instance.__class__.__name__, "__config__", {}) or {}
            instance.config._persist = None
            if isinstance(saved, dict):
                for key, value in saved.items():
                    with contextlib.suppress(Exception):
                        instance.config[key] = value
            instance.config._persist = (instance.db, instance.__class__.__name__)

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
        self.inline_handlers.clear()
        self.callback_handlers.clear()
        for instance in self.modules:
            for name, method in inspect.getmembers(instance, predicate=callable):
                if name in RESERVED or name.startswith("_"):
                    continue
                if isinstance(method, InfiniteLoop) or isinstance(
                    getattr(method, "__func__", None), InfiniteLoop
                ):
                    continue
                if _callable_flag(method, "is_command") or name.endswith("cmd"):
                    cmd = name[:-3] if name.endswith("cmd") else name
                    cmd = _callable_flag(method, "name") or cmd
                    self.commands[str(cmd).lower()] = method
                    alias = _callable_flag(method, "alias")
                    if alias:
                        aliases = [alias] if isinstance(alias, str) else list(alias)
                        for item in aliases:
                            self.commands[str(item).lower()] = method
                if _callable_flag(method, "is_watcher") or name == "watcher":
                    self.watchers.append(method)
                if _callable_flag(method, "is_inline_handler"):
                    self.inline_handlers[name.lower()] = method
                if _callable_flag(method, "is_callback_handler"):
                    self.callback_handlers[name.lower()] = method
            for src, dst in list(self.aliases.items()):
                if dst in self.commands:
                    self.commands[src] = self.commands[dst]

    async def send_ready(self):
        for instance in list(self.modules):
            await self.call_ready(instance)

    async def call_ready(self, instance):
        ready = getattr(instance, "client_ready", None)
        if not ready:
            return
        try:
            spec = inspect.signature(ready)
            if len(spec.parameters) > 1:
                await ready(self.client, self.db)
            else:
                await ready()
        except Exception:
            logger.exception("client_ready failed in %s", instance.__class__.__name__)

    async def unload(self, name: str) -> bool:
        instance = self.lookup(name, include_dragon=True)
        if not instance:
            return False
        from .dragon import DragonModule

        if isinstance(instance, DragonModule):
            return self.unload_dragon(instance)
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

    async def load_file(self, path: Path, origin: str = "file", status=None) -> Module:
        path = Path(path)
        source = path.read_text(encoding="utf-8")
        return await self.load_module(source, origin=str(path), filename=path.stem, status=status)

    async def load_module(self, source: str, origin: str, filename: str, status=None) -> Module:
        from .pipdeps import ensure_requirements, install_packages, pip_for_import_error

        installed = await ensure_requirements(source, status=status)
        try:
            instance = self.load_source(source, origin=origin, filename=filename)
        except ImportError as exc:
            extra = pip_for_import_error(exc)
            if not extra:
                raise ltypes.LoadError(str(exc)) from exc
            if status:
                await status(f"Не хватает <code>{extra}</code>, ставлю…")
            await install_packages([extra])
            failed = getattr(exc, "name", None)
            if failed:
                sys.modules.pop(str(failed), None)
            try:
                instance = self.load_source(source, origin=origin, filename=filename)
            except ImportError as exc2:
                raise ltypes.LoadError(
                    f"Пакет {extra} поставлен, но импорт не проходит: {exc2}"
                ) from exc2
            installed = list(installed) + [extra]
        if installed:
            instance.__installed_requires__ = installed
        return instance

    def load_source(self, source: str, origin: str, filename: str) -> Module:
        from .compat import ensure_shims
        from .dragon import is_dragon_source

        ensure_shims()
        if is_dragon_source(source):
            return self._load_dragon(source, origin, filename)

        uid = uuid.uuid4().hex[:8]
        mod_name = f"hikka.modules.lumen_{filename}_{uid}"
        spec = importlib.util.spec_from_loader(mod_name, loader=None)
        module = importlib.util.module_from_spec(spec) if spec is not None else pytypes.ModuleType(mod_name)
        module.__file__ = origin
        module.__package__ = "hikka.modules"
        sys.modules[mod_name] = module
        compiled = compile(source, origin, "exec")
        try:
            exec(compiled, module.__dict__)  # noqa: S102 — intentional module loader
        except Exception:
            sys.modules.pop(mod_name, None)
            raise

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

    def _load_dragon(self, source: str, origin: str, filename: str):
        from .dragon import DragonModule, PyroProxy, apply_compat, import_lock

        if not getattr(self.client, "pyro_proxy", None):
            self.client.pyro_proxy = PyroProxy(self.client)
            apply_compat(self.client)

        uid = uuid.uuid4().hex[:8]
        mod_name = f"dragon.modules.lumen_{filename}_{uid}"
        module = pytypes.ModuleType(mod_name)
        module.__file__ = origin
        module.__package__ = "dragon.modules"
        sys.modules[mod_name] = module
        import_lock.current_client = self.client
        try:
            with self.client.dragon_compat.misc.modules_help.get_notifier() as notifier:
                exec(compile(source, origin, "exec"), module.__dict__)  # noqa: S102
        finally:
            import_lock.current_client = None

        instance = DragonModule()
        instance.origin = origin
        instance.name = notifier.modname if notifier.modname != "Unknown" else filename
        instance.commands = notifier.commands
        instance.__module_file__ = origin
        self.register_dragon(module, instance)
        return instance

    def register_dragon(self, module, instance):
        for existing in list(self.dragon_modules):
            if existing.name == instance.name:
                self.unload_dragon(existing)
        instance.handlers = []
        proxy = self.client.pyro_proxy
        for _name, obj in vars(module).items():
            for handler, group in getattr(obj, "handlers", []) or []:
                try:
                    stored = proxy.add_handler(handler, group)
                    instance.handlers.append(stored)
                except Exception:
                    logger.exception("Can't add dragon handler %s", _name)
        self.dragon_modules.append(instance)
        return instance

    def unload_dragon(self, instance) -> bool:
        proxy = getattr(self.client, "pyro_proxy", None)
        if proxy:
            for handler, group in getattr(instance, "handlers", []) or []:
                with contextlib.suppress(Exception):
                    proxy.remove_handler(handler, group)
        if instance in self.dragon_modules:
            self.dragon_modules.remove(instance)
            return True
        return False

    async def invoke(self, command: str, message, args=None):
        handler = self.commands.get(command.lower())
        if not handler:
            raise KeyError(command)
        return await handler(message)


# Facade that Hikka modules import as `loader`
tds = ltypes.tds
command = ltypes.command
command = command
debug_method = ltypes.debug_method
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
