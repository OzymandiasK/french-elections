"""Tests of the offline re-tier command (`citations_retier.py`).

P1-3 (fix the evidence tier rules): the re-tier applies the new rules to a claims file.
The `run` step uses no network. The `fetch-doi` step is tested with a mock transport.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
from typer.testing import CliRunner

from french_elections.citations import (
    EXECUTIVE_COMMUNICATION_DISCLOSURE,
    PRESS_ARTICLE_DISCLOSURE,
)
from french_elections.citations_retier import (
    app,
    citation_doi,
    collect_dois,
    fetch_crossref_records,
    normalize_url_key,
    parse_crossref_metadata,
    retier_payload,
)

OLD_DISCLOSURE = {"fr": "Rapport parlementaire (Tier 4).", "en": "Parliamentary report (Tier 4)."}


def _cit(cid: str, url: str, tier: int, *, doi: str | None = None, venue: str = "X", **kw: Any):
    return {
        "id": cid,
        "title": kw.pop("title", "Title"),
        "authors": ["A"],
        "year": 2025,
        "venue_or_institution": venue,
        "tier": tier,
        "doi": doi,
        "url": url,
        "archive_url": None,
        "verified_at": "2026-12-15T00:00:00Z",
        "verification_source": "http",
        "excerpt": None,
        "stance": "supporting",
        "orientation_disclosure": kw.pop("orientation_disclosure", None),
    }


def _claim(cid: str, claim_type: str, consensus: str, citations: list[dict[str, Any]]):
    return {
        "id": cid,
        "claim_type": claim_type,
        "evaluation": {"consensus_strength": consensus},
        "citations": citations,
    }


DOI_RECORDS = {
    "10.5089/9781475576443.001": {"status": 200, "type": "journal-article", "title": "WP"},
    "10.1093/oep/gpv027": {
        "status": 200,
        "type": "journal-article",
        "title": "What fiscal policy is most effective? A meta-regression analysis",
    },
    "10.1257/aer.103.3.117": {"status": 200, "type": "journal-article", "title": "Growth"},
    "10.1007/978-3-030-92377-8_3": {"status": 200, "type": "book-chapter", "title": "Drivers"},
}


def _payload() -> dict[str, Any]:
    senat = "https://www.senat.fr/rap/r24-807-1/r24-807-122.html"
    return {
        "schema_version": "0.2.0",
        "records": [
            _claim(
                "clm-a",
                "empirical_fact",
                "high",
                [
                    _cit("c-senat-t2", senat, 2, venue="Sénat"),
                    _cit("c-imf", "https://doi.org/10.5089/9781475576443.001", 2),
                    _cit("c-meta", "https://doi.org/10.1093/oep/gpv027", 2),
                    _cit("c-chapter", "https://doi.org/10.1007/978-3-030-92377-8_3", 2),
                ],
            ),
            _claim(
                "clm-b",
                "fiscal_legal_feasibility",
                "moderate",
                [
                    _cit(
                        "c-senat-t4",
                        senat,
                        4,
                        venue="Sénat",
                        orientation_disclosure=OLD_DISCLOSURE,
                    ),
                    _cit(
                        "c-press",
                        "https://www.publicsenat.fr/actualites/x",
                        2,
                        venue="Public Sénat (rapport de la Cour des comptes)",
                    ),
                    _cit("c-exec", "https://presse.economie.gouv.fr/ppe3/", 2),
                    _cit(
                        "c-law",
                        "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32003L0086",
                        2,
                    ),
                    _cit(
                        "c-aer-nber",
                        "https://www.nber.org/papers/w18779",
                        2,
                        doi="10.1257/aer.103.3.117",
                    ),
                ],
            ),
        ],
    }


def _by_id(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for r in payload["records"] for c in r["citations"]}


def test_retier_applies_the_p1_3_rules_and_reports_them() -> None:
    original = _payload()
    new_payload, report = retier_payload(original, DOI_RECORDS)
    tiers = {cid: c["tier"] for cid, c in _by_id(new_payload).items()}
    assert tiers == {
        "c-senat-t2": 3,
        "c-imf": 3,
        "c-meta": 1,
        "c-chapter": 3,
        "c-senat-t4": 3,
        "c-press": 4,
        "c-exec": 4,
        "c-law": 1,
        "c-aer-nber": 2,
    }
    # The input does not change.
    assert _by_id(original)["c-senat-t2"]["tier"] == 2
    assert report["tier_counts_before"] == {"1": 0, "2": 8, "3": 0, "4": 1}
    assert report["tier_counts_after"] == {"1": 2, "2": 1, "3": 4, "4": 2}
    assert report["transition_matrix"]["2"] == {"1": 2, "2": 1, "3": 3, "4": 2}
    assert report["transition_matrix"]["4"]["3"] == 1
    assert report["changed_count"] == 8
    rules = {c["citation_id"]: c["rule"] for c in report["changed"]}
    assert rules["c-imf"] == "tier3_doi_prefix"
    assert rules["c-meta"] == "meta_analysis_doi"
    assert rules["c-chapter"] == "non_journal_work_type"
    assert rules["c-press"] == "press_host"
    assert rules["c-exec"] == "executive_communication"
    assert rules["c-law"] == "primary_legal_text_fiscal"
    assert "c-aer-nber" not in rules
    assert sum(report["rule_counts"].values()) == report["citation_count"] == 9


def test_retier_disclosures_and_claim_checks() -> None:
    new_payload, report = retier_payload(_payload(), DOI_RECORDS)
    cits = _by_id(new_payload)
    assert cits["c-press"]["orientation_disclosure"] == PRESS_ARTICLE_DISCLOSURE.model_dump()
    assert cits["c-exec"]["orientation_disclosure"] == (
        EXECUTIVE_COMMUNICATION_DISCLOSURE.model_dump()
    )
    # A Tier 4 disclosure is removed when the citation leaves Tier 4.
    assert cits["c-senat-t4"]["orientation_disclosure"] is None
    assert report["disclosures_removed"] == [{"claim_id": "clm-b", "citation_id": "c-senat-t4"}]
    assert report["missing_disclosures"] == []
    # clm-a keeps a Tier 1 citation; clm-b keeps Tier 1-3 citations: no violation.
    assert report["consensus_violations"] == []


def test_retier_reports_consensus_violation_without_fixing_it() -> None:
    payload = {
        "records": [
            _claim(
                "clm-high",
                "causal_policy",
                "high",
                [_cit("c1", "https://www.senat.fr/rap/x.html", 2, venue="Sénat")],
            )
        ]
    }
    new_payload, report = retier_payload(payload, {})
    assert report["consensus_violations"] == [
        {"claim_id": "clm-high", "consensus_strength": "high", "min_tier": 3}
    ]
    assert new_payload["records"][0]["evaluation"]["consensus_strength"] == "high"


def test_same_url_gets_one_tier_in_one_claim_type_group() -> None:
    url = "https://www.vie-publique.fr/files/rapport/pdf/297428.pdf"
    payload = {
        "records": [
            _claim(
                "c1", "empirical_fact", "moderate", [_cit("a", url, 2, venue="Cour des comptes")]
            ),
            _claim("c2", "causal_policy", "moderate", [_cit("b", url, 2, venue="Vie-publique")]),
            _claim(
                "c3",
                "fiscal_legal_feasibility",
                "moderate",
                [_cit("c", url + "#page=3", 2, venue="Cour des comptes")],
            ),
        ]
    }
    new_payload, report = retier_payload(payload, {})
    tiers = {cid: c["tier"] for cid, c in _by_id(new_payload).items()}
    # The most conservative tier wins inside the group of the other claim types.
    assert tiers == {"a": 3, "b": 3, "c": 2}
    assert len(report["duplicate_groups_harmonized"]) == 1
    group = report["duplicate_groups_harmonized"][0]
    assert group["group_class"] == "other" and group["chosen_tier"] == 3
    assert {c["rule"] for c in report["changed"]} == {
        "duplicate_harmonized:hosted_copy_official_body",
        "hosted_copy_official_body",
    }


def test_url_key_and_doi_helpers() -> None:
    assert normalize_url_key("https://www.senat.fr/rap/x.html/") == "senat.fr/rap/x.html"
    assert normalize_url_key("http://senat.fr/rap/x.html#p2") == "senat.fr/rap/x.html"
    assert normalize_url_key("https://ec.europa.eu/eurostat/api?geo=FR") == (
        "ec.europa.eu/eurostat/api?geo=FR"
    )
    assert citation_doi({"doi": None, "url": "https://doi.org/10.1093/OEP/gpv027"}) == (
        "10.1093/oep/gpv027"
    )
    assert citation_doi({"doi": "10.3386/W1", "url": "https://www.nber.org/papers/w1"}) == (
        "10.3386/w1"
    )
    assert collect_dois(_payload()["records"]) == sorted(DOI_RECORDS)


def test_parse_crossref_metadata_keeps_needed_fields() -> None:
    parsed = parse_crossref_metadata(
        {
            "type": "Journal-Article",
            "title": ["  A   meta-analysis "],
            "container-title": ["Oxford Economic Papers"],
            "issued": {"date-parts": [[2015, 7, 3]]},
            "author": [{"given": "Sebastian", "family": "Gechert"}, {"name": "IMF Staff"}],
        }
    )
    assert parsed == {
        "type": "journal-article",
        "title": "A meta-analysis",
        "container_title": "Oxford Economic Papers",
        "publisher": None,
        "issued": "2015-07-03",
        "authors": ["Sebastian Gechert", "IMF Staff"],
    }


def test_fetch_crossref_records_rate_limit_retries_and_cache() -> None:
    calls: list[str] = []
    request_times: list[float] = []
    replies = {
        "10.1/ok": [httpx.Response(429, headers={"retry-after": "2"}), "ok"],
        "10.1/missing": [httpx.Response(404, json={"status": "failed"})],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        doi = request.url.path.split("/works/", 1)[1]
        calls.append(doi)
        request_times.append(now[0])
        reply = replies[doi].pop(0)
        if reply == "ok":
            return httpx.Response(
                200, json={"message": {"type": "journal-article", "title": ["T"]}}
            )
        return reply

    now = [0.0]
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    client = httpx.Client(
        transport=httpx.MockTransport(handler), headers={"User-Agent": "french-elections/test"}
    )
    cache = {"10.1/cached": {"status": 200, "type": "book"}}
    records = fetch_crossref_records(
        ["10.1/cached", "10.1/ok", "10.1/missing"],
        client=client,
        cache=cache,
        sleep=fake_sleep,
        clock=lambda: now[0],
    )
    assert calls == ["10.1/ok", "10.1/ok", "10.1/missing"]
    assert records["10.1/cached"] == {"status": 200, "type": "book"}
    assert records["10.1/ok"]["status"] == 200 and records["10.1/ok"]["type"] == "journal-article"
    assert records["10.1/missing"]["status"] == 404
    # Retry-After is honoured, and two requests are never closer than one second.
    assert 2.0 in sleeps
    gaps = [b - a for a, b in zip(request_times, request_times[1:], strict=False)]
    assert gaps and min(gaps) >= 1.0


def test_cli_run_writes_claims_and_report_and_refuses_overwrite(tmp_path: Path) -> None:
    claims = tmp_path / "claims.json"
    claims.write_text(json.dumps(_payload(), ensure_ascii=False), encoding="utf-8")
    meta = tmp_path / "doi_metadata.json"
    meta.write_text(json.dumps({"records": DOI_RECORDS}), encoding="utf-8")
    out = tmp_path / "out" / "claims_retiered.json"
    report = tmp_path / "out" / "report.json"
    runner = CliRunner()
    args = ["run", "--claims", str(claims), "--doi-metadata", str(meta)]
    result = runner.invoke(app, [*args, "--out", str(out), "--report", str(report)])
    assert result.exit_code == 0, result.output
    written = json.loads(out.read_text(encoding="utf-8"))
    assert _by_id(written)["c-imf"]["tier"] == 3
    report_payload = json.loads(report.read_text(encoding="utf-8"))
    assert report_payload["inputs"]["claims_sha256"]
    assert report_payload["changed_count"] == 8
    assert out.read_text(encoding="utf-8").endswith("\n")

    refused = runner.invoke(app, [*args, "--out", str(claims), "--report", str(report)])
    assert refused.exit_code != 0
