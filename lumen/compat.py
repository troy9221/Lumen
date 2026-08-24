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
        from lumen.inline import types as lumen_inline_types
        import lumen.inline as lumen_inline

        sys.modules[f"{root}.inline"] = lumen_inline
        sys.modules[f"{root}.inline.types"] = lumen_inline_types
        inline_pkg.types = lumen_inline_types

    _patch_telethon_forum_api()
    _INSTALLED = True


def _patch_telethon_forum_api() -> None:
    """Forum methods moved channels → messages; ToggleForum gained `tabs`."""
    from telethon.tl.functions import channels as ch_fn
    from telethon.tl.functions import messages as msg_fn

    def _with_peer_alias(orig):
        class Compat(orig):
            def __init__(self, *args, **kwargs):
                if "channel" in kwargs and "peer" not in kwargs:
                    kwargs["peer"] = kwargs.pop("channel")
                super().__init__(*args, **kwargs)

        Compat.__name__ = orig.__name__
        Compat.__qualname__ = orig.__qualname__
        return Compat

    for name in ("GetForumTopicsRequest", "CreateForumTopicRequest", "EditForumTopicRequest"):
        if not hasattr(ch_fn, name) and hasattr(msg_fn, name):
            setattr(ch_fn, name, _with_peer_alias(getattr(msg_fn, name)))

    orig_toggle = ch_fn.ToggleForumRequest
    params = getattr(orig_toggle.__init__, "__code__", None)
    argcount = orig_toggle.__init__.__code__.co_argcount if params else 0
    # self + channel + enabled [+ tabs]
    if argcount >= 4 and getattr(orig_toggle, "_lumen_tabs_compat", None) is not True:

        class ToggleForumCompat(orig_toggle):
            def __init__(self, *args, **kwargs):
                if "tabs" not in kwargs:
                    if len(args) == 2:
                        args = (args[0], args[1], True)
                    else:
                        kwargs["tabs"] = True
                super().__init__(*args, **kwargs)

        ToggleForumCompat.__name__ = "ToggleForumRequest"
        ToggleForumCompat._lumen_tabs_compat = True
        ch_fn.ToggleForumRequest = ToggleForumCompat
