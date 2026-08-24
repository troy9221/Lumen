from telethon.tl.custom.message import Message

from .. import loader, utils


@loader.tds
class SettingsMod(loader.Module):
    """Префикс и служебные настройки."""

    strings = {"name": "Settings"}

    @loader.command()
    async def setprefix(self, message: Message):
        """<символ> — сменить префикс команд"""
        prefix = utils.get_args_raw(message).strip()
        if not prefix or len(prefix) > 3:
            await utils.answer(message, "<b>Укажите короткий префикс, например</b> <code>.</code>")
            return
        if prefix[0].isalpha() or prefix[0].isdigit():
            await utils.answer(message, "<b>Префикс не должен начинаться с буквы или цифры</b>")
            return
        self._db.set("lumen.loader", "prefix", prefix)
        await utils.answer(message, f"<b>Префикс:</b> <code>{utils.escape_html(prefix)}</code>")

    @loader.command()
    async def alias(self, message: Message):
        """<короткое> <команда> — алиас"""
        args = utils.get_args(message)
        aliases = dict(self._db.get("lumen.loader", "aliases", {}) or {})
        if len(args) < 2:
            listing = ", ".join(f"{k}→{v}" for k, v in aliases.items()) or "нет"
            await utils.answer(message, f"<b>Алиасы:</b> {utils.escape_html(listing)}")
            return
        aliases[args[0].lower()] = args[1].lower()
        self._db.set("lumen.loader", "aliases", aliases)
        self.allmodules.aliases = aliases
        self.allmodules._index()
        await utils.answer(message, f"<b>Алиас</b> <code>{args[0]}</code> → <code>{args[1]}</code>")
