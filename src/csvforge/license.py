"""csvforge Pro license keys — offline-verifiable, stdlib only.

Scheme: HMAC-SHA256 signed keys.

    CFPRO-<base32 payload>-<base32 signature>

The payload is a small JSON document (version, license id, licensee email,
issue date), base32-encoded without padding. The signature is the first
12 bytes of HMAC-SHA256(signing_secret, payload_b32), base32-encoded.
Verification needs no network and no third-party packages: recompute the
HMAC and compare in constant time, then parse the payload.

Honest limitation (documented for the CEO, not hidden): the signing secret
ships inside the distributed package — split into parts and assembled at
runtime so it does not appear as one greppable string. That makes this a
*casual-piracy deterrent*, which is the standard trade-off for indie
offline licensing: anyone determined can extract the secret and mint keys.
The alternatives (online activation server, asymmetric signatures with the
private key held only by the CEO) are noted in LAUNCH.md; asymmetric
signing was rejected for v1 because the CEO-side generator would need a
private key distributed to whoever fulfils orders, and Payhip fulfilment
is manual at this scale anyway.

Key generation (CEO side only):

    python tools/generate_license_key.py buyer@example.com

Activation for buyers:

    csvforge --activate CFPRO-....
    # or: export CSVFORGE_LICENSE_KEY=CFPRO-....
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets as _secrets
from dataclasses import dataclass
from pathlib import Path

KEY_PREFIX = "CFPRO"
_SIG_BYTES = 12

# Assembled at runtime; see module docstring for the honest limitation.
_SECRET_PARTS = ("csvforge", "pro", "license", "signing", "key", "v1", "7f3a")
ENV_VAR = "CSVFORGE_LICENSE_KEY"


def _secret() -> bytes:
    return "-".join(_SECRET_PARTS).encode("utf-8")


class ProRequiredError(Exception):
    """Raised when a Pro feature is used without a valid license."""

    def __init__(self, feature: str):
        self.feature = feature
        super().__init__(
            f"'{feature}' is a csvforge Pro feature. "
            "Activate a license with `csvforge --activate <KEY>` "
            f"or set the {ENV_VAR} environment variable. "
            "Get csvforge Pro ($15, one-time) — see the project README."
        )


@dataclass
class LicenseInfo:
    license_id: str
    email: str
    issued: str
    version: int = 1


def _b32encode(raw: bytes) -> str:
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _b32decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 8)
    return base64.b32decode(text + pad)


def _sign(payload_b32: str, secret: bytes) -> str:
    mac = hmac.new(secret, payload_b32.encode("ascii"), hashlib.sha256).digest()
    return _b32encode(mac[:_SIG_BYTES])


def generate_key(email: str, license_id: str | None = None,
                 issued: str | None = None, secret: bytes | None = None) -> str:
    """Mint a license key. CEO-side only (used by tools/generate_license_key.py)."""
    import datetime

    payload = {
        "v": 1,
        "id": license_id or _secrets.token_hex(4),
        "e": email,
        "d": issued or datetime.date.today().isoformat(),
    }
    payload_b32 = _b32encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig = _sign(payload_b32, secret or _secret())
    return f"{KEY_PREFIX}-{payload_b32}-{sig}"


def verify_key(key: str | None, secret: bytes | None = None) -> LicenseInfo | None:
    """Return LicenseInfo if *key* is well-formed and correctly signed, else None."""
    if not key:
        return None
    parts = key.strip().split("-")
    if len(parts) != 3 or parts[0] != KEY_PREFIX:
        return None
    _, payload_b32, sig = parts
    expected = _sign(payload_b32, secret or _secret())
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        payload = json.loads(_b32decode(payload_b32).decode("utf-8"))
        return LicenseInfo(
            license_id=str(payload["id"]),
            email=str(payload["e"]),
            issued=str(payload["d"]),
            version=int(payload.get("v", 1)),
        )
    except (ValueError, KeyError, TypeError):
        return None


def license_file_path() -> Path:
    return Path.home() / ".csvforge" / "license.key"


def find_license() -> LicenseInfo | None:
    """Look for a license: env var first, then the activation file."""
    info = verify_key(os.environ.get(ENV_VAR))
    if info:
        return info
    path = license_file_path()
    if path.is_file():
        try:
            return verify_key(path.read_text(encoding="utf-8"))
        except OSError:
            return None
    return None


def activate(key: str) -> LicenseInfo:
    """Verify *key* and persist it to the activation file. Raises ValueError."""
    info = verify_key(key)
    if info is None:
        raise ValueError("invalid license key")
    path = license_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key.strip() + "\n", encoding="utf-8")
    return info


def require_pro(feature: str) -> LicenseInfo:
    """Gate a Pro feature. Returns the LicenseInfo or raises ProRequiredError."""
    info = find_license()
    if info is None:
        raise ProRequiredError(feature)
    return info
