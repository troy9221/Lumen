"""Import aliases so Hikka and Heroku modules resolve against Telethon + Lumen."""

from __future__ import annotations

import sys
import types

_INSTALLED = False


def ensure_shims() -> None:
    global _INSTALLED
    if _INSTALLED:
        return

    import telethon
    from telethon import events, functions, hints, tl, utils as tl_utils
    from telethon.tl import custom, patched, types as tl_types

    from lumen import loader as lumen_loader
    from lumen import utils as lumen_utils
    from lumen import validators as lumen_validators

    from telethon import errors as tl_errors
    from telethon.tl import functions as tl_functions

    for alias in ("hikkatl", "herokutl"):
        sys.modules[alias] = telethon
        sys.modules[f"{alias}.tl"] = tl
        sys.modules[f"{alias}.tl.types"] = tl_types
        sys.modules[f"{alias}.types"] = tl_types
        sys.modules[f"{alias}.tl.custom"] = custom
        sys.modules[f"{alias}.tl.patched"] = patched
        sys.modules[f"{alias}.tl.custom.message"] = custom.message
        sys.modules[f"{alias}.tl.functions"] = tl_functions
        sys.modules[f"{alias}.events"] = events
        sys.modules[f"{alias}.utils"] = tl_utils
        sys.modules[f"{alias}.hints"] = hints
        sys.modules[f"{alias}.functions"] = functions
        sys.modules[f"{alias}.errors"] = tl_errors
        try:
            from telethon.extensions import html as html_ext

            sys.modules[f"{alias}.extensions"] = sys.modules[telethon.extensions.__name__]
            sys.modules[f"{alias}.extensions.html"] = html_ext
        except Exception:
            pass

    try:
        import pyrogram

        sys.modules["hikkapyro"] = pyrogram
        sys.modules["herokupyro"] = pyrogram
    except ImportError:
        pass

    def _pkg(name: str) -> types.ModuleType:
        pkg = sys.modules.get(name) or types.ModuleType(name)
        pkg.__path__ = []  # type: ignore[attr-defined]
        pkg.__package__ = name
        sys.modules[name] = pkg
        return pkg

    for root in ("hikka", "heroku"):
        pkg = _pkg(root)
        pkg.loader = lumen_loader
        pkg.utils = lumen_utils
        pkg.validators = lumen_validators
        sys.modules[f"{root}.loader"] = lumen_loader
        sys.modules[f"{root}.utils"] = lumen_utils
        sys.modules[f"{root}.validators"] = lumen_validators
        from lumen import types as lumen_types

        sys.modules[f"{root}.types"] = lumen_types
        pkg.types = lumen_types
        modules_pkg = _pkg(f"{root}.modules")
        modules_pkg.loader = lumen_loader
        modules_pkg.utils = lumen_utils
        inline_pkg = _pkg(f"{root}.inline")
        inline_types = types.ModuleType(f"{root}.inline.types")
        for name in (
            "InlineCall",
            "InlineQuery",
            "InlineMessage",
            "InlineUnit",
            "BotInlineCall",
            "BotInlineMessage",
            "BotMessage",
        ):
            setattr(inline_types, name, type(name, (), {}))
        sys.modules[f"{root}.inline.types"] = inline_types
        inline_pkg.types = inline_types

    _INSTALLED = True
