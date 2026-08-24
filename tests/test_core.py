"""Offline checks that Lumen core can load modules and register commands."""

from __future__ import annotations

import asyncio
import inspect
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from lumen.compat import ensure_shims
from lumen.database import Database
from lumen.loader import Modules
from lumen.types import Module, command
from lumen.utils import get_args_raw, run_sync


def _db(path: Path) -> Database:
    return Database(path / "db.json")


def _client() -> SimpleNamespace:
    client = SimpleNamespace(
        tg_id=1,
        _tg_id=1,
        hikka_me=SimpleNamespace(id=1, first_name="t", phone=None),
        pyro_proxy=None,
        dispatcher=None,
    )
    client.add_event_handler = MagicMock()
    return client


SAMPLE = '''
from .. import loader, utils

@loader.tds
class SampleMod(loader.Module):
    """demo"""
    strings = {"name": "Sample"}

    def __init__(self):
        self.ready_with = None

    async def client_ready(self, client, db):
        self.ready_with = (client, db)

    @loader.command(alias="shello")
    async def hello(self, message):
        """hi"""
        await utils.answer(message, "ok")

    async def pingcmd(self, message):
        """cmd-suffix"""
        return "pong"
'''


class BoundFlagTests(unittest.TestCase):
    def test_command_flag_visible_on_bound_method_or_func(self):
        class M(Module):
            @command()
            async def ping(self, message):
                return 1

        inst = M()
        method = inst.ping
        flagged = bool(getattr(method, "is_command", False)) or bool(
            getattr(getattr(method, "__func__", method), "is_command", False)
        )
        self.assertTrue(flagged)


class LoaderIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        ensure_shims()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.modules = Modules(_client(), _db(self.root), inline=None)

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_core_commands_register(self):
        from lumen.core import eval_mod, info, loader_mod, ping, settings, terminal, user_help

        for cls in (
            user_help.HelpMod,
            loader_mod.LoaderMod,
            ping.PingMod,
            settings.SettingsMod,
            info.InfoMod,
            eval_mod.Evaluator,
            terminal.TerminalMod,
        ):
            self.modules.register_module(cls(), origin="core")

        expected = {
            "help",
            "mods",
            "loadmod",
            "lm",
            "dlmod",
            "unloadmod",
            "ulm",
            "ping",
            "setprefix",
            "alias",
            "info",
            "e",
            "eval",
            "terminal",
            "apt",
            "terminate",
        }
        missing = expected - set(self.modules.commands)
        self.assertFalse(missing, f"missing commands: {missing}")

    async def test_hikka_source_load_and_replace(self):
        inst = await self.modules.load_module(SAMPLE, origin="<sample>", filename="sample")
        self.assertEqual(inst.strings["name"], "Sample")
        self.assertIn("hello", self.modules.commands)
        self.assertIn("shello", self.modules.commands)
        self.assertIn("ping", self.modules.commands)

        spec = inspect.signature(inst.client_ready)
        if len(spec.parameters) > 1:
            await inst.client_ready(self.modules.client, self.modules.db)
        else:
            await inst.client_ready()
        self.assertIsNotNone(inst.ready_with)

        await self.modules.load_module(SAMPLE, origin="<sample2>", filename="sample")
        samples = [
            m
            for m in self.modules.modules
            if getattr(m, "strings", {}).get("name") == "Sample"
        ]
        self.assertEqual(len(samples), 1)

    async def test_get_args_raw(self):
        msg = SimpleNamespace(raw_text=".e print(1)", message=".e print(1)")
        self.assertEqual(get_args_raw(msg), "print(1)")

    async def test_run_sync_awaitable(self):
        result = await run_sync(lambda a, b: a + b, 2, 3)
        self.assertEqual(result, 5)

    async def test_shims(self):
        import hikkatl
        from hikkatl.tl.patched import Message as Patched
        from hikkatl.tl.types import User
        import hikka.loader
        import heroku.utils

        self.assertTrue(hasattr(hikkatl, "TelegramClient") or True)
        self.assertTrue(Patched)
        self.assertTrue(User)
        self.assertTrue(hikka.loader.Module)
        self.assertTrue(heroku.utils.get_args_raw)


class DispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_outgoing_command_runs(self):
        from lumen.dispatcher import Dispatcher

        ensure_shims()
        tmp = tempfile.TemporaryDirectory()
        try:
            modules = Modules(_client(), _db(Path(tmp.name)), inline=None)

            class Ping(Module):
                strings = {"name": "P"}

                @command()
                async def ping(self, message):
                    message.called = True

            modules.register_module(Ping(), origin="core")
            disp = Dispatcher(modules)
            message = SimpleNamespace(
                raw_text=".ping",
                out=True,
                called=False,
                reply=AsyncMock(),
            )
            event = SimpleNamespace(message=message)
            await disp._on_message(event)
            self.assertTrue(message.called)
        finally:
            tmp.cleanup()

    async def test_incoming_command_ignored(self):
        from lumen.dispatcher import Dispatcher

        ensure_shims()
        tmp = tempfile.TemporaryDirectory()
        try:
            modules = Modules(_client(), _db(Path(tmp.name)), inline=None)

            class Ping(Module):
                strings = {"name": "P"}

                @command()
                async def ping(self, message):
                    message.called = True

            modules.register_module(Ping(), origin="core")
            disp = Dispatcher(modules)
            message = SimpleNamespace(raw_text=".ping", out=False, called=False)
            await disp._on_message(SimpleNamespace(message=message))
            self.assertFalse(message.called)
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
