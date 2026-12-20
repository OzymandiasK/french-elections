"""Comprehensive unit tests for config, French typography utilities, and Pydantic v2 schemas."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from french_elections import config
from french_elections.schemas import (
    SUPPORT_TIER_LABELS,
    AuditReport,
    AxisWeights,
    BilingualText,
    BlindBatchEnvelope,
    BlindProposition,
    CalibrationBenchmarkResult,
    Candidate,
    CandidateCoordinates,
    CandidatePolling,
    CandidateStance,
    CandidateStatus,
    CandidateVeracitySummary,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimRevision,
    ClaimSourceType,
    ClaimType,
    ConsensusRange,
    ConsensusStrength,
    CounterfactualFramingResult,
    CoverageSymmetryResult,
    CrossModelScores,
    DomainCoordinate,
    EditorialAnnotation,
    EvidenceTier,
    InterRaterReliabilityResult,
    PolicyDomain,
    Poll,
    PollResult,
    PollWaveEntry,
    PortraitCredit,
    QuizItem,
    QuizTier,
    SchoolOfThought,
    SupportTier,
    TopicBrief,
    support_tier_from_score,
)
from french_elections.typography import (
    NBSP,
    NNBSP,
    apply_french_guillemets,
    check_french_typography,
    format_french_number,
    format_french_percent,
    format_french_typography,
    is_valid_french_typography,
    quote_fr,
)

# ---------------------------------------------------------------------------
# Shared test fixtures / builders
# ---------------------------------------------------------------------------


def _bilingual(fr: str = "Texte français", en: str = "English text") -> BilingualText:
    return BilingualText(fr=fr, en=en)


def _now() -> datetime:
    return datetime(2026, 12, 15, 18, 0, tzinfo=UTC)


def _make_citation(
    *,
    cit_id: str = "cit-insee-2026",
    tier: EvidenceTier = EvidenceTier.TIER_2,
    doi: str | None = None,
    orientation_disclosure: BilingualText | None = None,
) -> Citation:
    return Citation(
        id=cit_id,
        title="Comptes nationaux 2025",
        authors=["INSEE"],
        year=2026,
        venue_or_institution="INSEE",
        tier=tier,
        doi=doi,
        url="https://www.insee.fr/fr/statistiques/8000001",
        verified_at=_now(),
        verification_source="insee",
        stance="supporting",
        orientation_disclosure=orientation_disclosure,
    )


def _make_evaluation(
    *,
    score: float | None = 72.0,
    support_tier: SupportTier | None = None,
    consensus: ConsensusStrength = ConsensusStrength.HIGH,
    schools: list[SchoolOfThought] | None = None,
    cross_model: CrossModelScores | None = None,
) -> ClaimEvaluation:
    return ClaimEvaluation(
        empirical_support_score=score,
        support_tier=support_tier,
        consensus_strength=consensus,
        synthesis=_bilingual("Synthèse empirique.", "Empirical synthesis."),
        steelman=_bilingual("Interprétation favorable.", "Charitable interpretation."),
        counter_evidence=_bilingual("Contre-arguments méthodologiques.", "Counter-evidence."),
        schools_of_thought=schools if schools is not None else [],
        cross_model_scores=cross_model,
        evaluated_at=_now(),
    )


# ---------------------------------------------------------------------------
# 1. Config constants & paths
# ---------------------------------------------------------------------------


class TestConfig:
    def test_methodology_constants(self) -> None:
        assert config.POLL_THRESHOLD_PCT == 2.0
        assert config.POLL_MIN_WAVES == 3
        assert config.POLL_MIN_INSTITUTES == 2
        assert config.POLL_WINDOW_DAYS == 90
        assert config.POLL_HALF_LIFE_DAYS == 21.0
        assert config.DISAGREEMENT_THRESHOLD == 15.0
        assert config.CORE_QUIZ_COUNT == 15
        assert config.MIN_ANON_RESPONDENTS == 25
        assert config.CONSENSUS_WEIGHTS == {
            "high": 1.00,
            "moderate": 0.60,
            "contested": 0.25,
            "insufficient_data": 0.00,
        }

    def test_repo_and_data_paths(self) -> None:
        assert config.PIPELINE_DIR.name == "pipeline"
        assert config.REPO_ROOT.name == "french-elections"
        assert config.DOCS_DIR == config.REPO_ROOT / "docs"
        assert config.DATA_DIR == config.REPO_ROOT / "data"
        assert config.DATA_CACHE_DIR == config.DATA_DIR / "cache"
        assert (config.DOCS_DIR / "methodology.md").is_file()

    def test_core_domains_match_enum(self) -> None:
        assert set(config.CORE_DOMAINS) == {d.value for d in PolicyDomain}
        assert len(PolicyDomain) == 8


# ---------------------------------------------------------------------------
# 2. Imprimerie nationale French typography utilities
# ---------------------------------------------------------------------------


class TestFrenchTypography:
    def test_format_high_punctuation_nnbsp(self) -> None:
        raw = "Analyse : 24,5 % des électeurs ! Est-ce fiable ? Oui ; vérifions."
        formatted = format_french_typography(raw)
        assert formatted == (
            f"Analyse{NNBSP}: 24,5{NNBSP}% des électeurs{NNBSP}! "
            f"Est-ce fiable{NNBSP}? Oui{NNBSP}; vérifions."
        )
        assert is_valid_french_typography(formatted)

    def test_format_fixes_missing_space_and_nbsp(self) -> None:
        raw = f"Score: 80% et alerte{NBSP}!"
        formatted = format_french_typography(raw)
        assert formatted == f"Score{NNBSP}: 80{NNBSP}% et alerte{NNBSP}!"
        assert check_french_typography(formatted) == []

    def test_preserves_consecutive_punctuation(self) -> None:
        formatted = format_french_typography("Vraiment ?!")
        assert formatted == f"Vraiment{NNBSP}?!"
        assert check_french_typography(formatted) == []

    def test_guillemets_conversion_and_quote_helper(self) -> None:
        raw = 'Le rapport indique "une baisse de 12 %" en 2026.'
        formatted = format_french_typography(raw)
        assert formatted == (
            f"Le rapport indique «{NNBSP}une baisse de 12{NNBSP}%{NNBSP}» en 2026."
        )
        assert check_french_typography(formatted) == []

        assert apply_french_guillemets("«texte» et « autre »") == (
            f"«{NNBSP}texte{NNBSP}» et «{NNBSP}autre{NNBSP}»"
        )
        assert quote_fr("Bas les masques !") == f"«{NNBSP}Bas les masques{NNBSP}!{NNBSP}»"
        assert is_valid_french_typography(quote_fr("Bas les masques !"))

    def test_protects_urls_dois_and_timestamps(self) -> None:
        raw = (
            "Débat de 20:00 (extrait à 01:12:45) : "
            "voir https://insee.fr/fr/statistiques:123?a=1, doi:10.1257/aer.20201234 "
            "et 10.1257/aer.20201234 ou 10.1000/ref:2026."
        )
        formatted = format_french_typography(raw)
        assert "20:00" in formatted
        assert "01:12:45" in formatted
        assert "https://insee.fr/fr/statistiques:123?a=1" in formatted
        assert "doi:10.1257/aer.20201234" in formatted
        assert "10.1257/aer.20201234" in formatted
        assert "10.1000/ref:2026" in formatted
        assert f"){NNBSP}:" in formatted
        assert check_french_typography(formatted) == []
        assert check_french_typography("Voir 10.1257/aer.20201234.") == []

    def test_idempotence(self) -> None:
        raw = 'Citation : "Hausse de 3,5 % ?" Voir https://example.fr/test:1 à 19:30 !'
        once = format_french_typography(raw)
        twice = format_french_typography(once)
        assert once == twice

    def test_format_french_number_and_percent(self) -> None:
        assert format_french_number(0) == "0"
        assert format_french_number(1234567) == f"1{NNBSP}234{NNBSP}567"
        assert format_french_number(-4200.5, decimals=1) == f"-4{NNBSP}200,5"
        assert format_french_number(2.5, decimals=2, signed=True) == "+2,50"
        assert format_french_number(-0.0001, decimals=1) == "0,0"
        assert format_french_number(Decimal("12345.678"), decimals=2) == f"12{NNBSP}345,68"
        assert format_french_percent(24.5) == f"24,5{NNBSP}%"
        assert format_french_percent(2.0, decimals=1, signed=True) == f"+2,0{NNBSP}%"
        assert format_french_percent(100, decimals=0) == f"100{NNBSP}%"

    def test_format_french_number_rejects_invalid_inputs(self) -> None:
        with pytest.raises(TypeError):
            format_french_number(True)
        with pytest.raises(ValueError):
            format_french_number(float("nan"))
        with pytest.raises(ValueError):
            format_french_number(float("inf"))
        with pytest.raises(ValueError):
            format_french_number(1.23, decimals=-1)

    def test_linter_detects_all_rule_violations(self) -> None:
        bad = 'Taux : 2.5% dans «le rapport» et "citation"!'
        issues = check_french_typography(bad)
        rules = {issue.rule for issue in issues}
        assert rules == {
            "high_punctuation_space",
            "anglo_decimal",
            "guillemet_open_space",
            "guillemet_close_space",
            "straight_double_quotes",
        }
        assert not is_valid_french_typography(bad)
        assert all(str(issue) for issue in issues)

    def test_linter_ignores_version_numbers_and_abbreviations(self) -> None:
        clean = f"Version v0.1.0 (Art. 9){NNBSP}: conformité 100{NNBSP}%."
        assert check_french_typography(clean) == []


# ---------------------------------------------------------------------------
# 3. Enums, BilingualText & rubric helper
# ---------------------------------------------------------------------------


class TestEnumsAndRubric:
    def test_bilingual_text_validation(self) -> None:
        bt = BilingualText(fr="  Bonjour  ", en="  Hello  ")
        assert bt.fr == "Bonjour"
        assert bt.en == "Hello"

        with pytest.raises(ValidationError):
            BilingualText(fr="   ", en="Hello")
        with pytest.raises(ValidationError):
            BilingualText(fr="Bonjour", en="")
        with pytest.raises(ValidationError):
            BilingualText(fr="Bonjour", en="Hello", extra_lang="Hola")  # type: ignore[call-arg]

    @pytest.mark.parametrize(
        ("score", "expected"),
        [
            (0.0, SupportTier.CONTRADICTED),
            (19.0, SupportTier.CONTRADICTED),
            (19.999, SupportTier.CONTRADICTED),
            (20.0, SupportTier.MOSTLY_CONTRADICTED),
            (39.9, SupportTier.MOSTLY_CONTRADICTED),
            (40.0, SupportTier.MIXED_NUANCED),
            (59.9, SupportTier.MIXED_NUANCED),
            (60.0, SupportTier.MOSTLY_SUPPORTED),
            (79.9, SupportTier.MOSTLY_SUPPORTED),
            (80.0, SupportTier.SUPPORTED),
            (100.0, SupportTier.SUPPORTED),
        ],
    )
    def test_support_tier_from_score_boundaries(
        self, score: float, expected: SupportTier
    ) -> None:
        assert support_tier_from_score(score) is expected

    @pytest.mark.parametrize("bad_score", [-0.1, 100.1, math.nan, math.inf, -math.inf])
    def test_support_tier_from_score_rejects_out_of_bounds(self, bad_score: float) -> None:
        with pytest.raises(ValueError):
            support_tier_from_score(bad_score)

    def test_support_tier_rejects_bool(self) -> None:
        with pytest.raises(TypeError):
            support_tier_from_score(True)

    def test_consensus_weights_and_evidence_tiers(self) -> None:
        assert ConsensusStrength.HIGH.weight == 1.00
        assert ConsensusStrength.MODERATE.weight == 0.60
        assert ConsensusStrength.CONTESTED.weight == 0.25
        assert ConsensusStrength.INSUFFICIENT_DATA.weight == 0.00
        assert set(SUPPORT_TIER_LABELS) == set(SupportTier)
        assert EvidenceTier.TIER_1 < EvidenceTier.TIER_2 < EvidenceTier.TIER_3 < EvidenceTier.TIER_4
        assert int(EvidenceTier.TIER_4) == 4


# ---------------------------------------------------------------------------
# 4. Poll & Candidate entities
# ---------------------------------------------------------------------------


class TestPollAndCandidateSchemas:
    def test_valid_poll_and_1977_law_fields(self) -> None:
        poll = Poll(
            id="ifop-2026-12-01-h1",
            pollster="IFOP",
            commissioner="Le Figaro / LCI",
            fieldwork_start=date(2026, 11, 28),
            fieldwork_end=date(2026, 11, 30),
            publication_date=date(2026, 12, 1),
            sample_size=1500,
            sampling_method="Méthode des quotas",
            margin_of_error=2.5,
            hypothesis_label="Hypothèse A — Bloc central uni",
            is_primary_hypothesis=True,
            source_url="https://www.ifop.com/publication/presidentielle-2027-dec-2026/",
            results=[
                PollResult(
                    candidate_id="candidate-a",
                    candidate_name="Candidate A",
                    voting_intention_pct=31.0,
                ),
                PollResult(
                    candidate_id="candidate-b",
                    candidate_name="Candidate B",
                    voting_intention_pct=21.5,
                ),
            ],
        )
        assert poll.sample_size == 1500
        assert Poll.model_validate_json(poll.model_dump_json()) == poll

    @pytest.mark.parametrize(
        "missing_field",
        [
            "pollster",
            "commissioner",
            "fieldwork_start",
            "fieldwork_end",
            "sample_size",
            "sampling_method",
            "margin_of_error",
        ],
    )
    def test_poll_requires_1977_law_fields(self, missing_field: str) -> None:
        payload = {
            "id": "ipsos-2026-12",
            "pollster": "Ipsos",
            "commissioner": "Le Monde",
            "fieldwork_start": date(2026, 12, 1),
            "fieldwork_end": date(2026, 12, 3),
            "sample_size": 1000,
            "sampling_method": "Quotas",
            "margin_of_error": 3.1,
            "hypothesis_label": "Baseline",
            "source_url": "https://www.ipsos.com/fr-fr/sondage-2027",
            "results": [
                {
                    "candidate_id": "candidate-a",
                    "candidate_name": "Candidate A",
                    "voting_intention_pct": 25.0,
                }
            ],
        }
        del payload[missing_field]
        with pytest.raises(ValidationError):
            Poll(**payload)

    def test_poll_date_order_duplicates_and_total_cap(self) -> None:
        base = {
            "id": "elabe-2026-12",
            "pollster": "Elabe",
            "commissioner": "BFMTV",
            "fieldwork_start": date(2026, 12, 5),
            "fieldwork_end": date(2026, 12, 4),  # invalid order
            "sample_size": 1000,
            "sampling_method": "Quotas",
            "margin_of_error": 3.0,
            "hypothesis_label": "H1",
            "source_url": "https://elabe.fr/2027/",
            "results": [
                PollResult(
                    candidate_id="cand-a",
                    candidate_name="Cand A",
                    voting_intention_pct=30.0,
                )
            ],
        }
        with pytest.raises(ValidationError, match="fieldwork_end"):
            Poll(**base)

        base["fieldwork_end"] = date(2026, 12, 6)
        base["publication_date"] = date(2026, 12, 5)
        with pytest.raises(ValidationError, match="publication_date"):
            Poll(**base)

        base["publication_date"] = date(2026, 12, 7)
        base["results"] = [
            PollResult(candidate_id="cand-a", candidate_name="A", voting_intention_pct=20.0),
            PollResult(candidate_id="cand-a", candidate_name="A", voting_intention_pct=15.0),
        ]
        with pytest.raises(ValidationError, match="Duplicate candidate_id"):
            Poll(**base)

        base["results"] = [
            PollResult(candidate_id="cand-a", candidate_name="A", voting_intention_pct=60.0),
            PollResult(candidate_id="cand-b", candidate_name="B", voting_intention_pct=50.0),
        ]
        with pytest.raises(ValidationError, match="105%"):
            Poll(**base)

    def test_candidate_full_roundtrip_and_validators(self) -> None:
        credit = PortraitCredit(
            candidate_id="claire-dupont",
            asset_path="data/portraits/claire-dupont.webp",
            style_spec="editorial-ink-v1",
            generated_at=_now(),
            generator_or_artist="Editorial Studio Pipeline",
            alt_text=_bilingual("Portrait de Claire Dupont", "Portrait of Claire Dupont"),
            sha256="A" * 64,
        )
        assert credit.sha256 == "a" * 64

        candidate = Candidate(
            id="claire-dupont",
            name="Claire Dupont",
            party="Mouvement Républicain Test",
            party_short="MRT",
            status=CandidateStatus.ACTIVE,
            portrait_asset=credit.asset_path,
            portrait_credit=credit,
            polling=CandidatePolling(
                weighted_pct=14.6,
                as_of_date=date(2026, 12, 15),
                wave_count_90d=6,
                institute_count_90d=4,
                qualifying_waves_90d=6,
                qualifying_institutes_90d=4,
                alt_hypothesis_min_pct=12.0,
                alt_hypothesis_max_pct=16.5,
                historical_waves=[
                    PollWaveEntry(
                        poll_id="ifop-2026-12-01-h1",
                        pollster="IFOP",
                        fieldwork_end=date(2026, 11, 30),
                        voting_intention_pct=15.0,
                    )
                ],
            ),
            coordinates=CandidateCoordinates(
                x=0.25,
                y=0.40,
                domain_breakdowns={
                    PolicyDomain.ECONOMY_TAX: DomainCoordinate(x=0.35, y=0.10, item_count=4)
                },
                ches_reference_x=0.20,
                ches_reference_y=0.35,
                ches_delta=0.07,
            ),
            veracity_summary=CandidateVeracitySummary(
                weighted_score=68.4,
                scored_claim_count=12,
                insufficient_data_count=1,
                normative_claim_count=3,
                by_claim_type={ClaimType.EMPIRICAL_FACT: 74.0},
                by_consensus_strength={ConsensusStrength.HIGH: 8, ConsensusStrength.MODERATE: 4},
                by_domain={PolicyDomain.BUDGET_DEBT: 62.5},
            ),
            voting_record_summary=_bilingual("Votes cohérents.", "Consistent voting record."),
            fiscal_summary=_bilingual("Coût chiffré.", "Costed fiscal plan."),
        )
        # Support tier auto-derived from weighted_score=68.4
        assert candidate.veracity_summary.support_tier is SupportTier.MOSTLY_SUPPORTED
        assert Candidate.model_validate_json(candidate.model_dump_json()) == candidate

    def test_candidate_coordinate_and_veracity_bounds(self) -> None:
        with pytest.raises(ValidationError):
            CandidateCoordinates(x=1.2, y=0.0)
        with pytest.raises(ValidationError):
            CandidateCoordinates(x=0.0, y=-1.01)
        with pytest.raises(ValidationError):
            CandidateCoordinates(
                x=0.0,
                y=0.0,
                domain_breakdowns={PolicyDomain.HEALTH: DomainCoordinate(x=-1.5, y=0.0)},
            )

        with pytest.raises(ValidationError, match="does not match"):
            CandidateVeracitySummary(
                weighted_score=85.0,
                support_tier=SupportTier.CONTRADICTED,
            )
        with pytest.raises(ValidationError, match="normative_value"):
            CandidateVeracitySummary(
                weighted_score=50.0,
                by_claim_type={ClaimType.NORMATIVE_VALUE: 50.0},
            )
        with pytest.raises(ValidationError, match="must be None"):
            CandidateVeracitySummary(weighted_score=None, support_tier=SupportTier.MIXED_NUANCED)

        with pytest.raises(ValidationError, match="alt_hypothesis_min_pct"):
            CandidatePolling(
                weighted_pct=10.0,
                as_of_date=date(2026, 12, 15),
                alt_hypothesis_min_pct=15.0,
                alt_hypothesis_max_pct=12.0,
            )

        # Regression: qualifying counts cannot exceed total counts even when total is 0
        with pytest.raises(ValidationError, match="qualifying_waves_90d"):
            CandidatePolling(
                weighted_pct=5.0,
                as_of_date=date(2026, 12, 15),
                wave_count_90d=0,
                qualifying_waves_90d=3,
            )
        with pytest.raises(ValidationError, match="qualifying_institutes_90d"):
            CandidatePolling(
                weighted_pct=5.0,
                as_of_date=date(2026, 12, 15),
                wave_count_90d=3,
                qualifying_waves_90d=3,
                institute_count_90d=0,
                qualifying_institutes_90d=2,
            )

        with pytest.raises(ValidationError, match="portrait_credit.candidate_id"):
            Candidate(
                id="cand-a",
                name="Cand A",
                party="Party",
                status=CandidateStatus.ACTIVE,
                portrait_asset="data/portraits/cand-a.webp",
                portrait_credit=PortraitCredit(
                    candidate_id="cand-b",
                    asset_path="data/portraits/cand-b.webp",
                    style_spec="v1",
                    generated_at=_now(),
                    generator_or_artist="Studio",
                    alt_text=_bilingual(),
                ),
                polling=CandidatePolling(weighted_pct=5.0, as_of_date=date(2026, 12, 15)),
                coordinates=CandidateCoordinates(x=0.0, y=0.0),
                veracity_summary=CandidateVeracitySummary(),
            )


# ---------------------------------------------------------------------------
# 5. Citations, Claims, Evaluations & CrossModelScores
# ---------------------------------------------------------------------------


class TestClaimsAndCitations:
    def test_tier4_citation_requires_orientation_disclosure(self) -> None:
        with pytest.raises(ValidationError, match="orientation_disclosure"):
            _make_citation(tier=EvidenceTier.TIER_4, orientation_disclosure=None)

        cit = _make_citation(
            cit_id="cit-thinktank",
            tier=EvidenceTier.TIER_4,
            orientation_disclosure=_bilingual(
                "Think tank libéral financé par des entreprises.",
                "Market-oriented think tank funded by corporate sponsors.",
            ),
        )
        assert cit.tier is EvidenceTier.TIER_4

    def test_citation_doi_validation(self) -> None:
        valid = _make_citation(doi="10.1257/aer.20201234")
        assert valid.doi == "10.1257/aer.20201234"
        with pytest.raises(ValidationError, match="DOI"):
            _make_citation(doi="not-a-doi")

    def test_cross_model_scores_and_escalation_rule(self) -> None:
        # Within threshold (exact boundary 15.0) and matching consensus -> no escalation needed
        ok = CrossModelScores(
            gemini_score=65.0,
            claude_score=80.0,
            gemini_consensus=ConsensusStrength.HIGH,
            claude_consensus=ConsensusStrength.HIGH,
        )
        assert ok.score_delta == 15.0
        assert not ok.reconciliation_triggered

        # Exceeds 15.0 without reconciliation -> rejected
        with pytest.raises(ValidationError, match="reconciliation_triggered"):
            CrossModelScores(
                gemini_score=60.0,
                claude_score=75.1,
                gemini_consensus=ConsensusStrength.MODERATE,
                claude_consensus=ConsensusStrength.MODERATE,
                reconciliation_triggered=False,
            )

        # Consensus mismatch without reconciliation -> rejected
        with pytest.raises(ValidationError, match="reconciliation_triggered"):
            CrossModelScores(
                gemini_score=70.0,
                claude_score=72.0,
                gemini_consensus=ConsensusStrength.HIGH,
                claude_consensus=ConsensusStrength.MODERATE,
                reconciliation_triggered=False,
            )

        # Escalated properly -> accepted
        escalated = CrossModelScores(
            gemini_score=55.0,
            claude_score=76.0,
            gemini_consensus=ConsensusStrength.CONTESTED,
            claude_consensus=ConsensusStrength.MODERATE,
            reconciliation_triggered=True,
            reconciliation_notes=_bilingual("Arbitrage effectué.", "Reconciliation completed."),
        )
        assert escalated.score_delta == 21.0

        # Mismatched explicit delta -> rejected
        with pytest.raises(ValidationError, match="score_delta"):
            CrossModelScores(
                gemini_score=70.0,
                claude_score=75.0,
                gemini_consensus=ConsensusStrength.HIGH,
                claude_consensus=ConsensusStrength.HIGH,
                score_delta=1.0,
            )

    def test_cross_model_scores_keep_null_pairs(self) -> None:
        # P1-6: a pair with a null score stays in the record (no numeric delta).
        both_null = CrossModelScores(
            gemini_score=None,
            claude_score=None,
            gemini_consensus=ConsensusStrength.INSUFFICIENT_DATA,
            claude_consensus=ConsensusStrength.INSUFFICIENT_DATA,
        )
        assert both_null.score_delta is None
        with pytest.raises(ValidationError, match="reconciliation_triggered"):
            CrossModelScores(
                gemini_score=None,
                claude_score=40.0,
                gemini_consensus=ConsensusStrength.INSUFFICIENT_DATA,
                claude_consensus=ConsensusStrength.MODERATE,
            )
        one_null = CrossModelScores(
            gemini_score=None,
            claude_score=40.0,
            gemini_consensus=ConsensusStrength.MODERATE,
            claude_consensus=ConsensusStrength.MODERATE,
            reconciliation_triggered=True,
        )
        assert one_null.score_delta is None
        with pytest.raises(ValidationError, match="score_delta must be None"):
            CrossModelScores(
                gemini_score=None,
                claude_score=40.0,
                gemini_consensus=ConsensusStrength.MODERATE,
                claude_consensus=ConsensusStrength.MODERATE,
                reconciliation_triggered=True,
                score_delta=40.0,
            )

    def test_citation_archive_fields(self) -> None:
        # P1-7 and P1-8: verbatim quote, archive hash and local copy path.
        base = {
            "id": "cit-x",
            "title": "Rapport",
            "venue_or_institution": "INSEE",
            "tier": EvidenceTier.TIER_2,
            "url": "https://www.insee.fr/fr/statistiques/1",
            "verified_at": datetime(2026, 12, 20, tzinfo=UTC),
        }
        ok = Citation(
            **base,
            archive_sha256="a" * 64,
            archive_local_path="data/archive/citations/aa.html.gz",
            verbatim_quote="Le taux est de 7,4 %.",
            published_on=date(2026, 3, 1),
        )
        assert ok.archive_sha256 == "a" * 64
        with pytest.raises(ValidationError, match="archive_sha256"):
            Citation(**base, archive_sha256="xyz")

    def test_normative_claim_forbids_evaluation(self) -> None:
        base_kwargs = {
            "id": "claim-norm-1",
            "blind_id": uuid4(),
            "candidate_id": "claire-dupont",
            "domain": PolicyDomain.EDUCATION,
            "source_type": ClaimSourceType.OFFICIAL_PROGRAM,
            "claim_type": ClaimType.NORMATIVE_VALUE,
            "verbatim_quote_fr": "L'école doit redevenir la priorité morale de la nation.",
            "verbatim_quote_en": "Schools must once again become the moral priority of the nation.",
            "source_url": "https://example.fr/programme-2027",
            "statement_date": date(2026, 11, 15),
            "neutral_proposition": _bilingual(
                "L'éducation devrait être la priorité nationale.",
                "Education should be the top national priority.",
            ),
        }
        claim_ok = Claim(**base_kwargs, evaluation=None)
        assert claim_ok.evaluation is None

        with pytest.raises(ValidationError, match="normative_value"):
            Claim(
                **base_kwargs,
                evaluation=_make_evaluation(),
                citations=[_make_citation()],
            )

    def test_evaluated_claim_evidence_tier_and_schools_integrity(self) -> None:
        cit1 = _make_citation(cit_id="cit-1", tier=EvidenceTier.TIER_1)
        cit2 = _make_citation(cit_id="cit-2", tier=EvidenceTier.TIER_2)
        cit4 = _make_citation(
            cit_id="cit-4",
            tier=EvidenceTier.TIER_4,
            orientation_disclosure=_bilingual("Note orientation.", "Orientation note."),
        )

        # High consensus with Tier 1/2 + YouTube clip + revision + override annotation
        claim = Claim(
            id="claim-emp-1",
            blind_id=uuid4(),
            candidate_id="claire-dupont",
            domain=PolicyDomain.BUDGET_DEBT,
            source_type=ClaimSourceType.PUBLIC_STATEMENT,
            claim_type=ClaimType.EMPIRICAL_FACT,
            verbatim_quote_fr="La dette publique dépasse 110 % du PIB.",
            verbatim_quote_en="Public debt exceeds 110% of GDP.",
            source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=125",
            youtube_video_id="dQw4w9WgXcQ",
            youtube_timestamp_seconds=125,
            statement_date=date(2026, 12, 1),
            neutral_proposition=_bilingual(
                "La dette publique française dépasse 110 % du PIB.",
                "French public debt exceeds 110% of GDP.",
            ),
            evaluation=_make_evaluation(
                score=92.0,
                consensus=ConsensusStrength.HIGH,
                cross_model=CrossModelScores(
                    gemini_score=90.0,
                    claude_score=94.0,
                    gemini_consensus=ConsensusStrength.HIGH,
                    claude_consensus=ConsensusStrength.HIGH,
                ),
            ),
            citations=[cit1],
            revisions=[
                ClaimRevision(
                    revision_id="rev-1",
                    revised_at=_now(),
                    reason=_bilingual("Mise à jour INSEE T3.", "INSEE Q3 update."),
                    previous_score=88.0,
                    new_score=92.0,
                )
            ],
            editorial_annotations=[
                EditorialAnnotation(
                    id="ann-1",
                    target_type="claim",
                    target_id="claim-emp-1",
                    annotation_type="clarification",
                    author="editor-1",
                    created_at=_now(),
                    rationale=_bilingual("Précision Maastricht.", "Maastricht scope note."),
                )
            ],
        )
        assert claim.evaluation is not None
        assert claim.evaluation.support_tier is SupportTier.SUPPORTED

        # High consensus with ONLY Tier 4 citation -> rejected
        with pytest.raises(ValidationError, match="Tier 1 or Tier 2"):
            Claim(
                id="claim-bad-tier",
                blind_id=uuid4(),
                candidate_id="claire-dupont",
                domain=PolicyDomain.ECONOMY_TAX,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.CAUSAL_POLICY,
                verbatim_quote_fr="Baisser l'IS crée 500 000 emplois.",
                verbatim_quote_en="Cutting corporate tax creates 500,000 jobs.",
                source_url="https://example.fr/prog",
                statement_date=date(2026, 12, 1),
                neutral_proposition=_bilingual(
                    "Effet emploi de l'IS.",
                    "Corporate tax job effect.",
                ),
                evaluation=_make_evaluation(score=75.0, consensus=ConsensusStrength.HIGH),
                citations=[cit4],
            )

        # Contested claim requires >= 2 schools referencing existing citations
        with pytest.raises(ValidationError, match="at least 2 distinct schools_of_thought"):
            _make_evaluation(score=50.0, consensus=ConsensusStrength.CONTESTED, schools=[])

        schools = [
            SchoolOfThought(
                label=_bilingual("Approche offre", "Supply-side"),
                core_assumptions=_bilingual("Élasticité forte", "High elasticity"),
                empirical_estimate_summary=_bilingual("+0,3 % PIB", "+0.3% GDP"),
                estimate_low=0.1,
                estimate_high=0.5,
                citation_ids=["cit-1"],
            ),
            SchoolOfThought(
                label=_bilingual("Approche demande", "Demand-side"),
                core_assumptions=_bilingual("Multiplicateur budgétaire", "Fiscal multiplier"),
                empirical_estimate_summary=_bilingual("0,0 % à +0,1 % PIB", "0.0% to +0.1% GDP"),
                estimate_low=0.0,
                estimate_high=0.1,
                citation_ids=["cit-2"],
            ),
        ]
        contested_claim = Claim(
            id="claim-contested",
            blind_id=uuid4(),
            candidate_id="claire-dupont",
            domain=PolicyDomain.ECONOMY_TAX,
            source_type=ClaimSourceType.OFFICIAL_PROGRAM,
            claim_type=ClaimType.CAUSAL_POLICY,
            verbatim_quote_fr="Une baisse d'impôts s'autofinance.",
            verbatim_quote_en="Tax cuts pay for themselves.",
            source_url="https://example.fr/prog",
            statement_date=date(2026, 12, 1),
            neutral_proposition=_bilingual("Autofinancement fiscal.", "Self-financing tax cut."),
            evaluation=_make_evaluation(
                score=45.0, consensus=ConsensusStrength.CONTESTED, schools=schools
            ),
            citations=[cit1, cit2],
        )
        assert contested_claim.evaluation is not None
        assert len(contested_claim.evaluation.schools_of_thought) == 2

        # Unknown citation_id in school -> rejected
        with pytest.raises(ValidationError, match="unknown citation_ids"):
            Claim(
                id="claim-bad-ref",
                blind_id=uuid4(),
                candidate_id="claire-dupont",
                domain=PolicyDomain.ECONOMY_TAX,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.CAUSAL_POLICY,
                verbatim_quote_fr="Citation.",
                verbatim_quote_en="Quote.",
                source_url="https://example.fr/prog",
                statement_date=date(2026, 12, 1),
                neutral_proposition=_bilingual(),
                evaluation=_make_evaluation(
                    score=45.0, consensus=ConsensusStrength.CONTESTED, schools=schools
                ),
                citations=[cit1],  # missing cit-2
            )

        # Insufficient data allows None score and empty citations
        insuff = Claim(
            id="claim-insuff",
            blind_id=uuid4(),
            candidate_id="claire-dupont",
            domain=PolicyDomain.ENERGY_CLIMATE,
            source_type=ClaimSourceType.PUBLIC_STATEMENT,
            claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
            verbatim_quote_fr="Un nouveau réacteur coûtera exactement 4 milliards.",
            verbatim_quote_en="A new reactor will cost exactly 4 billion.",
            source_url="https://example.fr/interview",
            statement_date=date(2026, 12, 1),
            neutral_proposition=_bilingual(),
            evaluation=_make_evaluation(
                score=None, consensus=ConsensusStrength.INSUFFICIENT_DATA
            ),
            citations=[],
        )
        assert insuff.evaluation is not None
        assert insuff.evaluation.empirical_support_score is None

        # YouTube timestamp without video ID -> rejected
        with pytest.raises(ValidationError, match="youtube_video_id"):
            Claim(
                id="claim-bad-yt",
                blind_id=uuid4(),
                candidate_id="claire-dupont",
                domain=PolicyDomain.HEALTH,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.NORMATIVE_VALUE,
                verbatim_quote_fr="Santé publique.",
                verbatim_quote_en="Public health.",
                source_url="https://example.fr/yt",
                youtube_timestamp_seconds=42,
                statement_date=date(2026, 12, 1),
                neutral_proposition=_bilingual(),
            )

    def test_editorial_override_requires_field_path_and_new_value(self) -> None:
        with pytest.raises(ValidationError, match="field_path"):
            EditorialAnnotation(
                id="ann-bad",
                target_type="claim",
                target_id="claim-1",
                annotation_type="override",
                author="alex",
                created_at=_now(),
                rationale=_bilingual(),
            )


# ---------------------------------------------------------------------------
# 6. TopicBrief, QuizItem, Blinding & AuditReport
# ---------------------------------------------------------------------------


class TestTopicQuizBlindingAudit:
    def test_topic_brief_numeric_and_ordinal(self) -> None:
        brief = TopicBrief(
            id="topic-pensions",
            slug="reforme-des-retraites",
            domain=PolicyDomain.BUDGET_DEBT,
            title=_bilingual("Système des retraites", "Pension System"),
            scientific_question=_bilingual(
                "Quel est le solde projeté du COR à 2035 ?",
                "What is the projected COR balance by 2035?",
            ),
            empirical_consensus_range=ConsensusRange(
                scale_type="numeric",
                unit=_bilingual("% du PIB", "% of GDP"),
                min_value=-2.0,
                max_value=1.0,
                consensus_low=-0.8,
                consensus_high=-0.3,
                literature_summary=_bilingual("Synthèse COR.", "COR synthesis."),
            ),
            linked_claim_ids=["claim-emp-1"],
            citations=[_make_citation()],
        )
        assert brief.empirical_consensus_range.consensus_low == -0.8

        with pytest.raises(ValidationError, match="consensus_low"):
            ConsensusRange(
                scale_type="numeric",
                consensus_low=2.0,
                consensus_high=1.0,
                literature_summary=_bilingual(),
            )
        with pytest.raises(ValidationError, match="ordinal_labels"):
            ConsensusRange(
                scale_type="ordinal",
                ordinal_labels=[_bilingual("Faible", "Low")],
                literature_summary=_bilingual(),
            )

    def test_quiz_item_axis_weights_and_candidate_stances(self) -> None:
        item = QuizItem(
            id="q-core-01",
            tier=QuizTier.CORE_15,
            domain=PolicyDomain.ECONOMY_TAX,
            statement=_bilingual(
                "L'État devrait rétablir un impôt sur la fortune élargi.",
                "The state should reinstate an expanded wealth tax.",
            ),
            axis_weights=AxisWeights(x=-1.0, y=0.0),
            polarity=-1,
            information_gain=0.82,
            candidate_positions=[
                CandidateStance(
                    candidate_id="claire-dupont",
                    stance=0.5,
                    source_urls=["https://example.fr/prog#tax"],
                ),
                CandidateStance(
                    candidate_id="jean-martin",
                    stance=None,  # genuinely unstated
                ),
            ],
            scientific_context=_bilingual("Littérature IPP.", "IPP literature."),
        )
        assert item.tier is QuizTier.CORE_15

        # Axis weights out of [-1, 1] or (0, 0) -> rejected
        with pytest.raises(ValidationError):
            AxisWeights(x=1.5, y=0.0)
        with pytest.raises(ValidationError):
            AxisWeights(x=0.0, y=-1.1)
        with pytest.raises(ValidationError, match="non-zero"):
            AxisWeights(x=0.0, y=0.0)

        # Off-grid stance or uncited non-null stance -> rejected
        with pytest.raises(ValidationError, match="Candidate stance"):
            CandidateStance(
                candidate_id="claire-dupont",
                stance=0.25,
                source_urls=["https://example.fr/prog"],
            )
        with pytest.raises(ValidationError, match="source_url or linked_claim_id"):
            CandidateStance(candidate_id="claire-dupont", stance=-1.0)

        # Duplicate candidate in quiz item -> rejected
        with pytest.raises(ValidationError, match="Duplicate candidate_id"):
            QuizItem(
                id="q-dup",
                tier=QuizTier.DEEPEN_POOL,
                domain=PolicyDomain.IMMIGRATION,
                statement=_bilingual(),
                axis_weights=AxisWeights(x=0.0, y=-1.0),
                polarity=1,
                candidate_positions=[
                    CandidateStance(candidate_id="cand-a", stance=None),
                    CandidateStance(candidate_id="cand-a", stance=None),
                ],
            )

    def test_blind_proposition_and_envelope_isolation(self) -> None:
        bid = uuid4()
        prop = BlindProposition(
            blind_id=bid,
            domain=PolicyDomain.ENERGY_CLIMATE,
            claim_type=ClaimType.CAUSAL_POLICY,
            neutral_proposition=_bilingual(
                "Le renouvellement du parc nucléaire réduit les émissions à 2050.",
                "Renewing the nuclear fleet lowers emissions by 2050.",
            ),
            grounded_citations=[_make_citation()],
            statement_year=2026,
        )
        envelope = BlindBatchEnvelope(
            batch_id="batch-2026-12-15-001",
            stage="blind_scoring",
            created_at=_now(),
            propositions=[prop],
            checksum_sha256="b" * 64,
        )
        assert BlindBatchEnvelope.model_validate_json(envelope.model_dump_json()) == envelope

        # Identity leakage structurally impossible via extra="forbid"
        with pytest.raises(ValidationError):
            BlindProposition(
                blind_id=uuid4(),
                domain=PolicyDomain.HEALTH,
                claim_type=ClaimType.EMPIRICAL_FACT,
                neutral_proposition=_bilingual(),
                candidate_id="leaked-candidate",  # type: ignore[call-arg]
            )

        # Normative value or unredacted metadata rejected
        with pytest.raises(ValidationError, match="normative_value"):
            BlindProposition(
                blind_id=uuid4(),
                domain=PolicyDomain.HEALTH,
                claim_type=ClaimType.NORMATIVE_VALUE,
                neutral_proposition=_bilingual(),
            )
        with pytest.raises(ValidationError, match="metadata_redacted"):
            BlindProposition(
                blind_id=uuid4(),
                domain=PolicyDomain.HEALTH,
                claim_type=ClaimType.EMPIRICAL_FACT,
                neutral_proposition=_bilingual(),
                metadata_redacted=False,
            )

        # Duplicate blind_id rejected in envelope
        with pytest.raises(ValidationError, match="Duplicate blind_id"):
            BlindBatchEnvelope(
                batch_id="batch-dup",
                stage="steelman",
                created_at=_now(),
                propositions=[prop, prop],
            )

    def test_audit_report_schema(self) -> None:
        report = AuditReport(
            report_id="audit-2026-12-15",
            generated_at=_now(),
            corpus_version="0.1.0",
            total_candidates=8,
            total_claims=64,
            total_citations=142,
            citation_gate_pass_rate=1.0,
            bilingual_parity_pass_rate=1.0,
            french_typography_issue_count=0,
            coverage_symmetry=CoverageSymmetryResult(
                candidate_domain_counts={
                    "claire-dupont": {domain: 1 for domain in PolicyDomain}
                },
                min_claims_per_candidate=8,
                max_claims_per_candidate=8,
                symmetry_index=1.0,
            ),
            calibration_benchmark=CalibrationBenchmarkResult(
                benchmark_size=28,
                mean_absolute_error=4.2,
                tier_accuracy=0.93,
                max_drift_points=9.5,
                passed=True,
            ),
            counterfactual_framing=CounterfactualFramingResult(
                sample_size=20,
                mean_framing_delta=2.8,
                max_framing_delta=7.0,
                passed=True,
            ),
            inter_rater_reliability=InterRaterReliabilityResult(
                paired_claim_count=64,
                krippendorff_alpha=0.84,
                mean_abs_delta=5.6,
                escalation_rate=0.06,
            ),
            overall_passed=True,
        )
        assert AuditReport.model_validate_json(report.model_dump_json()) == report

        with pytest.raises(ValidationError, match="min_claims_per_candidate"):
            CoverageSymmetryResult(
                candidate_domain_counts={},
                min_claims_per_candidate=10,
                max_claims_per_candidate=5,
                symmetry_index=0.5,
            )
