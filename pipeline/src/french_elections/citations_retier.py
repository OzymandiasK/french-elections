"""Offline re-tier of claim citations with the P1-3 evidence tier rules.

P1-3 (fix the evidence tier rules) and P3-13 (question-specific tiers) change the tier
rules in `citations.py`. This module applies the new rules to an existing claims file.

Two commands:

- `retier fetch-doi` reads each unique DOI from Crossref once and writes a metadata
  cache (`data/processed/doi_metadata.json`). This is the only step that uses the
  network. It sends at most one request per second and retries transient errors.
- `retier run` computes the new tier of each citation from the URL, the DOI, the venue,
  the cached Crossref metadata and the claim type. It does not use the network. It
  writes a new claims file and a JSON report: tier counts before and after, the
  transition matrix, the count per rule name, and each changed citation.

The same URL or DOI gets the same tier in all claims of the same claim-type group
(decision 9). Only `fiscal_legal_feasibility` claims can differ, by P3-13.
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote, urlparse

import httpx
import typer
from pydantic import ValidationError

from french_elections.citations import (
    CROSSREF_WORKS_API,
    DEFAULT_USER_AGENT,
    RETRYABLE_HTTP_STATUS_CODES,
    TierDecision,
    _detect_meta_analysis_text,
    _doi_from_url,
    _extract_host_and_path,
    explain_evidence_tier,
    get_default_tier_4_disclosure,
    normalize_doi,
)
from french_elections.schemas import Claim, ConsensusStrength, EvidenceTier

DOI_METADATA_SCHEMA_VERSION = "doi-metadata-v1"
RETIER_REPORT_SCHEMA_VERSION = "retier-report-v1"
FISCAL_LEGAL_CLAIM_TYPE = "fiscal_legal_feasibility"

app = typer.Typer(
    help=(
        "Offline re-tier of claim citations (P1-3, fix the evidence tier rules; "
        "P3-13, question-specific tiers)."
    ),
    no_args_is_help=True,
)


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def citation_doi(citation: Mapping[str, Any]) -> str | None:
    """Return the normalized DOI of a citation, from the `doi` field or the URL."""
    raw = citation.get("doi")
    doi = normalize_doi(str(raw)) if raw else None
    return doi or _doi_from_url(citation.get("url"))


def normalize_url_key(url: str | None) -> str | None:
    """Return a comparison key for a URL: host without `www.`, path, query, no fragment.

    Wayback Machine URLs are unwrapped. The scheme and a trailing slash do not count.
    """
    if not url:
        return None
    host, path = _extract_host_and_path(url)
    if not host:
        return None
    query = urlparse(url.strip()).query
    key = f"{host}{path.rstrip('/')}"
    return f"{key}?{query}" if query else key


def iter_citations(
    records: Sequence[Mapping[str, Any]],
) -> Iterable[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Yield `(claim, citation)` pairs in file order."""
    for claim in records:
        for citation in claim.get("citations") or []:
            yield claim, citation


def collect_dois(records: Sequence[Mapping[str, Any]]) -> list[str]:
    """Return the sorted unique DOIs of all citations (DOI field or DOI URL)."""
    dois = {citation_doi(cit) for _, cit in iter_citations(records)}
    return sorted(doi for doi in dois if doi)


def _date_from_parts(value: object) -> str | None:
    """Convert a Crossref `date-parts` object to `YYYY`, `YYYY-MM` or `YYYY-MM-DD`."""
    if not isinstance(value, Mapping):
        return None
    parts = value.get("date-parts")
    if not (isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]):
        return None
    numbers = [p for p in parts[0][:3] if isinstance(p, int)]
    if not numbers:
        return None
    return "-".join(f"{n:04d}" if i == 0 else f"{n:02d}" for i, n in enumerate(numbers))


def parse_crossref_metadata(message: Mapping[str, Any]) -> dict[str, Any]:
    """Keep the Crossref fields that the re-tier needs: type, titles, date, authors."""

    def _first(value: object) -> str | None:
        if isinstance(value, list) and value:
            return " ".join(str(value[0]).split()) or None
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return None

    authors: list[str] = []
    for entry in message.get("author") or []:
        if not isinstance(entry, Mapping):
            continue
        given = str(entry.get("given") or "").strip()
        family = str(entry.get("family") or "").strip()
        name = " ".join(p for p in (given, family) if p) or str(entry.get("name") or "").strip()
        if name:
            authors.append(name)

    issued = None
    for key in ("issued", "published", "published-print", "published-online"):
        issued = _date_from_parts(message.get(key))
        if issued:
            break

    work_type = message.get("type")
    return {
        "type": str(work_type).lower() if work_type else None,
        "title": _first(message.get("title")),
        "container_title": _first(message.get("container-title")),
        "publisher": _first(message.get("publisher")),
        "issued": issued,
        "authors": authors,
    }


# ---------------------------------------------------------------------------
# Crossref fetch (network step)
# ---------------------------------------------------------------------------


def fetch_crossref_records(
    dois: Sequence[str],
    *,
    client: httpx.Client,
    cache: Mapping[str, Mapping[str, Any]] | None = None,
    min_interval_seconds: float = 1.0,
    max_retries: int = 3,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    mailto: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Read Crossref metadata for each DOI, with a cache, a rate limit and retries.

    Args:
        dois: Normalized DOIs to read.
        client: HTTP client. Its headers must carry the project User-Agent.
        cache: Records from an earlier run. A DOI with status 200 or 404 is not read again.
        min_interval_seconds: Minimum time between two requests (default 1 second).
        max_retries: Retries for HTTP 429, 5xx and transport errors.
        sleep: Sleep function (tests replace it).
        clock: Monotonic clock (tests replace it).
        mailto: Optional contact address for the Crossref polite pool.

    Returns:
        Mapping DOI -> record. A record has `status` (HTTP status, or `null` after a
        transport error), `fetched_at`, and the parsed fields when the status is 200.
    """
    records: dict[str, dict[str, Any]] = {}
    last_request = [float("-inf")]

    def _wait_turn() -> None:
        elapsed = clock() - last_request[0]
        if elapsed < min_interval_seconds:
            sleep(min_interval_seconds - elapsed)
        last_request[0] = clock()

    for doi in dois:
        cached = (cache or {}).get(doi)
        if cached is not None and cached.get("status") in (200, 404):
            records[doi] = dict(cached)
            continue

        params = {"mailto": mailto} if mailto else None
        url = f"{CROSSREF_WORKS_API}/{quote(doi, safe='/')}"
        record: dict[str, Any] = {"status": None, "error": None}
        for attempt in range(max_retries + 1):
            _wait_turn()
            try:
                response = client.get(url, params=params)
            except httpx.HTTPError as exc:
                record = {"status": None, "error": f"{type(exc).__name__}: {exc}"}
                if attempt < max_retries:
                    sleep(min(2.0**attempt, 30.0))
                    continue
                break
            if response.status_code in RETRYABLE_HTTP_STATUS_CODES and attempt < max_retries:
                retry_after = response.headers.get("retry-after", "")
                delay = float(retry_after) if retry_after.isdigit() else 2.0**attempt
                sleep(min(delay, 60.0))
                continue
            record = {"status": response.status_code, "error": None}
            if response.status_code == 200:
                message = response.json().get("message")
                if isinstance(message, Mapping):
                    record.update(parse_crossref_metadata(message))
            break
        record["fetched_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        records[doi] = record
    return records


# ---------------------------------------------------------------------------
# Re-tier (offline step)
# ---------------------------------------------------------------------------


class _UnionFind:
    """Small union-find over string keys (groups citations by shared URL or DOI)."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, key: str) -> str:
        self._parent.setdefault(key, key)
        root = key
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[key] != root:
            self._parent[key], key = root, self._parent[key]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[max(ra, rb)] = min(ra, rb)


def decide_citation_tier(
    citation: Mapping[str, Any],
    claim_type: str | None,
    doi_records: Mapping[str, Mapping[str, Any]],
) -> TierDecision:
    """Compute the tier of one citation with the cached Crossref metadata (no network)."""
    doi = citation_doi(citation)
    meta = doi_records.get(doi) if doi else None
    if meta is not None and meta.get("status") != 200:
        meta = None
    work_type = meta.get("type") if meta else None
    is_peer_reviewed = work_type == "journal-article"
    is_meta = (
        bool(doi)
        and is_peer_reviewed
        and _detect_meta_analysis_text(
            (meta or {}).get("title"),
            citation.get("title"),
            (meta or {}).get("container_title"),
        )
    )
    return explain_evidence_tier(
        url=citation.get("url"),
        doi=doi,
        venue_or_institution=citation.get("venue_or_institution"),
        is_meta_analysis=is_meta,
        is_peer_reviewed=is_peer_reviewed,
        claim_type=claim_type,
        work_type=work_type,
    )


def _tier_counts(values: Iterable[int]) -> dict[str, int]:
    counts = Counter(values)
    return {str(t): counts.get(t, 0) for t in (1, 2, 3, 4)}


def retier_payload(
    payload: Mapping[str, Any],
    doi_records: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply the P1-3 tier rules to a claims payload. Return `(new_payload, report)`.

    The input payload does not change. Only `tier` and `orientation_disclosure` of the
    citations change in the new payload.
    """
    new_payload = copy.deepcopy(dict(payload))
    records: list[dict[str, Any]] = new_payload.get("records") or []

    # 1. Raw decision for each citation.
    rows: list[dict[str, Any]] = []
    for claim in records:
        claim_type = claim.get("claim_type")
        for citation in claim.get("citations") or []:
            decision = decide_citation_tier(citation, claim_type, doi_records)
            rows.append(
                {
                    "claim": claim,
                    "citation": citation,
                    "group_class": "fiscal" if claim_type == FISCAL_LEGAL_CLAIM_TYPE else "other",
                    "doi": citation_doi(citation),
                    "url_key": normalize_url_key(citation.get("url")),
                    "old": int(citation["tier"]),
                    "decision": decision,
                }
            )

    # 2. Decision 9: one tier for one URL or DOI in each claim-type group.
    uf = _UnionFind()
    for idx, row in enumerate(rows):
        own = f"row:{idx}"
        uf.find(own)
        if row["doi"]:
            uf.union(own, f"doi:{row['doi']}")
        if row["url_key"]:
            uf.union(own, f"url:{row['url_key']}")
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for idx, row in enumerate(rows):
        groups[(uf.find(f"row:{idx}"), row["group_class"])].append(idx)

    harmonized: list[dict[str, Any]] = []
    for (_, group_class), members in groups.items():
        tiers = {rows[i]["decision"].tier for i in members}
        if len(tiers) <= 1:
            continue
        worst = max(tiers)
        chosen_rule = next(
            rows[i]["decision"].rule for i in members if rows[i]["decision"].tier == worst
        )
        harmonized.append(
            {
                "group_class": group_class,
                "url_keys": sorted({rows[i]["url_key"] or "" for i in members}),
                "dois": sorted({rows[i]["doi"] for i in members if rows[i]["doi"]}),
                "citations": [
                    {
                        "claim_id": rows[i]["claim"]["id"],
                        "citation_id": rows[i]["citation"]["id"],
                        "tier_by_rule": int(rows[i]["decision"].tier),
                        "rule": rows[i]["decision"].rule,
                    }
                    for i in members
                ],
                "chosen_tier": int(worst),
            }
        )
        for i in members:
            if rows[i]["decision"].tier != worst:
                rows[i]["decision"] = TierDecision(worst, f"duplicate_harmonized:{chosen_rule}")

    # 3. Same URL or DOI with a different tier only because of the claim type (P3-13).
    by_component: dict[str, set[int]] = defaultdict(set)
    for idx, row in enumerate(rows):
        by_component[uf.find(f"row:{idx}")].add(int(row["decision"].tier))
    claim_type_splits = sum(1 for tiers in by_component.values() if len(tiers) > 1)

    # 4. Write tiers and disclosures; collect the report rows.
    changed: list[dict[str, Any]] = []
    disclosures_added: list[dict[str, str]] = []
    disclosures_removed: list[dict[str, str]] = []
    missing_disclosures: list[dict[str, str]] = []
    rule_counts: Counter[str] = Counter()
    rule_counts_changed: Counter[str] = Counter()
    matrix: dict[str, dict[str, int]] = {
        str(a): {str(b): 0 for b in (1, 2, 3, 4)} for a in (1, 2, 3, 4)
    }
    for row in rows:
        citation = row["citation"]
        claim = row["claim"]
        new_tier = int(row["decision"].tier)
        rule = row["decision"].rule
        ids = {"claim_id": claim["id"], "citation_id": citation["id"]}
        rule_counts[rule] += 1
        matrix[str(row["old"])][str(new_tier)] += 1
        citation["tier"] = new_tier
        if new_tier == int(EvidenceTier.TIER_4) and citation.get("orientation_disclosure") is None:
            default = get_default_tier_4_disclosure(
                url=citation.get("url"),
                venue_or_institution=citation.get("venue_or_institution"),
            )
            if default is not None:
                citation["orientation_disclosure"] = default.model_dump()
                disclosures_added.append({**ids, "rule": rule})
            else:
                missing_disclosures.append({**ids, "url": citation.get("url") or ""})
        elif (
            new_tier != int(EvidenceTier.TIER_4)
            and row["old"] == int(EvidenceTier.TIER_4)
            and citation.get("orientation_disclosure") is not None
        ):
            citation["orientation_disclosure"] = None
            disclosures_removed.append(ids)
        if new_tier != row["old"]:
            rule_counts_changed[rule] += 1
            changed.append(
                {
                    **ids,
                    "claim_type": claim.get("claim_type"),
                    "url": citation.get("url"),
                    "doi": row["doi"],
                    "venue_or_institution": citation.get("venue_or_institution"),
                    "old_tier": row["old"],
                    "new_tier": new_tier,
                    "rule": rule,
                }
            )

    # 5. Claim checks after the re-tier.
    consensus_violations: list[dict[str, Any]] = []
    schema_failures: list[dict[str, str]] = []
    for claim in records:
        evaluation = claim.get("evaluation") or {}
        consensus = evaluation.get("consensus_strength")
        tiers = [int(c["tier"]) for c in claim.get("citations") or []]
        min_tier = min(tiers) if tiers else None
        if min_tier is not None and (
            (consensus == ConsensusStrength.HIGH.value and min_tier > 2)
            or (consensus == ConsensusStrength.MODERATE.value and min_tier > 3)
        ):
            consensus_violations.append(
                {"claim_id": claim["id"], "consensus_strength": consensus, "min_tier": min_tier}
            )
        try:
            Claim.model_validate(claim)
        except ValidationError as exc:
            schema_failures.append({"claim_id": claim["id"], "error": str(exc).splitlines()[0]})

    dois = sorted({row["doi"] for row in rows if row["doi"]})
    with_meta = [d for d in dois if (doi_records.get(d) or {}).get("status") == 200]
    report: dict[str, Any] = {
        "schema_version": RETIER_REPORT_SCHEMA_VERSION,
        "claim_count": len(records),
        "citation_count": len(rows),
        "tier_counts_before": _tier_counts(row["old"] for row in rows),
        "tier_counts_after": _tier_counts(int(row["decision"].tier) for row in rows),
        "transition_matrix": matrix,
        "changed_count": len(changed),
        "rule_counts": dict(sorted(rule_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "rule_counts_changed": dict(
            sorted(rule_counts_changed.items(), key=lambda kv: (-kv[1], kv[0]))
        ),
        "doi_metadata_coverage": {
            "unique_dois": len(dois),
            "with_metadata": len(with_meta),
            "without_metadata": [d for d in dois if d not in set(with_meta)],
        },
        "duplicate_groups_harmonized": harmonized,
        "url_or_doi_split_by_claim_type": claim_type_splits,
        "disclosures_added": disclosures_added,
        "disclosures_removed": disclosures_removed,
        "missing_disclosures": missing_disclosures,
        "consensus_violations": consensus_violations,
        "schema_failures": schema_failures,
        "changed": changed,
    }
    return new_payload, report


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Write JSON in the repository style: UTF-8, indent 2, final newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Typer commands
# ---------------------------------------------------------------------------


@app.command("fetch-doi")
def fetch_doi_command(
    claims: Annotated[Path, typer.Option("--claims", help="Claims JSON file.")],
    out: Annotated[Path, typer.Option("--out", help="DOI metadata cache to write.")],
    refresh: Annotated[
        bool, typer.Option("--refresh/--no-refresh", help="Read cached DOIs again.")
    ] = False,
    min_interval: Annotated[
        float, typer.Option("--min-interval", help="Seconds between requests (min 1).")
    ] = 1.0,
    max_retries: Annotated[int, typer.Option("--max-retries")] = 3,
    mailto: Annotated[
        str | None,
        typer.Option("--mailto", help="Optional contact address for the Crossref polite pool."),
    ] = None,
) -> None:
    """Read Crossref metadata for each unique DOI and write the cache (network step)."""
    payload = json.loads(claims.read_text(encoding="utf-8"))
    dois = collect_dois(payload.get("records") or [])
    cache: dict[str, Any] = {}
    if out.exists() and not refresh:
        cache = json.loads(out.read_text(encoding="utf-8")).get("records") or {}
    user_agent = f"{DEFAULT_USER_AGENT} (mailto:{mailto})" if mailto else DEFAULT_USER_AGENT
    with httpx.Client(
        timeout=httpx.Timeout(20.0),
        follow_redirects=True,
        headers={"User-Agent": user_agent, "Accept": "application/json"},
    ) as client:
        records = fetch_crossref_records(
            dois,
            client=client,
            cache=cache,
            min_interval_seconds=max(1.0, min_interval),
            max_retries=max_retries,
            mailto=mailto,
        )
    statuses = Counter(str(r.get("status")) for r in records.values())
    _write_json(
        out,
        {
            "schema_version": DOI_METADATA_SCHEMA_VERSION,
            "source": f"{CROSSREF_WORKS_API}/{{doi}}",
            "user_agent": DEFAULT_USER_AGENT,
            "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "claims_sha256": _sha256_file(claims),
            "doi_count": len(dois),
            "status_counts": dict(sorted(statuses.items())),
            "records": dict(sorted(records.items())),
        },
    )
    typer.echo(f"DOIs: {len(dois)}; statuses: {dict(sorted(statuses.items()))}; wrote {out}")


@app.command("run")
def run_command(
    claims: Annotated[Path, typer.Option("--claims", help="Claims JSON file to read.")],
    doi_metadata: Annotated[
        Path, typer.Option("--doi-metadata", help="DOI metadata cache from fetch-doi.")
    ],
    out: Annotated[Path, typer.Option("--out", help="New claims JSON file to write.")],
    report: Annotated[Path, typer.Option("--report", help="JSON report to write.")],
) -> None:
    """Compute the new tier of each citation offline and write claims and a report."""
    if out.resolve() == claims.resolve():
        raise typer.BadParameter("--out must differ from --claims (do not overwrite input).")
    payload = json.loads(claims.read_text(encoding="utf-8"))
    meta_payload = json.loads(doi_metadata.read_text(encoding="utf-8"))
    new_payload, report_payload = retier_payload(payload, meta_payload.get("records") or {})
    report_payload = {
        "inputs": {
            "claims": str(claims),
            "claims_sha256": _sha256_file(claims),
            "doi_metadata": str(doi_metadata),
            "doi_metadata_sha256": _sha256_file(doi_metadata),
        },
        **report_payload,
    }
    _write_json(out, new_payload)
    _write_json(report, report_payload)
    typer.echo(
        f"Citations: {report_payload['citation_count']}; changed: "
        f"{report_payload['changed_count']}; before {report_payload['tier_counts_before']}; "
        f"after {report_payload['tier_counts_after']}; consensus violations: "
        f"{len(report_payload['consensus_violations'])}; schema failures: "
        f"{len(report_payload['schema_failures'])}"
    )
