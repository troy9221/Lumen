"""Owner-only shell."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os

from telethon.tl.custom.message import Message

from .. import loader, utils

logger = logging.getLogger(__name__)


def _hash_msg(message: Message) -> str:
    return f"{utils.get_chat_id(message)}/{message.id}"


@loader.tds
class TerminalMod(loader.Module):
    """Команды оболочки. Только владелец аккаунта."""

    strings = {"name": "Terminal"}

    def __init__(self):
        self.activecmds = {}

    @loader.command()
    async def terminalcmd(self, message: Message):
        """<команда> — выполнить в shell"""
        cmd = utils.get_args_raw(message)
        if not cmd:
            await utils.answer(message, "<b>Укажите команду</b>")
            return
        await self.run_command(message, cmd)

    @loader.command()
    async def aptcmd(self, message: Message):
        """<args> — apt (Linux)"""
        raw = utils.get_args_raw(message)
        sudo = ""
        with contextlib.suppress(AttributeError, OSError):
            if hasattr(os, "geteuid") and os.geteuid() != 0:
                sudo = "sudo -S "
        await self.run_command(message, f"{sudo}apt {raw} -y")

    async def run_command(self, message: Message, cmd: str):
        status = await utils.answer(
            message,
            f"<b>🕹 running</b>\n<code>{utils.escape_html(cmd)}</code>",
        )
        process = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=utils.get_base_dir(),
        )
        self.activecmds[_hash_msg(message)] = process
        stdout, stderr = await process.communicate()
        self.activecmds.pop(_hash_msg(message), None)
        out = (stdout or b"").decode(errors="replace")[-3000:]
        err = (stderr or b"").decode(errors="replace")[-1500:]
        text = (
            f"<b>🕹</b> <code>{utils.escape_html(cmd)}</code>\n"
            f"<b>code</b> <code>{process.returncode}</code>\n"
        )
        if out:
            text += f"<b>stdout</b>\n<code>{utils.escape_html(out)}</code>\n"
        if err:
            text += f"<b>stderr</b>\n<code>{utils.escape_html(err)}</code>"
        await utils.answer(status or message, text)

    @loader.command()
    async def terminatecmd(self, message: Message):
        """(реплай) — остановить процесс .terminal"""
        reply = await message.get_reply_message()
        if not reply:
            await utils.answer(message, "<b>Ответьте на вывод команды</b>")
            return
        proc = self.activecmds.get(_hash_msg(reply))
        if not proc:
            await utils.answer(message, "<b>Процесс не найден</b>")
            return
        force = "-f" in utils.get_args_raw(message)
        with contextlib.suppress(Exception):
            if force:
                proc.kill()
            else:
                proc.terminate()
        await utils.answer(message, "<b>Остановлено</b>")
