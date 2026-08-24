"""Install and verify `# requires:` packages into the running Lumen interpreter."""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import os
import re
import sys
from typing import Awaitable, Callable, Iterable

logger = logging.getLogger(__name__)

REQUIRES_RE = re.compile(r"^\s*#\s*requires:\s*(.+)$", re.IGNORECASE | re.MULTILINE)

# pip name / spec stem -> import name. None = skip (already provided by Lumen shims).
IMPORT_OF: dict[str, str | None] = {
    "beautifulsoup4": "bs4",
    "bs4": "bs4",
    "hikkatl": None,
    "herokutl": None,
    "hikkapyro": "pyrogram",
    "herokupyro": "pyrogram",
    "hikka-tl": None,
    "hikka-pyro": "pyrogram",
    "opencv-python": "cv2",
    "opencv-python-headless": "cv2",
    "pillow": "PIL",
    "pycryptodome": "Crypto",
    "pycryptodomex": "Cryptodome",
    "python-dateutil": "dateutil",
    "python-dotenv": "dotenv",
    "pyyaml": "yaml",
    "scikit-learn": "sklearn",
    "telegram": "telegram",
    "yt-dlp": "yt_dlp",
}

# import name -> pip name (when recovering from ImportError)
PIP_OF: dict[str, str] = {
    "PIL": "Pillow",
    "Crypto": "pycryptodome",
    "Cryptodome": "pycryptodomex",
    "bs4": "beautifulsoup4",
    "cv2": "opencv-python",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "sklearn": "scikit-learn",
    "yaml": "PyYAML",
    "yt_dlp": "yt-dlp",
}

SKIP_PIP = {
    "apt",
    "ffmpeg",
    "ffprobe",
    "git",
    "heroku",
    "hikka",
    "hikkatl",
    "herokutl",
    "node",
    "nodejs",
    "pip",
    "pkg",
    "python",
    "python3",
    "sudo",
    "telethon",
}

SPEC_RE = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]+\])?((?:===|==|!=|~=|>=|<=|>|<)[^,\s]+)?$"
)

StatusFn = Callable[[str], Awaitable[None]]


def use_user_install() -> bool:
    return "PIP_TARGET" not in os.environ and "VIRTUAL_ENV" not in os.environ


def parse_requires(source: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in REQUIRES_RE.finditer(source or ""):
        for part in match.group(1).replace(",", " ").split():
            spec = part.strip()
            if not _safe_spec(spec) or spec.lower() in seen:
                continue
            seen.add(spec.lower())
            found.append(spec)
    return found


def _safe_spec(spec: str) -> bool:
    if not spec or spec[0] in "-_./\\":
        return False
    lowered = spec.lower()
    if any(token in lowered for token in ("://", "--", "git+", "\\")):
        return False
    return bool(SPEC_RE.match(spec))


def spec_name(spec: str) -> str:
    match = SPEC_RE.match(spec.strip())
    return match.group(1) if match else spec


def import_name_of(spec: str) -> str | None:
    name = spec_name(spec).lower()
    if name in SKIP_PIP:
        return None
    if name in IMPORT_OF:
        return IMPORT_OF[name]
    return spec_name(spec).replace("-", "_")


def pip_for_import_error(exc: BaseException) -> str | None:
    name = getattr(exc, "name", None) or ""
    name = str(name).split(".")[0]
    if not name or name.lower() in SKIP_PIP:
        return None
    mapped = PIP_OF.get(name) or PIP_OF.get(name.lower())
    if mapped:
        return mapped
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", name):
        return None
    return name.replace("_", "-") if "_" in name else name


def is_importable(module: str) -> bool:
    try:
        importlib.import_module(module)
        return True
    except Exception:
        return False


def missing_specs(specs: Iterable[str]) -> list[str]:
    missing: list[str] = []
    for spec in specs:
        imported = import_name_of(spec)
        if imported is None:
            continue
        if not is_importable(imported):
            missing.append(spec)
    return missing


async def install_packages(specs: list[str], *, timeout: float = 240.0) -> None:
    if not specs:
        return
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-warn-script-location",
    ]
    if use_user_install():
        cmd.append("--user")
    cmd.extend(specs)
    logger.info("Installing module deps with %s: %s", sys.executable, specs)
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Не найден pip для {sys.executable}") from exc

    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        with contextlib.suppress(ProcessLookupError, OSError):
            proc.kill()
        raise RuntimeError(f"pip install не уложился в {int(timeout)} с: {', '.join(specs)}") from exc

    log = (stdout or b"").decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        tail = "\n".join(log.splitlines()[-12:]) or "нет вывода pip"
        raise RuntimeError(
            f"pip install {' '.join(specs)} завершился с кодом {proc.returncode}:\n{tail}"
        )
    importlib.invalidate_caches()


async def ensure_requirements(source: str, status: StatusFn | None = None) -> list[str]:
    """Install `# requires:` packages that do not import yet. Return installed specs."""
    specs = parse_requires(source)
    to_install = missing_specs(specs)
    if not to_install:
        return []
    if status:
        await status(f"Ставлю пакеты: <code>{', '.join(to_install)}</code>")
    await install_packages(to_install)
    for spec in to_install:
        imported = import_name_of(spec)
        if imported:
            sys.modules.pop(imported, None)
    still = missing_specs(to_install)
    if still:
        names = ", ".join(still)
        raise RuntimeError(
            f"Пакеты поставлены, но импорт не проходит: {names}. "
            "Проверь, что Lumen запущен тем же Python, куда ставился pip."
        )
    return to_install
