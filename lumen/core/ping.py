import time

from telethon.tl.custom.message import Message

from .. import loader, utils


@loader.tds
class PingMod(loader.Module):
    """Задержка до Telegram."""

    strings = {"name": "Ping"}

    @loader.command()
    async def ping(self, message: Message):
        """Проверка отклика"""
        started = time.perf_counter()
        msg = await utils.answer(message, "⚡️")
        ms = (time.perf_counter() - started) * 1000
        await utils.answer(msg or message, f"<b>Lumen pong</b> <code>{ms:.0f}ms</code>")
