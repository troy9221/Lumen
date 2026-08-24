"""Lightweight inline stub so Hikka modules that touch `self.inline` don't crash."""

from __future__ import annotations

import logging
from typing import Any, Optional

from telethon.tl.custom.message import Message

from . import utils

logger = logging.getLogger(__name__)


class InlineManager:
    def __init__(self, client):
        self.client = client
        self.bot = None
        self.bot_username = None
        self.init_complete = False
        self._units: dict[str, Any] = {}

    async def start(self):
        # Full inline bot is optional. Modules should tolerate init_complete=False.
        self.init_complete = False

    async def form(
        self,
        text: str,
        message: Optional[Message] = None,
        reply_markup=None,
        **kwargs,
    ):
        logger.debug("inline.form fallback (no inline bot configured)")
        if message is not None:
            return await utils.answer(message, text)
        return None

    async def gallery(self, *args, **kwargs):
        message = kwargs.get("message") or (args[1] if len(args) > 1 else None)
        caption = kwargs.get("caption") or kwargs.get("text") or ""
        if message is not None:
            return await utils.answer(message, caption or "gallery is not configured")
        return None

    async def query(self, *args, **kwargs):
        return None

    def ssplit(self, text: str, *args, **kwargs):
        return [text]
