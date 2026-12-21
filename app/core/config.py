import ipaddress
import os

from dotenv import load_dotenv

load_dotenv()


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


def _required_secret(name: str, min_length: int = 32) -> str:
    value = _required_setting(name)
    if len(value) < min_length:
        raise RuntimeError(f"{name} must be at least {min_length} characters long")
    return value


def _int_setting(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


# --- Authentication secrets --------------------------------------------------

SECRET_KEY_AUTH = _required_secret("SECRET_KEY_AUTH")
PROVISIONING_API_KEY = _required_secret("PROVISIONING_API_KEY")
ADMIN_API_KEY = _required_secret("ADMIN_API_KEY")

ACCESS_TOKEN_EXPIRE_MINUTES = _int_setting("ACCESS_TOKEN_EXPIRE_MINUTES", 30)

# --- Persistence --------------------------------------------------------------

DATABASE_URL = _required_setting("DATABASE_URL")

# --- WireGuard / VPN ------------------------------------------------------------

# Name of the local WireGuard interface this API manages with `wg`.
# Kept configurable so the same image can target different host interfaces.
WG_INTERFACE = os.getenv("WG_INTERFACE", "wg0")

# CIDR block used to assign client tunnel IPs (first host is reserved for wg0).
WG_SUBNET = os.getenv("WG_SUBNET", "10.10.0.0/24")
try:
    ipaddress.IPv4Network(WG_SUBNET, strict=False)
except ValueError as exc:
    raise RuntimeError("WG_SUBNET must be a valid IPv4 CIDR block") from exc

# Timeout (seconds) applied to every `wg` subprocess call so a stuck or
# missing WireGuard interface can never hang a request indefinitely.
WG_COMMAND_TIMEOUT_SECONDS = _int_setting("WG_COMMAND_TIMEOUT_SECONDS", 5)

# --- HTTP ------------------------------------------------------------------

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
