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
                "Совместимость: <i>Hikka · Heroku · native</i>\n"
                "Префикс: <code>{}</code>"
            ).format(
                __version_str__,
                utils.escape_html(me.first_name or ""),
                me.id,
                len(self.allmodules.modules),
                self.get_prefix(),
            ),
        )
