"""Preflight a local Alexa handoff race candidate against a disposable .17 package."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODULE = "controllers/players/controller.py"
EDITS = [
    (
        "# Sentinel used to detect omitted optional arguments where ``None`` is a valid value.\n",
        "# A throttled Alexa announcement may outlive the ordinary lock grace. A later\n"
        "# playback request must wait or fail, never run beside that still-active holder.\n"
        "ALEXA_PLAYBACK_LOCK_TIMEOUT = 120\n\n"
        "# Sentinel used to detect omitted optional arguments where ``None`` is a valid value.\n",
    ),
    (
        "        If the lock can't be acquired within 30s the body runs anyway, to keep\n"
        "        the player responsive when a previous holder is stuck on a hung command.\n",
        "        Other providers retain the 30s responsiveness fallback. Native Alexa\n"
        "        playback commands instead wait at most 120s and fail busy: a delayed\n"
        "        older command must not stop or replace newer playback without the lock.\n",
    ),
    (
        "        lock = self._player_command_locks.setdefault(lock_key, asyncio.Lock())\n",
        "        def strict_alexa_playback() -> bool:\n"
        "            player = self._players.get(player_id)\n"
        "            return (\n"
        "                purpose == PlayerLockPurpose.PLAYBACK\n"
        "                and player is not None\n"
        "                and player.provider.domain == \"alexa\"\n"
        "            )\n\n"
        "        strict = strict_alexa_playback()\n"
        "        lock = self._player_command_locks.setdefault(lock_key, asyncio.Lock())\n",
    ),
    (
        "        # Two-stage acquire: a slow-acquire log at 5s and a hard give-up at 30s.\n"
        "        # If the previous holder is stuck (e.g. on a dead provider socket), we\n"
        "        # proceed without the lock so this player stays responsive.\n",
        "        # Keep the ordinary 5s slow-acquire diagnostic and the legacy fallback\n"
        "        # elsewhere. Alexa may finish its current retry transaction, but the\n"
        "        # waiting operation never gains permission to run without ownership.\n",
    ),
    (
        "                async with asyncio.timeout(25):\n"
        "                    await lock.acquire()\n",
        "                async with asyncio.timeout(\n"
        "                    ALEXA_PLAYBACK_LOCK_TIMEOUT - 5 if strict else 25\n"
        "                ):\n"
        "                    await lock.acquire()\n",
    ),
    (
        "            except TimeoutError:\n"
        "                self.logger.warning(\n"
        "                    \"Timed out (30s) acquiring %s lock for player %s — \"\n",
        "            except TimeoutError as err:\n"
        "                if strict or strict_alexa_playback():\n"
        "                    self.logger.warning(\n"
        "                        \"Timed out acquiring Alexa playback lock for %s; \"\n"
        "                        \"refusing to run a second playback command without ownership\",\n"
        "                        player_id,\n"
        "                    )\n"
        "                    raise PlayerCommandFailed(\n"
        "                        \"The speaker is busy finishing an earlier Alexa operation. \"\n"
        "                        \"This playback request was not started; try again after it finishes.\"\n"
        "                    ) from err\n"
        "                self.logger.warning(\n"
        "                    \"Timed out (30s) acquiring %s lock for player %s — \"\n",
    ),
]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def checked(package: Path, name: str) -> Path:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".py":
        raise ValueError("Unsafe candidate module path")
    path = package / relative
    for parent in (path, *path.parents):
        if parent == package.parent:
            break
        if parent.is_symlink():
            raise ValueError(f"Linked candidate source: {name}")
    if not path.is_file():
        raise ValueError(f"Missing candidate source: {name}")
    return path


def transform(package: Path, recipe: Path = ROOT) -> dict[Path, bytes]:
    """Validate all inputs, preserved modules, exact edits, syntax and output without writes."""
    manifest = json.loads((recipe / "manifest.json").read_text())
    if set(manifest["files"]) != {MODULE} or MODULE in manifest["preserve"]:
        raise ValueError("Unexpected Alexa handoff candidate scope")
    path = checked(package, MODULE)
    before = path.read_bytes()
    record = manifest["files"][MODULE]
    if sha(before) != record["before"]:
        raise ValueError("Alexa handoff source mismatch")
    text = before.decode()
    for old, new in EDITS:
        if text.count(old) != 1:
            raise ValueError("Non-unique Alexa handoff anchor")
        text = text.replace(old, new, 1)
    candidate = text.encode()
    compile(candidate, MODULE, "exec", dont_inherit=True)
    if sha(candidate) != record["after"]:
        raise ValueError("Alexa handoff output mismatch")
    for name, digest in manifest["preserve"].items():
        if sha(checked(package, name).read_bytes()) != digest:
            raise ValueError(f"Preserved source changed: {name}")
    return {path: candidate}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source = args.package.resolve()
    if args.package.absolute() != source or Path("/data/v2/cache/opencode") not in source.parents:
        parser.error("Use a disposable, non-linked package in /data/v2/cache/opencode")
    candidates = transform(source)
    if args.apply:
        for path, raw in candidates.items():
            path.write_bytes(raw)
            if path.read_bytes() != raw:
                raise RuntimeError("Candidate read-back mismatch")
    print(json.dumps({
        "applied": args.apply, "scope": "local preparation only; no release wiring or deployment",
        "modules": [str(p.relative_to(source)) for p in candidates],
    }, indent=2))


if __name__ == "__main__":
    main()
