from telethon.tl.custom.message import Message

from .. import loader, utils
from .. import __version_str__
from ..dragon import DragonModule


@loader.tds
class HelpMod(loader.Module):
    """Список модулей и справка по командам."""

    strings = {"name": "Help"}

    @loader.command()
    async def help(self, message: Message):
        """[модуль] — справка"""
        args = utils.get_args_raw(message).strip()
        prefix = self.get_prefix()
        if args:
            mod = self.lookup(args, include_dragon=True)
            if not mod:
                await utils.answer(message, f"<b>Модуль</b> <code>{utils.escape_html(args)}</code> <b>не найден</b>")
                return
            title = getattr(mod, "name", None) or mod.__class__.__name__
            lines = [f"<b>{utils.escape_html(str(title))}</b>"]
            doc = (mod.__doc__ or "").strip()
            if doc:
                lines.append(f"<i>{utils.escape_html(doc)}</i>")
            if isinstance(mod, DragonModule):
                for name, hint in (getattr(mod, "commands", {}) or {}).items():
                    lines.append(f"  <code>{prefix}{name}</code> — {utils.escape_html(str(hint))}")
            else:
                for name, fn in self.allmodules.commands.items():
                    if getattr(fn, "__self__", None) is mod:
                        hint = (fn.__doc__ or "").strip().split("\n")[0]
                        lines.append(f"  <code>{prefix}{name}</code> — {utils.escape_html(hint)}")
            await utils.answer(message, "\n".join(lines) or "Нет команд")
            return

        groups = []
        for mod in self.allmodules.modules:
            cmds = [
                name
                for name, fn in self.allmodules.commands.items()
                if getattr(fn, "__self__", None) is mod
            ]
            if not cmds:
                continue
            title = mod.strings.get("name", mod.__class__.__name__) if isinstance(mod.strings, dict) else mod.__class__.__name__
            groups.append(
                f"<b>{utils.escape_html(str(title))}</b>: "
                + ", ".join(f"<code>{prefix}{c}</code>" for c in sorted(set(cmds)))
            )
        header = f"<b>Lumen</b> <code>{__version_str__}</code> · префикс <code>{prefix}</code>\n"
        body = header + "\n".join(groups)
        dragons = getattr(self.allmodules, "dragon_modules", []) or []
        if dragons:
            body += "\n\n<b>Dragon / Pyro</b>: " + ", ".join(
                f"<code>{utils.escape_html(str(getattr(mod, 'name', mod)))}</code>" for mod in dragons
            )
        await utils.answer(message, body)

    @loader.command()
    async def mods(self, message: Message):
        """Список загруженных модулей"""
        names = []
        for mod in self.allmodules.modules:
            origin = getattr(mod, "origin", "?")
            tag = "core" if origin == "core" else "ext"
            title = mod.strings.get("name", mod.__class__.__name__) if isinstance(mod.strings, dict) else mod.__class__.__name__
            names.append(f"• <code>{utils.escape_html(str(title))}</code> <i>({tag})</i>")
        for mod in getattr(self.allmodules, "dragon_modules", []) or []:
            names.append(
                f"• <code>{utils.escape_html(str(getattr(mod, 'name', mod)))}</code> <i>(dragon)</i>"
            )
        await utils.answer(message, "<b>Модули</b>\n" + "\n".join(names))
