from telethon.tl.custom.message import Message

from .. import __version_str__, loader, utils


@loader.tds
class InfoMod(loader.Module):
    """Информация о юзерботе."""

    strings = {"name": "Info"}

    @loader.command()
    async def info(self, message: Message):
        """О Lumen"""
        me = await self.client.get_me()
        await utils.answer(
            message,
            (
                "<b>Lumen</b> <code>{}</code>\n"
                "Владелец: <code>{}</code> (<code>{}</code>)\n"
                "Модулей: <code>{}</code>\n"
                "Inline: <code>{}</code>\n"
                "Совместимость: <i>Hikka · Heroku · Dragon/Pyro · native</i>\n"
                "Префикс: <code>{}</code>"
            ).format(
                __version_str__,
                utils.escape_html(me.first_name or ""),
                me.id,
                len(self.allmodules.modules) + len(getattr(self.allmodules, "dragon_modules", []) or []),
                "@" + self.inline.bot_username if getattr(self.inline, "init_complete", False) and self.inline.bot_username else "нет",
                self.get_prefix(),
            ),
        )
