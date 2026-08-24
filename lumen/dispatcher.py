"""Route incoming messages to commands and watchers."""

from __future__ import annotations

import logging
import time

from telethon import events
from telethon.tl.custom.message import Message

from .loader import Modules

logger = logging.getLogger(__name__)


class _Security:
    def __init__(self, owner_id: int):
        self._owner = [owner_id] if owner_id else []

    async def check(self, message=None, func=None, user_id=None, inline_cmd=None) -> bool:
        if user_id in self._owner:
            return True
        return bool(message and getattr(message, "out", False))

    def get_flags(self, *_args, **_kwargs):
        return 1


class Dispatcher:
    def __init__(self, modules: Modules):
        self.modules = modules
        self._ratelimit: dict[int, float] = {}
        self.security = _Security(getattr(modules.client, "tg_id", 0))

    def install(self) -> None:
        self.modules.client.dispatcher = self
        self.modules.client.add_event_handler(self._on_message, events.NewMessage)
        self.modules.client.add_event_handler(self._on_message, events.MessageEdited)

    async def _on_message(self, event: events.NewMessage.Event):
        message: Message = event.message
        if not message:
            return

        handled = False
        text = message.raw_text or ""
        prefix = self.modules.get_prefix()
        if text.startswith(prefix) and message.out:
            body = text[len(prefix) :].strip()
            if body:
                command, _, _args = body.partition(" ")
                command = command.split("@", 1)[0].lower()
                handler = self.modules.commands.get(command)
                if handler:
                    now = time.monotonic()
                    last = self._ratelimit.get(id(handler), 0)
                    if now - last < 0.15:
                        return
                    self._ratelimit[id(handler)] = now
                    try:
                        await handler(message)
                    except Exception:
                        logger.exception("Command .%s crashed", command)
                        try:
                            await message.reply(
                                f"<b>Ошибка в команде</b> <code>{command}</code>",
                                parse_mode="html",
                            )
                        except Exception:
                            pass
                    handled = True

        if not handled:
            await self._run_watchers(message)
            await self._run_dragon(message)

    async def _run_watchers(self, message: Message):
        for watcher in list(self.modules.watchers):
            try:
                only_out = getattr(watcher, "out", False)
                if only_out and not message.out:
                    continue
                await watcher(message)
            except Exception:
                logger.exception("Watcher crashed")

    async def _run_dragon(self, message: Message):
        proxy = getattr(self.modules.client, "pyro_proxy", None)
        if not proxy:
            return
        try:
            await proxy.feed(message)
        except Exception:
            logger.exception("Dragon/Pyro handler crashed")
