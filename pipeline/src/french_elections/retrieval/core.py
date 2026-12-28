"""Shared rules of the retrieval protocol v1: normalisation, seed, order, files and locks.

Every other module of this package uses these functions. They have no network access and
no model. The same input always gives the same bytes.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

from french_elections.config import DATA_DIR, DOCS_DIR

PROTOCOL: Final[str] = "retrieval-v1"
SCRIPT_VERSION: Final[str] = "retrieval-v1.0"
WINDOW_START: Final[date] = date(2024, 7, 8)
PARIS: Final[ZoneInfo] = ZoneInfo("Europe/Paris")

PROTOCOL_DIR: Final[Path] = DOCS_DIR / "protocol"
CODEBOOK_PATH: Final[Path] = PROTOCOL_DIR / "retrieval-v1-codebook.json"
FRAME_PATH: Final[Path] = PROTOCOL_DIR / "retrieval-v1-frame.json"
RUN_DIR: Final[Path] = DATA_DIR / "runs" / PROTOCOL

_SPACE = re.compile(r"\s+")
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'"})


def normalise(text: str) -> str:
    """Apply the one normalisation of the codebook to a text.

    Lower case, œ to oe and æ to ae, straight apostrophe, NFKD without combining marks,
    and one space for each run of white space.
    """
    text = text.lower().replace("œ", "oe").replace("æ", "ae").translate(_APOSTROPHES)
    text = "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )
    return _SPACE.sub(" ", text).strip()


def sha256_text(text: str) -> str:
    """Return the hex SHA-256 of a UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 of the bytes of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def t0_for_lock(lock_time: datetime) -> datetime:
    """Return T0: 00:00 in Paris of the day after the lock (protocol, section 2.2)."""
    if lock_time.tzinfo is None:
        raise ValueError("lock_time needs a time zone")
    paris_day = lock_time.astimezone(PARIS).date() + timedelta(days=1)
    return datetime(paris_day.year, paris_day.month, paris_day.day, tzinfo=PARIS)


def seed_for(t0: datetime) -> str:
    """Return the seed of the run: ``fe-retrieval-v1`` + the date of T0 (section 2.3)."""
    return f"fe-retrieval-v1-{t0.astimezone(PARIS).date().isoformat()}"


def order_key(seed: str, key: str) -> str:
    """Return the sort key ``sha256(seed + key)`` that every seeded order uses."""
    return sha256_text(seed + key)


def seeded_order(seed: str, keys: Iterable[str]) -> list[str]:
    """Sort keys by ``sha256(seed + key)``. Ties cannot occur for different keys."""
    return sorted(keys, key=lambda k: order_key(seed, k))


def canonical_json(value: Any) -> str:
    """Serialise a value in one fixed form: sorted keys, UTF-8, no spaces."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _refuse_locked_overwrite(path: Path, data: str) -> None:
    """Raise before a write that would change a file locked in its folder.

    ``lock`` refuses a second hash, but only after the write; this check keeps the
    locked bytes on disk (Q6 review finding 3, deviation 30).
    """
    locks_path = path.parent / "locks.json"
    if path.name == "locks.json" or not locks_path.exists():
        return
    locks = json.loads(locks_path.read_text(encoding="utf-8"))
    locked = locks.get(path.name)
    if locked is not None and locked != sha256_text(data):
        raise ValueError(f"{path.name} is locked with another hash; it was not written")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> str:
    """Write rows as canonical JSON lines and return the SHA-256 of the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(canonical_json(row) + "\n" for row in rows)
    _refuse_locked_overwrite(path, data)
    path.write_text(data, encoding="utf-8")
    return sha256_text(data)


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Read JSON lines. Empty lines are skipped."""
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def write_json(path: Path, value: Any) -> str:
    """Write one canonical JSON document with indentation and return its SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    _refuse_locked_overwrite(path, data)
    path.write_text(data, encoding="utf-8")
    return sha256_text(data)


def load_json(path: Path) -> Any:
    """Read one JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


SCREENING_MERGED: Final = "screening.jsonl"
SCREENING_RESOLVED: Final = "screening_resolved.jsonl"


def final_screening(run_dir: Path) -> str:
    """Return the name of the screening file that the later steps read.

    ``screening_resolved.jsonl`` exists when a third screener decided the pairs where the
    two screeners disagreed (deviation 12). Without it, the merged waves are final.
    """
    return SCREENING_RESOLVED if (run_dir / SCREENING_RESOLVED).exists() else SCREENING_MERGED


LIVE_DIR: Final = "live"


def live_inputs(run_dir: Path) -> list[str]:
    """Return the locked files of the live branch (``live/``), or ``[]`` if it has none.

    Deviation 13: the documents of the live search (stream L) go through the same steps in
    the subfolder ``live`` of the run folder. Its passages, speakers and final screening
    join the main files in the selection and in the evidence.
    """
    live = run_dir / LIVE_DIR
    if not (live / "passages.jsonl").exists():
        return []
    return ["passages.jsonl", "speakers.jsonl", final_screening(live)]


def lock(run_dir: Path, name: str) -> str:
    """Record the SHA-256 of a finished file in ``locks.json`` and return it.

    A step that reads a locked file calls :func:`check_lock` first. A lock never changes:
    to lock a file again with other bytes raises an error.
    """
    digest = sha256_file(run_dir / name)
    locks_path = run_dir / "locks.json"
    locks = load_json(locks_path) if locks_path.exists() else {}
    if name in locks and locks[name] != digest:
        raise ValueError(f"{name} is locked with another hash")
    locks[name] = digest
    write_json(locks_path, locks)
    return digest


def check_lock(run_dir: Path, name: str) -> None:
    """Raise an error if a file is not locked or if its bytes changed after the lock."""
    locks_path = run_dir / "locks.json"
    locks = load_json(locks_path) if locks_path.exists() else {}
    if name not in locks:
        raise ValueError(f"{name} is not locked")
    if sha256_file(run_dir / name) != locks[name]:
        raise ValueError(f"{name} changed after the lock")


def log_fields(run_id: str, worker: str, now: datetime | None = None) -> dict[str, str]:
    """Return the four fields that each log line has (section 7)."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    return {
        "run_id": run_id,
        "time_utc": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script_version": SCRIPT_VERSION,
        "worker": worker,
    }


def cell_id(candidate_id: str, item_id: str) -> str:
    """Return the id of one cell."""
    return f"{candidate_id}|{item_id}"
