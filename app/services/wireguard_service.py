"""Safe wrappers around the `wg` CLI.

Every call here uses an explicit argument list (never `shell=True`), a
bounded timeout, and raises a narrow, typed exception on failure so the
API layer can turn it into a clean HTTP error instead of leaking raw
system output to a client.
"""

import logging
import subprocess
from typing import Optional

from app.core.config import WG_COMMAND_TIMEOUT_SECONDS, WG_INTERFACE

logger = logging.getLogger("app.wireguard")


class WireGuardCommandError(RuntimeError):
    """A `wg` invocation failed, timed out, or the binary was missing."""


def _run_wg(args: list[str], *, input_text: Optional[str] = None) -> str:
    command = ["wg", *args]
    try:
        result = subprocess.run(
            command,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=WG_COMMAND_TIMEOUT_SECONDS,
            check=True,
        )
        return result.stdout
    except FileNotFoundError as exc:
        logger.error("wg binary not found on PATH")
        raise WireGuardCommandError("WireGuard tools are not installed") from exc
    except subprocess.TimeoutExpired as exc:
        logger.error("wg command timed out: %s", command[:2])
        raise WireGuardCommandError("WireGuard command timed out") from exc
    except subprocess.CalledProcessError as exc:
        # Log full stderr server-side only; never return raw system output
        # to API callers.
        logger.error("wg command failed: %s stderr=%s", command[:2], exc.stderr)
        raise WireGuardCommandError("WireGuard command failed") from exc


def generate_keys() -> dict:
    """Generate a fresh WireGuard keypair.

    The private key is passed to `wg pubkey` via stdin only -- it never
    appears in a process argument list (which would be visible to other
    local users via `ps`) and is never written to disk or logged.
    """
    private_key = _run_wg(["genkey"]).strip()
    public_key = _run_wg(["pubkey"], input_text=private_key).strip()

    return {"private": private_key, "public": public_key}


def add_peer(public_key: str, ip_address: str) -> None:
    allowed_ip = ip_address.replace("/32", "")
    _run_wg(["set", WG_INTERFACE, "peer", public_key, "allowed-ips", allowed_ip])


def disconnect_peer(public_key: str) -> dict:
    try:
        _run_wg(["set", WG_INTERFACE, "peer", public_key, "remove"])
    except WireGuardCommandError as exc:
        return {"success": False, "data": None, "error": str(exc)}

    return {"success": True, "data": {"status": False}, "error": None}


def interface_is_up() -> bool:
    """True when the managed WireGuard interface exists and `wg` can read it.

    Used by /health so a missing `wg0`, a missing capability, or the wrong
    Docker network mode shows up immediately instead of as a vague 502 on
    the first connect.
    """
    try:
        _run_wg(["show", WG_INTERFACE, "public-key"])
    except WireGuardCommandError:
        return False
    return True


# A device with PersistentKeepalive re-handshakes roughly every 2 minutes
# (WireGuard's REKEY_AFTER_TIME is 120s), so 120s exactly would flap. 180s
# leaves margin for one late keepalive before calling the device offline.
ONLINE_HANDSHAKE_SECONDS = 180


def _parse_peer_line(line: str) -> Optional[dict]:
    parts = line.split("\t")
    if len(parts) < 7:
        return None
    try:
        return {
            "public_key": parts[0],
            # parts[1] is the preshared key: never returned.
            "endpoint": None if parts[2] == "(none)" else parts[2],
            "allowed_ip": parts[3],
            "last_handshake": int(parts[4]),
            "rx_bytes": int(parts[5]),
            "tx_bytes": int(parts[6]),
        }
    except ValueError:
        return None


def read_dump() -> tuple[dict, dict[str, dict]]:
    """Read `wg show <iface> dump` once: (interface summary, peers by key).

    The dump's first line describes the interface and starts with the
    server's PRIVATE key. Only its public fields (public key, listen port)
    are kept; the private key is never stored, returned, or logged.
    """
    output = _run_wg(["show", WG_INTERFACE, "dump"])
    lines = output.strip().splitlines()

    interface: dict = {"name": WG_INTERFACE, "public_key": None, "listen_port": None}
    if lines:
        head = lines[0].split("\t")
        if len(head) >= 3:
            interface["public_key"] = head[1]
            interface["listen_port"] = int(head[2]) if head[2].isdigit() else None

    peers: dict[str, dict] = {}
    for line in lines[1:]:
        peer = _parse_peer_line(line)
        if peer:
            peers[peer["public_key"]] = peer
    return interface, peers


def list_peers() -> dict[str, dict]:
    """All peers currently on the interface, keyed by public key."""
    return read_dump()[1]


def getstatus(public_key: str) -> Optional[dict]:
    """Return live peer stats from `wg show <iface> dump`, or None if the
    peer is not currently attached to the interface."""
    return list_peers().get(public_key)
