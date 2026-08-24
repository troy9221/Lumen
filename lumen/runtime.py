"""Startup: login, load core + user modules, dispatch."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import SQLiteSession

from . import __version_str__
from .compat import ensure_shims
from .database import Database
from .dispatcher import Dispatcher
from .inline import InlineManager
from .loader import Modules

logger = logging.getLogger("lumen")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
USER_MODULES = DATA / "modules"
CONFIG_PATH = DATA / "config.json"


def _load_config() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    USER_MODULES.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def _save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


async def _login(client: TelegramClient) -> None:
    if await client.is_user_authorized():
        return

    print("\nLumen login")
    print("1) QR-код    2) Номер телефона")
    mode = input("Выбор [1/2]: ").strip() or "1"

    if mode == "1":
        qr = await client.qr_login()
        print(f"\nОткройте Telegram → Настройки → Устройства → подключите по QR:\n{qr.url}\n")
        try:
            await qr.wait()
        except SessionPasswordNeededError:
            password = input("Облачный пароль 2FA: ")
            await client.sign_in(password=password)
        return

    phone = input("Телефон (+7...): ").strip()
    await client.send_code_request(phone)
    code = input("Код из Telegram: ").strip()
    try:
        await client.sign_in(phone, code)
    except SessionPasswordNeededError:
        password = input("Облачный пароль 2FA: ")
        await client.sign_in(password=password)


def _core_modules():
    from .core import eval_mod, info, loader_mod, ping, settings, terminal, user_help

    return [
        user_help.HelpMod,
        loader_mod.LoaderMod,
        ping.PingMod,
        settings.SettingsMod,
        info.InfoMod,
        eval_mod.Evaluator,
        terminal.TerminalMod,
    ]


async def run(argv: list[str] | None = None) -> None:
    global DATA, USER_MODULES, CONFIG_PATH
    load_dotenv()

    parser = argparse.ArgumentParser(prog="lumen", description="Lumen userbot")
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    data_dir: Path = args.data
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "modules").mkdir(exist_ok=True)

    DATA = data_dir
    USER_MODULES = data_dir / "modules"
    CONFIG_PATH = data_dir / "config.json"

    ensure_shims()

    cfg = _load_config()
    api_id = int(os.getenv("LUMEN_API_ID") or cfg.get("api_id") or 0)
    api_hash = os.getenv("LUMEN_API_HASH") or cfg.get("api_hash") or ""

    if not api_id or not api_hash:
        print("API_ID и API_HASH: https://my.telegram.org → API development tools")
        api_id = int(input("api_id: ").strip())
        api_hash = input("api_hash: ").strip()
        cfg["api_id"] = api_id
        cfg["api_hash"] = api_hash
        _save_config(cfg)

    session = SQLiteSession(str(data_dir / "lumen"))
    client = TelegramClient(
        session,
        api_id,
        api_hash,
        device_model="Lumen",
        app_version=__version_str__,
        system_version="Windows" if os.name == "nt" else "Linux",
        lang_code="en",
    )
    await client.connect()
    await _login(client)

    me = await client.get_me()
    client.tg_id = me.id
    client._tg_id = me.id
    client.hikka_me = me
    logger.info("Logged in as %s (%s)", me.first_name, me.id)

    db = Database(data_dir / "db.json")
    modules = Modules(client, db, inline=None)
    modules.user_modules_dir = USER_MODULES
    client.loader = modules

    inline = InlineManager(client, db, modules)
    modules.inline = inline

    for cls in _core_modules():
        modules.register_module(cls(), origin="core")

    for file in sorted(USER_MODULES.glob("*.py")):
        try:
            await modules.load_file(file, origin=str(file))
            logger.info("Loaded user module %s", file.name)
        except Exception:
            logger.exception("Failed to load %s", file)

    dispatcher = Dispatcher(modules)
    dispatcher.install()
    await modules.send_ready()
    await inline.start()

    prefix = modules.get_prefix()
    print(f"\nLumen {__version_str__} запущен. Префикс команд: {prefix}")
    print(f"Модули: {', '.join(m.__class__.__name__ for m in modules.modules)}")
    if modules.dragon_modules:
        print("Dragon: " + ", ".join(str(getattr(m, "name", m)) for m in modules.dragon_modules))
    if inline.init_complete and inline.bot_username:
        print(f"Inline: @{inline.bot_username}")
    print("Остановка: Ctrl+C\n")

    await client.run_until_disconnected()


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        sys.exit(0)
