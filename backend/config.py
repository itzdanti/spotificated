import os
from pathlib import Path

SECRETS_URL = "https://raw.githubusercontent.com/xyloflake/spot-secrets-go/main/secrets/secretDict.json"


def _load_env():
    for p in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if not p.is_file():
            continue
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                k = k.strip()
                if k and k not in os.environ:
                    os.environ[k] = v.strip().strip('"').strip("'")
        except OSError:
            pass
        break


_load_env()


def _int(name, default):
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _flt(name, default):
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _off(name):
    return os.environ.get(name, "").strip().lower() in ("0", "off", "no", "false", "disabled")


class _Cfg:
    sp_dc = os.environ.get("SP_DC", "").strip()
    client_id = os.environ.get("SPOTIFY_CLIENT_ID", "").strip()
    client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "").strip()
    client_token = os.environ.get("SPOTIFY_CLIENT_TOKEN", "").strip()
    market = os.environ.get("SPOTIFY_MARKET", "US").strip() or "US"
    totp_ver = _int("SPOTIFY_TOTP_VER", 0)
    secrets_url = os.environ.get("SPOTIFY_SECRETS_URL", "").strip() or SECRETS_URL
    secrets_ttl = max(60, _int("SPOTIFY_SECRETS_TTL", 21600))
    delay = max(0.0, _flt("REQUEST_DELAY_MS", 120) / 1000.0)
    default_limit = max(1, _int("DEFAULT_LIMIT", 20))
    max_limit = max(_int("MAX_LIMIT", 100), default_limit)

    home_dir = os.environ.get("HOME_DIR", "mainpage").strip() or "mainpage"
    auth_priority = os.environ.get("AUTH_PRIORITY", "app").strip().lower() or "app"

    rate_limit = _int("RATE_LIMIT", 60)
    rate_window = max(1, _int("RATE_LIMIT_WINDOW", 60))

    @property
    def has_cookie(self):
        return bool(self.sp_dc)

    @property
    def has_app(self):
        return bool(self.client_id and self.client_secret)

    @property
    def rate_enabled(self):
        return self.rate_limit > 0

    @property
    def auth_mode(self):
        if self.has_app and self.has_cookie:
            return "cookies" if self.auth_priority == "cookies" else "app"
        if self.has_app:
            return "app"
        if self.has_cookie:
            return "cookies"
        return None


cfg = _Cfg()
