from __future__ import annotations

import gc
import json
import os
import re
import shutil
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import psutil
import webview


APP_NAME = "NeonWave"
SEARCH_URL = "https://www.google.com/search?q={}"
BLOCKED_HOSTS = (
    "doubleclick.net",
    "googlesyndication.com",
    "googleadservices.com",
    "google-analytics.com",
    "facebook.net",
    "segment.io",
)
CACHE_DIRECTORY_NAMES = {"Cache", "Code Cache", "GPUCache", "Media Cache"}


def app_data_dir() -> Path:
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    path = root / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_preferences(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


class BrowserApi:
    def __init__(self) -> None:
        self.user_data_path = app_data_dir() / "WebView2"
        self.user_data_path.mkdir(parents=True, exist_ok=True)
        self.preferences_path = app_data_dir() / "preferences.json"

    def navigate(self, value: str) -> dict:
        target = self._normalize_address(value)
        parsed = urlparse(target)
        host = (parsed.hostname or "").lower().rstrip(".")

        if parsed.scheme not in {"http", "https"} or not host:
            return {"ok": False, "error": "Solo se permiten direcciones HTTP o HTTPS."}
        if load_preferences(self.preferences_path).get("hdd_mode") and self._is_blocked_host(host):
            return {"ok": False, "error": "Este host está en la lista de bloqueo del modo HDD."}

        return {"ok": True, "url": target}

    def open_external(self, value: str) -> dict:
        result = self.navigate(value)
        if not result["ok"]:
            return result
        try:
            webbrowser.open(result["url"], new=2)
        except OSError as exc:
            return {"ok": False, "error": f"No se pudo abrir el navegador externo: {exc}"}
        return {"ok": True}

    def get_stats(self) -> dict:
        try:
            memory = psutil.virtual_memory()
            return {
                "cpu": psutil.cpu_percent(interval=None),
                "ram": memory.percent,
                "used_gb": round(memory.used / (1024**3), 1),
                "total_gb": round(memory.total / (1024**3), 1),
            }
        except (OSError, RuntimeError) as exc:
            return {"error": f"No se pudieron leer las métricas: {exc}"}

    def set_preferences(self, value: str) -> dict:
        try:
            preferences = json.loads(value)
            if not isinstance(preferences, dict):
                raise ValueError("El formato de preferencias no es válido.")
            safe_preferences = {
                "hdd_mode": bool(preferences.get("hdd_mode", False)),
                "turbo_mode": bool(preferences.get("turbo_mode", False)),
                "eco_mode": bool(preferences.get("eco_mode", False)),
                "theme": str(preferences.get("theme", "cyan")),
            }
            self.preferences_path.write_text(
                json.dumps(safe_preferences, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return {"ok": True}
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            return {"ok": False, "error": f"No se guardaron las preferencias: {exc}"}

    def get_preferences(self) -> dict:
        return load_preferences(self.preferences_path)

    def collect_memory(self) -> dict:
        try:
            collected = gc.collect()
            return {"ok": True, "collected": collected}
        except RuntimeError as exc:
            return {"ok": False, "error": f"No se pudo liberar memoria de la app: {exc}"}

    def clear_cache(self) -> dict:
        removed = 0
        errors: list[str] = []
        root = self.user_data_path.resolve()

        for current, dirs, _files in os.walk(root, topdown=True, followlinks=False):
            cache_dirs = [name for name in dirs if name in CACHE_DIRECTORY_NAMES]
            dirs[:] = [name for name in dirs if name not in CACHE_DIRECTORY_NAMES]
            for name in cache_dirs:
                cache_path = Path(current, name)
                try:
                    if cache_path.is_symlink() or not cache_path.resolve().is_relative_to(root):
                        continue
                    for child in cache_path.iterdir():
                        try:
                            if child.is_dir() and not child.is_symlink():
                                shutil.rmtree(child)
                            else:
                                child.unlink()
                            removed += 1
                        except OSError as exc:
                            errors.append(f"{child.name}: {exc}")
                except OSError as exc:
                    errors.append(f"{cache_path.name}: {exc}")

        if errors:
            return {"ok": False, "removed": removed, "error": "Algunos archivos están en uso: " + "; ".join(errors[:3])}
        return {
            "ok": True,
            "removed": removed,
            "message": "Caché temporal limpiada. Cookies y sesiones no se tocaron.",
        }

    @staticmethod
    def _normalize_address(value: str) -> str:
        text = value.strip()
        if not text:
            return SEARCH_URL.format("")
        if re.search(r"\s", text):
            return SEARCH_URL.format(quote_plus(text))
        if "://" not in text:
            if "." not in text or text.startswith(("localhost", "127.0.0.1")):
                return SEARCH_URL.format(quote_plus(text))
            text = f"https://{text}"
        return text

    @staticmethod
    def _is_blocked_host(host: str) -> bool:
        return any(host == blocked or host.endswith(f".{blocked}") for blocked in BLOCKED_HOSTS)


def main() -> None:
    data_dir = app_data_dir()
    preferences = load_preferences(data_dir / "preferences.json")
    if preferences.get("hdd_mode"):
        # WebView2 reads this setting when it creates its browser process.
        existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "").strip()
        cache_limit = "--disk-cache-size=16777216 --media-cache-size=4194304"
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(
            part for part in (existing, cache_limit) if part
        )

    ui_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "ui.html"
    api = BrowserApi()
    window = webview.create_window(
        APP_NAME,
        ui_path.as_uri(),
        width=1440,
        height=900,
        min_size=(960, 640),
        background_color="#090b10",
        text_select=True,
        js_api=api,
    )

    start_options = {
        "debug": False,
        "private_mode": False,
        "storage_path": str(api.user_data_path),
    }
    if sys.platform == "win32":
        start_options["gui"] = "edgechromium"
    webview.start(**start_options)


if __name__ == "__main__":
    main()
