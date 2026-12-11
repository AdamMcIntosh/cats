import json
import os

APP_NAME = "DesktopCatSanctuary"


def get_settings_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    cfg_dir = os.path.join(appdata, APP_NAME)
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "settings.json")


def load_settings() -> dict:
    path = get_settings_path()
    if not os.path.exists(path):
        return {"names": {}, "enabled": {}, "scale_px": 152}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {"names": {}, "enabled": {}, "scale_px": 152}
        data.setdefault("names", {})
        data.setdefault("enabled", {})
        data.setdefault("scale_px", 152)
        return data
    except Exception:
        return {"names": {}, "enabled": {}, "scale_px": 152}


def save_settings(settings: dict) -> None:
    path = get_settings_path()
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        pass
