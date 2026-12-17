"""Start of a run (retrieval protocol v1, sections 0.3 and 2).

``init_run`` writes ``run.json`` once and locks it. The file holds T0, the seed, the model
settings and the SHA-256 of each protocol file, each script and each instruction.
The replay test checks these hashes. So a changed rule or script makes the replay fail.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from french_elections.config import DOCS_DIR, REPO_ROOT
from french_elections.retrieval import batch, batches, coding, core
from french_elections.retrieval.selection import first_domain as seeded_first_domain

PROTOCOL_TEXT: Final[Path] = DOCS_DIR / "retrieval-protocol-v1.md"
SCRIPT_DIR: Final[Path] = Path(__file__).resolve().parent
CODER_B: Final[str] = "gemini-hydrogen"
INSTRUCTIONS: Final[dict[str, str]] = {
    "adjudicator": coding.ADJUDICATOR_INSTRUCTION,
    "coder": coding.CODER_INSTRUCTION,
    "guest": batches.GUEST_INSTRUCTION,
    "reader": batches.READER_INSTRUCTION,
    "screener": batches.SCREEN_INSTRUCTION,
    "speaker": batches.SPEAKER_INSTRUCTION,
}


def protocol_files() -> list[Path]:
    """Return the protocol files: the text, and each JSON or Python file of ``docs/protocol``."""
    files = [p for p in core.PROTOCOL_DIR.iterdir() if p.suffix in (".json", ".py")]
    return sorted([PROTOCOL_TEXT, *files])


def script_files() -> list[Path]:
    """Return the scripts of the package ``retrieval``, sorted."""
    return sorted(SCRIPT_DIR.glob("*.py"))


def hash_files(paths: Iterable[Path]) -> dict[str, str]:
    """Return the SHA-256 of each file. A key is the path relative to the repository root."""
    return {
        p.resolve().relative_to(REPO_ROOT).as_posix(): core.sha256_file(p) for p in sorted(paths)
    }


def init_run(
    run_dir: Path,
    lock_time: datetime,
    first_domain: str | None = None,
    *,
    files: Iterable[Path] | None = None,
    codebook_path: Path = core.CODEBOOK_PATH,
) -> dict[str, object]:
    """Write and lock ``run.json``. Return its content.

    T0 and the seed come from ``lock_time``. If ``first_domain`` is not given, the seeded
    order of ``selection.first_domain`` chooses it. The function refuses to write over an
    existing ``run.json``. Two calls with the same input give the same bytes.
    ``files`` replaces the protocol files (a test uses it).
    """
    path = run_dir / "run.json"
    if path.exists():
        raise FileExistsError(f"{path} exists: a run is locked once")
    t0 = core.t0_for_lock(lock_time)
    seed = core.seed_for(t0)
    info: dict[str, object] = {
        "protocol": core.PROTOCOL,
        "script_version": core.SCRIPT_VERSION,
        "lock_time_utc": lock_time.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "t0": t0.isoformat(),
        "seed": seed,
        "run_id": seed,
        "first_domain": first_domain or seeded_first_domain(seed, codebook_path),
        "hashes": hash_files([*(protocol_files() if files is None else files), *script_files()]),
        "instructions": {k: core.sha256_text(v) for k, v in sorted(INSTRUCTIONS.items())},
        "models": {"claude": batch.SETTINGS, "coder_b": CODER_B},
    }
    core.write_json(path, info)
    core.lock(run_dir, "run.json")
    return info
