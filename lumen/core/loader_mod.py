from __future__ import annotations

import contextlib
import logging
from pathlib import Path

import aiohttp
from telethon.tl.custom.message import Message

from .. import loader, utils

logger = logging.getLogger(__name__)


@loader.tds
class LoaderMod(loader.Module):
    """Загрузка модулей Lumen / Hikka / Heroku."""

    strings = {"name": "Loader"}

    async def _save_and_load(self, source: str, filename: str, message: Message):
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in filename)
        if not safe.endswith(".py"):
            safe += ".py"
        dest = getattr(self.allmodules, "user_modules_dir", None)
        path = Path(dest or "data/modules") / safe
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")

        async def status(text: str) -> None:
            await utils.answer(message, f"<b>{text}</b>")

        try:
            inst = await self.allmodules.load_module(
                source,
                origin=str(path),
                filename=path.stem,
                status=status,
            )
            await self.allmodules.call_ready(inst)
            with contextlib.suppress(Exception):
                await inst.on_dlmod(self.client, self.db)
        except Exception as exc:
            logger.exception("load failed")
            await utils.answer(
                message,
                f"<b>Не удалось загрузить</b> <code>{utils.escape_html(safe)}</code>\n"
                f"<code>{utils.escape_html(str(exc))}</code>",
            )
            return
        name = inst.strings.get("name", inst.__class__.__name__) if isinstance(inst.strings, dict) else inst.__class__.__name__
        extra = ""
        installed = getattr(inst, "__installed_requires__", None) or []
        if installed:
            extra = (
                "\n<i>Поставлены пакеты:</i> "
                f"<code>{utils.escape_html(', '.join(installed))}</code>"
            )
        await utils.answer(
            message,
            f"<b>Модуль</b> <code>{utils.escape_html(str(name))}</code> <b>загружен</b>\n"
            f"<i>Совместимость: Lumen, Hikka, Heroku</i>"
            f"{extra}",
        )

    @loader.command()
    async def loadmod(self, message: Message):
        """Ответьте на .py или ссылку — поставить модуль"""
        raw = utils.get_args_raw(message).strip()
        reply = await message.get_reply_message()

        if raw.startswith("http://") or raw.startswith("https://"):
            async with aiohttp.ClientSession() as session:
                async with session.get(raw, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status != 200:
                        await utils.answer(message, f"<b>HTTP {resp.status}</b>")
                        return
                    source = await resp.text()
            filename = raw.rsplit("/", 1)[-1].split("?")[0] or "module.py"
            await self._save_and_load(source, filename, message)
            return

        if reply and reply.file and (reply.file.name or "").endswith(".py"):
            data = await reply.download_media(bytes)
            source = data.decode("utf-8", errors="replace")
            await self._save_and_load(source, reply.file.name, message)
            return

        if reply and reply.raw_text and "class" in reply.raw_text and "Module" in reply.raw_text:
            await self._save_and_load(reply.raw_text, "pasted.py", message)
            return

        await utils.answer(
            message,
            "<b>Как поставить модуль</b>\n"
            "• ответьте <code>.loadmod</code> на <code>.py</code> файл\n"
            "• <code>.loadmod https://.../mod.py</code>\n"
            "• модули Hikka и Heroku подхватываются через слой совместимости",
        )

    @loader.command()
    async def lm(self, message: Message):
        """Алиас .loadmod"""
        await self.loadmod(message)

    @loader.command()
    async def dlmod(self, message: Message):
        """<url> — скачать модуль по ссылке"""
        await self.loadmod(message)

    @loader.command()
    async def unloadmod(self, message: Message):
        """<имя> — выгрузить модуль"""
        name = utils.get_args_raw(message).strip()
        if not name:
            await utils.answer(message, "<b>Укажите имя модуля</b>")
            return
        try:
            ok = await self.allmodules.unload(name)
        except Exception as exc:
            await utils.answer(message, f"<code>{utils.escape_html(str(exc))}</code>")
            return
        if not ok:
            await utils.answer(message, "<b>Модуль не найден</b>")
            return
        await utils.answer(message, f"<b>Выгружен</b> <code>{utils.escape_html(name)}</code>")

    @loader.command()
    async def ulm(self, message: Message):
        """Алиас .unloadmod"""
        await self.unloadmod(message)
