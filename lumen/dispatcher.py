"""Route incoming messages to commands and watchers."""

from __future__ import annotations

import logging
import time

from telethon import events
from telethon.tl.custom.message import Message

from .loader import Modules

logger = logging.getLogger(__name__)


class Dispatcher:
    def __init__(self, modules: Modules):
        self.modules = modules
        self._ratelimit: dict[int, float] = {}

    def install(self) -> None:
        self.modules.client.add_event_handler(self._on_message, events.NewMessage)
        self.modules.client.add_event_handler(self._on_message, events.MessageEdited)

    async def _on_message(self, event: events.NewMessage.Event):
        message: Message = event.message
        if not message or not message.raw_text:
            await self._run_watchers(message)
            return

        prefix = self.modules.get_prefix()
        text = message.raw_text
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
                            await message.reply(f"<b>Ошибка в команде</b> <code>{command}</code>", parse_mode="html")
                        except Exception:
                            pass
                    return

        await self._run_watchers(message)

    async def _run_watchers(self, message: Message):
        for watcher in list(self.modules.watchers):
            try:
                only_out = getattr(watcher, "out", False)
                if only_out and not message.out:
                    continue
                await watcher(message)
            except Exception:
                logger.exception("Watcher crashed")
