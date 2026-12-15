"""Comprehensive tests for open-data exports (JSON, CSV, Parquet, BibTeX, APA, Bundle)."""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID

import polars as pl
import pyarrow.parquet as pq
import pytest

from french_elections.config import PROJECT_NAME, PROJECT_SLUG, SCHEMA_VERSION
from french_elections.exports import (
    CANDIDATE_TABLE_SCHEMA,
    CLAIM_TABLE_SCHEMA,
    POLL_TABLE_SCHEMA,
    QUIZ_ITEM_TABLE_SCHEMA,
    TOPIC_BRIEF_TABLE_SCHEMA,
    ExportEnvelope,
    ExportManifest,
    build_claim_filter_metadata,
    build_export_envelope,
    candidates_to_dataframe,
    claims_to_dataframe,
    collect_citations,
    compute_sha256,
    deduplicate_citations,
    escape_bibtex,
    export_citations_apa,
    export_citations_bibtex,
    export_csv,
    export_json,
    export_open_data_bundle,
    export_parquet,
    filter_claims_for_export,
    format_citation_apa,
    format_citation_bibtex,
    make_bibtex_key,
    polls_to_dataframe,
    quiz_items_to_dataframe,
    to_dataframe,
    topic_briefs_to_dataframe,
    verify_bundle_manifest,
)
from french_elections.schemas import (
    AuditReport,
    AxisWeights,
    BilingualText,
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
    CoverageSymmetryResult,
    CrossModelScores,
    DomainCoordinate,
    EditorialAnnotation,
    EvidenceTier,
    PolicyDomain,
    Poll,
    PollResult,
    PollWaveEntry,
    QuizItem,
    QuizTier,
    SchoolOfThought,
    TopicBrief,
)
from french_elections.typography import NNBSP, check_french_typography

FIXED_TS = datetime(2026, 12, 15, 18, 30, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Deterministic fixture builders with authentic French UTF-8 typography
# ---------------------------------------------------------------------------


def _bt(fr: str, en: str) -> BilingualText:
    return BilingualText(fr=fr, en=en)


def _sample_citations() -> dict[str, Citation]:
    cit_t1 = Citation(
        id="cit-piketty-2025",
        title=(
            f"Inégalités fiscales en France{NNBSP}: «{NNBSP}l'œuvre du capital{NNBSP}» "
            f"& PIB (24,5{NNBSP}%)"
        ),
        authors=["Thomas Piketty", "Gabriel Zucman"],
        year=2025,
        venue_or_institution="Revue économique & OFCE",
        tier=EvidenceTier.TIER_1,
        doi="10.1257/aer.20250001",
        url="https://www.aeaweb.org/articles?id=10.1257/aer.20250001",
        archive_url="https://web.archive.org/web/20261201/https://www.aeaweb.org/articles",
        verified_at=FIXED_TS,
        verification_source="crossref",
        stance="supporting",
    )
    cit_t2 = Citation(
        id="cit-insee-2026",
        title=f"Comptes nationaux 2025{NNBSP}: dette publique à 112,3{NNBSP}% du PIB",
        authors=["INSEE"],
        year=2026,
        venue_or_institution="INSEE",
        tier=EvidenceTier.TIER_2,
        doi=None,
        url="https://www.insee.fr/fr/statistiques/8000001",
        verified_at=FIXED_TS,
        verification_source="insee",
        stance="supporting",
    )
    cit_t3 = Citation(
        id="cit-ofce-2026",
        title=f"Évaluation budgétaire{NNBSP}: quel multiplicateur en zone euro{NNBSP}?",
        authors=["Éric Heyer", "Xavier Timbeau"],
        year=2026,
        venue_or_institution="OFCE",
        tier=EvidenceTier.TIER_3,
        doi=None,
        url="https://www.ofce.sciences-po.fr/pdf/pbrief/2026/ofcepbrief140.pdf",
        verified_at=FIXED_TS,
        verification_source="hal",
        stance="contextual",
    )
    cit_t4 = Citation(
        id="cit-montaigne-2026",
        title=f"Réforme des retraites{NNBSP}: scénarios chiffrés à l'horizon 2035",
        authors=["Institut Montaigne"],
        year=2026,
        venue_or_institution="Institut Montaigne",
        tier=EvidenceTier.TIER_4,
        doi=None,
        url="https://www.institutmontaigne.org/publications/retraites-2035",
        verified_at=FIXED_TS,
        verification_source="direct_url",
        stance="contradicting",
        orientation_disclosure=_bt(
            f"Think tank libéral financé par des entreprises (transparence{NNBSP}: 100{NNBSP}%).",
            "Market-oriented think tank funded by corporate sponsors.",
        ),
    )
    return {
        "t1": cit_t1,
        "t2": cit_t2,
        "t3": cit_t3,
        "t4": cit_t4,
    }


def _sample_candidates() -> list[Candidate]:
    return [
        Candidate(
            id="claire-dupont",
            name="Claire Dupont",
            party="Rassemblement Civique Français",
            party_short="RCF",
            status=CandidateStatus.ACTIVE,
            portrait_asset="data/portraits/claire-dupont.webp",
            official_parrainages_qualified=True,
            polling=CandidatePolling(
                weighted_pct=21.4,
                as_of_date=date(2026, 12, 15),
                wave_count_90d=8,
                institute_count_90d=5,
                qualifying_waves_90d=8,
                qualifying_institutes_90d=5,
                alt_hypothesis_min_pct=19.5,
                alt_hypothesis_max_pct=23.0,
                scenario_notes=_bt(
                    f"Hypothèse centrale{NNBSP}: bloc uni à 21,4{NNBSP}%.",
                    "Baseline scenario: united bloc at 21.4%.",
                ),
                historical_waves=[
                    PollWaveEntry(
                        poll_id="ifop-2026-12-01-h1",
                        pollster="IFOP",
                        fieldwork_end=date(2026, 11, 30),
                        voting_intention_pct=21.5,
                    )
                ],
            ),
            coordinates=CandidateCoordinates(
                x=-0.35,
                y=0.55,
                domain_breakdowns={
                    PolicyDomain.ECONOMY_TAX: DomainCoordinate(x=-0.40, y=0.20, item_count=4)
                },
                ches_reference_x=-0.32,
                ches_reference_y=0.50,
                ches_delta=0.06,
            ),
            veracity_summary=CandidateVeracitySummary(
                weighted_score=76.5,
                scored_claim_count=10,
                insufficient_data_count=1,
                normative_claim_count=2,
                by_claim_type={ClaimType.EMPIRICAL_FACT: 82.0},
                by_consensus_strength={ConsensusStrength.HIGH: 7, ConsensusStrength.MODERATE: 3},
                by_domain={PolicyDomain.BUDGET_DEBT: 78.0},
            ),
            voting_record_summary=_bt(
                f"Alignement «{NNBSP}très élevé{NNBSP}» sur les votes budgétaires.",
                'Voting alignment "very high" on budget bills.',
            ),
            fiscal_summary=_bt(
                f"Plan chiffré à 18{NNBSP}Md€.",
                "Costed plan at €18B.",
            ),
            bio_short=_bt("Ancienne ministre de l'Économie.", "Former Economy Minister."),
            manifesto_url="https://example.fr/dupont-2027",
            updated_at=FIXED_TS,
        ),
        Candidate(
            id="antoine-morel",
            name="Antoine Morel",
            party="Alliance Libérale & Européenne",
            party_short="ALE",
            status=CandidateStatus.ACTIVE,
            portrait_asset="data/portraits/antoine-morel.webp",
            polling=CandidatePolling(
                weighted_pct=15.2,
                as_of_date=date(2026, 12, 15),
                wave_count_90d=6,
                institute_count_90d=4,
                qualifying_waves_90d=6,
                qualifying_institutes_90d=4,
            ),
            coordinates=CandidateCoordinates(x=0.62, y=0.28),
            veracity_summary=CandidateVeracitySummary(
                weighted_score=58.0,
                scored_claim_count=8,
                insufficient_data_count=0,
                normative_claim_count=1,
            ),
            updated_at=FIXED_TS,
        ),
    ]


def _sample_polls() -> list[Poll]:
    return [
        Poll(
            id="ipsos-2026-12-10-h1",
            pollster="Ipsos",
            commissioner="Le Monde / France Info",
            fieldwork_start=date(2026, 12, 7),
            fieldwork_end=date(2026, 12, 9),
            publication_date=date(2026, 12, 10),
            sample_size=1500,
            sampling_method=f"Méthode des quotas (marges{NNBSP}: ±2,5{NNBSP}%)",
            margin_of_error=2.5,
            hypothesis_label=f"Hypothèse A{NNBSP}: «{NNBSP}scénario central{NNBSP}»",
            is_primary_hypothesis=True,
            commission_des_sondages_certified=True,
            source_url="https://www.ipsos.com/fr-fr/presidentielle-2027-decembre-2026",
            results=[
                PollResult(
                    candidate_id="claire-dupont",
                    candidate_name="Claire Dupont",
                    voting_intention_pct=22.0,
                    margin_of_error_pct=2.1,
                ),
                PollResult(
                    candidate_id="antoine-morel",
                    candidate_name="Antoine Morel",
                    voting_intention_pct=15.5,
                    margin_of_error_pct=1.8,
                ),
            ],
        ),
        Poll(
            id="ifop-2026-12-01-h1",
            pollster="IFOP",
            commissioner="Le Figaro / LCI",
            fieldwork_start=date(2026, 11, 28),
            fieldwork_end=date(2026, 11, 30),
            publication_date=date(2026, 12, 1),
            sample_size=1200,
            sampling_method="Méthode des quotas",
            margin_of_error=2.8,
            hypothesis_label="Hypothèse A — Bloc central",
            is_primary_hypothesis=True,
            commission_des_sondages_certified=True,
            source_url="https://www.ifop.com/publication/presidentielle-2027-nov-2026/",
            archive_url="https://web.archive.org/web/20261202/https://www.ifop.com/",
            results=[
                PollResult(
                    candidate_id="claire-dupont",
                    candidate_name="Claire Dupont",
                    voting_intention_pct=21.5,
                ),
                PollResult(
                    candidate_id="antoine-morel",
                    candidate_name="Antoine Morel",
                    voting_intention_pct=14.8,
                ),
            ],
        ),
    ]


def _sample_claims() -> list[Claim]:
    cits = _sample_citations()
    claim_high_t1 = Claim(
        id="claim-001",
        blind_id=UUID("11111111-1111-4111-8111-111111111111"),
        candidate_id="claire-dupont",
        domain=PolicyDomain.BUDGET_DEBT,
        source_type=ClaimSourceType.PUBLIC_STATEMENT,
        claim_type=ClaimType.EMPIRICAL_FACT,
        verbatim_quote_fr=(
            f"«{NNBSP}La dette publique dépasse 112{NNBSP}% du PIB{NNBSP}!{NNBSP}»"
        ),
        verbatim_quote_en='"Public debt exceeds 112% of GDP!"',
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=95",
        archive_url="https://web.archive.org/web/20261202/https://youtube.com/watch?v=dQw4w9WgXcQ",
        youtube_video_id="dQw4w9WgXcQ",
        youtube_timestamp_seconds=95,
        statement_date=date(2026, 12, 1),
        neutral_proposition=_bt(
            f"La dette publique française excède 112{NNBSP}% du PIB en 2025.",
            "French public debt exceeded 112% of GDP in 2025.",
        ),
        evaluation=ClaimEvaluation(
            empirical_support_score=91.0,
            consensus_strength=ConsensusStrength.HIGH,
            synthesis=_bt(
                f"Confirmé par l'INSEE{NNBSP}: 112,3{NNBSP}% du PIB.",
                "Confirmed by INSEE: 112.3% of GDP.",
            ),
            steelman=_bt("Chiffre conforme aux comptes nationaux.", "Matches national accounts."),
            counter_evidence=_bt("La dette nette diffère de la dette brute.", "Net debt differs."),
            cross_model_scores=CrossModelScores(
                gemini_score=90.0,
                claude_score=92.0,
                gemini_consensus=ConsensusStrength.HIGH,
                claude_consensus=ConsensusStrength.HIGH,
            ),
            evaluated_at=FIXED_TS,
        ),
        citations=[cits["t1"], cits["t2"]],
        revisions=[
            ClaimRevision(
                revision_id="rev-1",
                revised_at=FIXED_TS,
                reason=_bt("Actualisation INSEE.", "INSEE refresh."),
                previous_score=89.0,
                new_score=91.0,
            )
        ],
        editorial_annotations=[
            EditorialAnnotation(
                id="ann-1",
                target_type="claim",
                target_id="claim-001",
                annotation_type="context_note",
                author="editorial-board",
                created_at=FIXED_TS,
                rationale=_bt("Définition Maastricht.", "Maastricht definition."),
            )
        ],
    )

    claim_contested_t3_t4 = Claim(
        id="claim-002",
        blind_id=UUID("22222222-2222-4222-8222-222222222222"),
        candidate_id="antoine-morel",
        domain=PolicyDomain.ECONOMY_TAX,
        source_type=ClaimSourceType.OFFICIAL_PROGRAM,
        claim_type=ClaimType.CAUSAL_POLICY,
        verbatim_quote_fr=(
            f"Baisser les impôts de production crée 300{NNBSP}000 emplois en trois ans."
        ),
        verbatim_quote_en="Cutting production taxes creates 300,000 jobs in three years.",
        source_url="https://example.fr/morel-programme-2027",
        statement_date=date(2026, 12, 5),
        neutral_proposition=_bt(
            f"Une baisse des impôts de production génère 300{NNBSP}000 emplois à trois ans.",
            "Cutting production taxes generates 300,000 jobs within three years.",
        ),
        evaluation=ClaimEvaluation(
            empirical_support_score=48.0,
            consensus_strength=ConsensusStrength.CONTESTED,
            synthesis=_bt("Littérature divisée sur l'élasticité emploi.", "Split literature."),
            steelman=_bt("Effet compétitivité significatif.", "Competitiveness channel."),
            counter_evidence=_bt("Effet d'aubaine élevé selon l'OFCE.", "Deadweight loss."),
            schools_of_thought=[
                SchoolOfThought(
                    label=_bt("École offre", "Supply-side"),
                    core_assumptions=_bt("Forte élasticité investissement.", "High elasticity."),
                    empirical_estimate_summary=_bt(
                        f"+150{NNBSP}000 à +250{NNBSP}000 emplois", "+150k to +250k jobs"
                    ),
                    estimate_low=150000.0,
                    estimate_high=250000.0,
                    citation_ids=["cit-montaigne-2026"],
                ),
                SchoolOfThought(
                    label=_bt("École demande / multiplicateur", "Demand-side"),
                    core_assumptions=_bt("Contrainte budgétaire.", "Fiscal constraint."),
                    empirical_estimate_summary=_bt(
                        f"+40{NNBSP}000 à +110{NNBSP}000 emplois", "+40k to +110k jobs"
                    ),
                    estimate_low=40000.0,
                    estimate_high=110000.0,
                    citation_ids=["cit-ofce-2026"],
                ),
            ],
            evaluated_at=FIXED_TS,
        ),
        citations=[cits["t3"], cits["t4"]],
    )

    claim_insuff_uncited = Claim(
        id="claim-003",
        blind_id=UUID("33333333-3333-4333-8333-333333333333"),
        candidate_id="antoine-morel",
        domain=PolicyDomain.ENERGY_CLIMATE,
        source_type=ClaimSourceType.PARTY_PLATFORM,
        claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
        verbatim_quote_fr=f"L'hydrogène blanc financera 100{NNBSP}% de la transition.",
        verbatim_quote_en="Natural white hydrogen will fund 100% of the transition.",
        source_url="https://example.fr/morel-energie",
        statement_date=date(2026, 12, 8),
        neutral_proposition=_bt(
            "Les réserves exploitables d'hydrogène naturel couvrent le coût de la transition.",
            "Recoverable natural hydrogen reserves cover the cost of the transition.",
        ),
        evaluation=ClaimEvaluation(
            empirical_support_score=None,
            consensus_strength=ConsensusStrength.INSUFFICIENT_DATA,
            synthesis=_bt("Données géologiques insuffisantes.", "Insufficient geological data."),
            steelman=_bt("Potentiel exploratoire en Lorraine.", "Exploratory potential."),
            counter_evidence=_bt("Aucune extraction commerciale prouvée.", "No commercial proof."),
            evaluated_at=FIXED_TS,
        ),
        citations=[],
    )

    claim_normative = Claim(
        id="claim-004",
        blind_id=UUID("44444444-4444-4444-8444-444444444444"),
        candidate_id="claire-dupont",
        domain=PolicyDomain.EDUCATION,
        source_type=ClaimSourceType.OFFICIAL_PROGRAM,
        claim_type=ClaimType.NORMATIVE_VALUE,
        verbatim_quote_fr=f"L'école publique est le cœur moral de la République{NNBSP}!",
        verbatim_quote_en="Public schools are the moral heart of the Republic!",
        source_url="https://example.fr/dupont-education",
        statement_date=date(2026, 12, 10),
        neutral_proposition=_bt(
            "L'éducation publique devrait constituer la priorité morale de l'État.",
            "Public education should be the primary moral priority of the state.",
        ),
        evaluation=None,
        citations=[],
    )

    return [claim_high_t1, claim_contested_t3_t4, claim_insuff_uncited, claim_normative]


def _sample_topic_briefs() -> list[TopicBrief]:
    cits = _sample_citations()
    return [
        TopicBrief(
            id="brief-dette-2027",
            slug="dette-publique-soutenable",
            domain=PolicyDomain.BUDGET_DEBT,
            title=_bt(
                f"Soutien budgétaire & dette publique{NNBSP}: quel seuil critique{NNBSP}?",
                "Fiscal support & public debt: what critical threshold?",
            ),
            scientific_question=_bt(
                "Existe-t-il un seuil universel de dette publique freinant la croissance ?",
                "Is there a universal public debt threshold that slows growth?",
            ),
            empirical_consensus_range=ConsensusRange(
                scale_type="numeric",
                unit=_bt("% du PIB (ratio dette/PIB)", "% of GDP (debt-to-GDP ratio)"),
                min_value=60.0,
                max_value=140.0,
                consensus_low=90.0,
                consensus_high=115.0,
                literature_summary=_bt(
                    f"La littérature récente (INSEE, OFCE) écarte un seuil mécanique à 90{NNBSP}%.",
                    "Recent literature rejects a mechanical 90% threshold.",
                ),
            ),
            linked_claim_ids=["claim-001"],
            citations=[cits["t1"], cits["t2"]],
            updated_at=FIXED_TS,
        ),
        TopicBrief(
            id="brief-retraites-2027",
            slug="equilibre-retraites",
            domain=PolicyDomain.ECONOMY_TAX,
            title=_bt("Équilibre financier des retraites", "Pension system solvency"),
            scientific_question=_bt(
                "Quels leviers assurent l'équilibre à 2035 ?",
                "Which levers balance pensions by 2035?",
            ),
            empirical_consensus_range=ConsensusRange(
                scale_type="ordinal",
                ordinal_labels=[
                    _bt("Déficit structurel fort", "Severe structural deficit"),
                    _bt("Déficit modéré maîtrisable", "Moderate manageable deficit"),
                    _bt("Équilibre spontané", "Self-balancing"),
                ],
                literature_summary=_bt(
                    "Le COR projette un déficit modéré dépendant de la productivité.",
                    "COR projects a moderate deficit contingent on productivity.",
                ),
            ),
            linked_claim_ids=["claim-002"],
            citations=[cits["t3"], cits["t4"]],
            updated_at=FIXED_TS,
        ),
    ]


def _sample_quiz_items() -> list[QuizItem]:
    return [
        QuizItem(
            id="quiz-core-01",
            tier=QuizTier.CORE_15,
            domain=PolicyDomain.ECONOMY_TAX,
            statement=_bt(
                f"Il faut rétablir un impôt progressif sur la fortune financière{NNBSP}?",
                "Should France reinstate a progressive financial wealth tax?",
            ),
            axis_weights=AxisWeights(x=-1.0, y=0.0),
            polarity=-1,
            information_gain=0.84,
            candidate_positions=[
                CandidateStance(
                    candidate_id="claire-dupont",
                    stance=1.0,
                    rationale=_bt("Propose un ISF climatique.", "Proposes a climate wealth tax."),
                    source_urls=["https://example.fr/dupont-2027"],
                    linked_claim_ids=["claim-001"],
                ),
                CandidateStance(
                    candidate_id="antoine-morel",
                    stance=-1.0,
                    rationale=_bt("Opposé à toute hausse fiscale.", "Opposes wealth taxation."),
                    source_urls=["https://example.fr/morel-programme-2027"],
                ),
            ],
            scientific_context=_bt(
                f"Les études empiriques estiment une élasticité entre 0,1 et 0,5{NNBSP}%.",
                "Empirical studies estimate elasticities between 0.1% and 0.5%.",
            ),
            linked_topic_brief_ids=["brief-dette-2027"],
            linked_claim_ids=["claim-001"],
        ),
        QuizItem(
            id="quiz-deep-01",
            tier=QuizTier.DEEPEN_POOL,
            domain=PolicyDomain.ENERGY_CLIMATE,
            statement=_bt(
                "La France doit prolonger la durée de vie des réacteurs nucléaires "
                "au-delà de 60 ans.",
                "France should extend nuclear reactor lifespans beyond 60 years.",
            ),
            axis_weights=AxisWeights(x=0.5, y=-0.5),
            polarity=1,
            information_gain=0.61,
            candidate_positions=[
                CandidateStance(candidate_id="claire-dupont", stance=None),
                CandidateStance(
                    candidate_id="antoine-morel",
                    stance=1.0,
                    source_urls=["https://example.fr/morel-energie"],
                ),
            ],
        ),
    ]


def _sample_audit_report() -> AuditReport:
    return AuditReport(
        report_id="audit-2026-12-15",
        generated_at=FIXED_TS,
        corpus_version=SCHEMA_VERSION,
        total_candidates=2,
        total_claims=4,
        total_citations=4,
        citation_gate_pass_rate=1.0,
        bilingual_parity_pass_rate=1.0,
        french_typography_issue_count=0,
        coverage_symmetry=CoverageSymmetryResult(
            candidate_domain_counts={
                "claire-dupont": {PolicyDomain.BUDGET_DEBT: 1, PolicyDomain.EDUCATION: 1},
                "antoine-morel": {PolicyDomain.ECONOMY_TAX: 1, PolicyDomain.ENERGY_CLIMATE: 1},
            },
            min_claims_per_candidate=2,
            max_claims_per_candidate=2,
            symmetry_index=1.0,
            gaps=[],
        ),
        overall_passed=True,
        notes=_bt(
            f"Audit complet validé à 100{NNBSP}%.",
            "Full audit passed at 100%.",
        ),
    )


# ---------------------------------------------------------------------------
# 1. Versioned JSON Envelope & Determinism Tests
# ---------------------------------------------------------------------------


class TestJsonExports:
    def test_export_json_envelope_and_utf8_roundtrip(self, tmp_path: Path) -> None:
        claims = _sample_claims()
        out = tmp_path / "nested" / "claims.json"
        filters = build_claim_filter_metadata(
            domains=[PolicyDomain.BUDGET_DEBT, PolicyDomain.ECONOMY_TAX],
            min_evidence_tier=EvidenceTier.TIER_2,
        )

        written = export_json(
            list(reversed(claims)),
            out,
            filters_applied=filters,
            exported_at=FIXED_TS,
        )
        assert written == out
        raw_text = out.read_text(encoding="utf-8")
        # Native UTF-8 French characters & NNBSP preserved unescaped on disk
        assert NNBSP in raw_text
        assert "«" in raw_text
        assert "»" in raw_text
        assert "cœur" in raw_text

        envelope = ExportEnvelope.model_validate_json(raw_text)
        assert envelope.schema_version == SCHEMA_VERSION
        assert envelope.exported_at == FIXED_TS
        assert envelope.record_count == len(claims)
        assert envelope.filters_applied == {
            "domains": ["budget_debt", "economy_tax"],
            "min_evidence_tier": 2,
        }
        # Deterministic sort order by (statement_date, candidate_id, id)
        assert [r["id"] for r in envelope.records] == [
            "claim-001",
            "claim-002",
            "claim-003",
            "claim-004",
        ]
        # Full Pydantic model round-trip from exported JSON records
        reloaded = [Claim.model_validate(rec) for rec in envelope.records]
        assert reloaded == sorted(claims, key=lambda c: (c.statement_date, c.candidate_id, c.id))
        assert reloaded[0].verbatim_quote_fr == claims[0].verbatim_quote_fr

    def test_export_json_byte_deterministic_under_shuffling(self, tmp_path: Path) -> None:
        candidates = _sample_candidates()
        path_a = export_json(candidates, tmp_path / "a.json", exported_at=FIXED_TS)
        path_b = export_json(list(reversed(candidates)), tmp_path / "b.json", exported_at=FIXED_TS)
        assert path_a.read_bytes() == path_b.read_bytes()

    def test_build_export_envelope_rejects_invalid_record_type(self) -> None:
        with pytest.raises(TypeError, match="Expected BaseModel or Mapping"):
            build_export_envelope([42])  # type: ignore[list-item]


# ---------------------------------------------------------------------------
# 2. Tabular Projections, CSV & Snappy Parquet Round-Trip Tests
# ---------------------------------------------------------------------------


class TestTabularCsvAndParquetExports:
    def test_claims_csv_and_parquet_roundtrip_with_french_utf8(self, tmp_path: Path) -> None:
        claims = _sample_claims()
        csv_path = export_csv(list(reversed(claims)), tmp_path / "claims.csv")
        pq_path = export_parquet(list(reversed(claims)), tmp_path / "claims.parquet")

        # Verify Parquet Snappy compression & Arrow metadata via PyArrow
        pf = pq.ParquetFile(pq_path)
        assert pf.metadata.num_rows == 4
        assert pf.metadata.row_group(0).column(0).compression == "SNAPPY"
        schema_meta = pf.schema_arrow.metadata or {}
        assert schema_meta[b"french_elections.project_slug"] == PROJECT_SLUG.encode("utf-8")
        assert schema_meta[b"french_elections.schema_version"] == SCHEMA_VERSION.encode("utf-8")

        # Read back via Polars and compare exact values & French UTF-8 characters
        df_expected = claims_to_dataframe(claims)
        df_pq = pl.read_parquet(pq_path)
        df_csv = pl.read_csv(csv_path, try_parse_dates=True)

        assert df_pq.schema == CLAIM_TABLE_SCHEMA
        assert df_pq.equals(df_expected, null_equal=True)
        assert df_csv.height == 4
        assert df_csv["id"].to_list() == ["claim-001", "claim-002", "claim-003", "claim-004"]

        # Verify exact \u202F and « » preservation across both CSV and Parquet
        expected_quote = f"«{NNBSP}La dette publique dépasse 112{NNBSP}% du PIB{NNBSP}!{NNBSP}»"
        assert df_pq["verbatim_quote_fr"][0] == expected_quote
        assert df_csv["verbatim_quote_fr"][0] == expected_quote
        assert df_pq["verbatim_quote_fr"][3] == (
            f"L'école publique est le cœur moral de la République{NNBSP}!"
        )
        assert df_csv["verbatim_quote_fr"][3] == df_pq["verbatim_quote_fr"][3]

        # Check null handling for normative & insufficient_data claims
        assert df_pq["empirical_support_score"].to_list() == [91.0, 48.0, None, None]
        assert df_pq["consensus_weight"].to_list() == [1.0, 0.25, 0.0, None]
        assert df_pq["best_evidence_tier"].to_list() == [1, 3, None, None]
        assert df_pq["schools_of_thought_count"].to_list() == [0, 2, 0, 0]
        assert df_pq["citation_ids"][0] == "cit-insee-2026|cit-piketty-2025"

    def test_candidates_polls_briefs_and_quiz_tabular_roundtrips(self, tmp_path: Path) -> None:
        candidates = _sample_candidates()
        polls = _sample_polls()
        briefs = _sample_topic_briefs()
        quiz_items = _sample_quiz_items()

        # Candidates
        cand_csv = export_csv(candidates, tmp_path / "candidates.csv")
        cand_pq = export_parquet(candidates, tmp_path / "candidates.parquet")
        df_cand = pl.read_parquet(cand_pq)
        assert df_cand.schema == CANDIDATE_TABLE_SCHEMA
        assert df_cand["id"].to_list() == ["antoine-morel", "claire-dupont"]
        assert df_cand["voting_record_summary_fr"][1] == (
            f"Alignement «{NNBSP}très élevé{NNBSP}» sur les votes budgétaires."
        )
        assert pl.read_csv(cand_csv)["voting_record_summary_fr"][1] == (
            df_cand["voting_record_summary_fr"][1]
        )

        # Polls (tidy long format: 2 polls x 2 candidates = 4 rows, ordered by fieldwork_end)
        poll_csv = export_csv(polls, tmp_path / "polls.csv")
        poll_pq = export_parquet(polls, tmp_path / "polls.parquet")
        df_poll = pl.read_parquet(poll_pq)
        assert df_poll.schema == POLL_TABLE_SCHEMA
        assert df_poll.height == 4
        assert df_poll["poll_id"].to_list() == [
            "ifop-2026-12-01-h1",
            "ifop-2026-12-01-h1",
            "ipsos-2026-12-10-h1",
            "ipsos-2026-12-10-h1",
        ]
        assert df_poll["candidate_id"].to_list() == [
            "antoine-morel",
            "claire-dupont",
            "antoine-morel",
            "claire-dupont",
        ]
        assert pl.read_csv(poll_csv)["hypothesis_label"][2] == (
            f"Hypothèse A{NNBSP}: «{NNBSP}scénario central{NNBSP}»"
        )

        # TopicBriefs
        brief_csv = export_csv(briefs, tmp_path / "briefs.csv")
        brief_pq = export_parquet(briefs, tmp_path / "briefs.parquet")
        df_brief = pl.read_parquet(brief_pq)
        assert df_brief.schema == TOPIC_BRIEF_TABLE_SCHEMA
        assert df_brief.equals(topic_briefs_to_dataframe(briefs), null_equal=True)
        assert pl.read_csv(brief_csv)["title_fr"][0] == (
            f"Soutien budgétaire & dette publique{NNBSP}: quel seuil critique{NNBSP}?"
        )

        # QuizItems
        quiz_csv = export_csv(quiz_items, tmp_path / "quiz.csv")
        quiz_pq = export_parquet(quiz_items, tmp_path / "quiz.parquet")
        df_quiz = pl.read_parquet(quiz_pq)
        assert df_quiz.schema == QUIZ_ITEM_TABLE_SCHEMA
        assert df_quiz.equals(quiz_items_to_dataframe(quiz_items), null_equal=True)
        assert df_quiz["tier"].to_list() == ["core_15", "deepen_pool"]
        assert df_quiz["coded_candidate_count"].to_list() == [2, 1]
        assert json.loads(df_quiz["candidate_stances_json"][0]) == {
            "antoine-morel": -1.0,
            "claire-dupont": 1.0,
        }
        assert pl.read_csv(quiz_csv)["statement_fr"][0] == df_quiz["statement_fr"][0]

    def test_empty_tabular_exports_and_type_validation(self, tmp_path: Path) -> None:
        empty_pq = export_parquet([], tmp_path / "empty_claims.parquet", entity_type="claim")
        empty_csv = export_csv([], tmp_path / "empty_polls.csv", entity_type="poll")

        df_empty_claims = pl.read_parquet(empty_pq)
        assert df_empty_claims.height == 0
        assert df_empty_claims.schema == CLAIM_TABLE_SCHEMA

        df_empty_polls = pl.read_csv(empty_csv)
        assert df_empty_polls.height == 0
        assert list(df_empty_polls.columns) == list(POLL_TABLE_SCHEMA.keys())

        with pytest.raises(ValueError, match="entity_type must be specified"):
            to_dataframe([])

        with pytest.raises(TypeError, match="Mixed record types"):
            to_dataframe([_sample_candidates()[0], _sample_claims()[0]])

        with pytest.raises(TypeError, match="does not match record type"):
            to_dataframe(_sample_candidates(), entity_type="claim")

        # Sanity-check direct helpers on empty sequences
        assert candidates_to_dataframe([]).schema == CANDIDATE_TABLE_SCHEMA
        assert polls_to_dataframe([]).schema == POLL_TABLE_SCHEMA
        assert topic_briefs_to_dataframe([]).schema == TOPIC_BRIEF_TABLE_SCHEMA
        assert quiz_items_to_dataframe([]).schema == QUIZ_ITEM_TABLE_SCHEMA


# ---------------------------------------------------------------------------
# 3. Filtered Claim Exporter Tests (D18, D25)
# ---------------------------------------------------------------------------


class TestFilterClaimsForExport:
    def test_filter_each_dimension_and_combinations(self) -> None:
        claims = _sample_claims()

        # Unfiltered returns all 4 in deterministic order
        assert [c.id for c in filter_claims_for_export(claims)] == [
            "claim-001",
            "claim-002",
            "claim-003",
            "claim-004",
        ]

        # By candidate_ids
        dupont = filter_claims_for_export(claims, candidate_ids=["claire-dupont"])
        assert [c.id for c in dupont] == ["claim-001", "claim-004"]

        # By domains (both string and enum accepted)
        econ_budget = filter_claims_for_export(
            claims, domains=[PolicyDomain.BUDGET_DEBT, "economy_tax"]
        )
        assert [c.id for c in econ_budget] == ["claim-001", "claim-002"]

        # By source_types
        programs = filter_claims_for_export(claims, source_types=[ClaimSourceType.OFFICIAL_PROGRAM])
        assert [c.id for c in programs] == ["claim-002", "claim-004"]

        # By claim_types
        normative = filter_claims_for_export(claims, claim_types=["normative_value"])
        assert [c.id for c in normative] == ["claim-004"]

        # By min_evidence_tier (1 = highest quality, 4 = lowest)
        t1_only = filter_claims_for_export(claims, min_evidence_tier=EvidenceTier.TIER_1)
        assert [c.id for c in t1_only] == ["claim-001"]

        t2_or_better = filter_claims_for_export(claims, min_evidence_tier=2)
        assert [c.id for c in t2_or_better] == ["claim-001"]

        t3_or_better = filter_claims_for_export(claims, min_evidence_tier=EvidenceTier.TIER_3)
        assert [c.id for c in t3_or_better] == ["claim-001", "claim-002"]

        any_cited = filter_claims_for_export(claims, min_evidence_tier=EvidenceTier.TIER_4)
        assert [c.id for c in any_cited] == ["claim-001", "claim-002"]

        # By consensus_strengths (excludes normative claims with evaluation=None)
        high_or_contested = filter_claims_for_export(
            claims,
            consensus_strengths=[ConsensusStrength.HIGH, "contested"],
        )
        assert [c.id for c in high_or_contested] == ["claim-001", "claim-002"]

        insuff = filter_claims_for_export(
            claims, consensus_strengths=[ConsensusStrength.INSUFFICIENT_DATA]
        )
        assert [c.id for c in insuff] == ["claim-003"]

        # Combined intersection
        combined = filter_claims_for_export(
            claims,
            candidate_ids=["antoine-morel"],
            source_types=["official_program"],
            min_evidence_tier=EvidenceTier.TIER_3,
            consensus_strengths=[ConsensusStrength.CONTESTED],
        )
        assert [c.id for c in combined] == ["claim-002"]

    def test_filter_rejects_invalid_enum_or_tier(self) -> None:
        claims = _sample_claims()
        with pytest.raises(ValueError):
            filter_claims_for_export(claims, domains=["nonexistent_domain"])
        with pytest.raises(ValueError):
            filter_claims_for_export(claims, min_evidence_tier=5)


# ---------------------------------------------------------------------------
# 4. BibTeX & APA 7th Citation Exporter Tests
# ---------------------------------------------------------------------------


class TestBibtexAndApaExporters:
    def test_bibtex_escaping_keys_tier4_disclosure_and_ascii_safety(self, tmp_path: Path) -> None:
        cits = _sample_citations()
        bib_path = tmp_path / "citations.bib"
        bib = export_citations_bibtex(list(cits.values()), output_path=bib_path)

        assert bib == bib_path.read_text(encoding="utf-8")
        # Pure ASCII BibTeX output (all accents/special chars properly brace-escaped)
        assert bib.isascii()

        # Verify entry types
        assert "@article{piketty2025inegalites," in bib
        assert "@techreport{insee2026comptes," in bib
        assert "@techreport{heyer2026evaluation," in bib
        assert "@misc{institutmontaigne2026reforme," in bib

        # Verify French accents, ligatures, guillemets, NNBSP, and LaTeX specials escaping
        assert r"In{\'e}galit{\'e}s fiscales en France\,:" in bib
        assert r"{\guillemotleft}\,l'{\oe}uvre du capital\,{\guillemotright}" in bib
        assert r"\& {PIB} (24,5\,\%)" in bib
        assert r"{\'E}ric Heyer and Xavier Timbeau" in bib
        assert r"author = {{INSEE}}," in bib
        assert r"author = {{Institut Montaigne}}," in bib

        # Verify raw DOI and URL are NOT mangled with LaTeX backslash escapes
        assert "doi = {10.1257/aer.20250001}," in bib
        assert "url = {https://www.aeaweb.org/articles?id=10.1257/aer.20250001}," in bib

        # Verify Tier 4 orientation disclosure is explicitly embedded in note (FR + EN)
        assert "Evidence Tier 4 (Think tank / expert commentary)." in bib
        assert r"Orientation disclosure (FR): Think tank lib{\'e}ral financ{\'e}" in bib
        assert "Market-oriented think tank funded by corporate sponsors." in bib

        # Verify special-char escaping edge cases directly
        escaped = escape_bibtex(r"100% & $5 #1 _a {b} \ ~ ^ œ Œ ç À é è ê")
        assert escaped.isascii()
        assert r"\%" in escaped
        assert r"\&" in escaped
        assert r"\$" in escaped
        assert r"\#" in escaped
        assert r"\_" in escaped
        assert r"\{" in escaped and r"\}" in escaped
        assert r"{\textbackslash}" in escaped
        assert r"{\textasciitilde}" in escaped
        assert r"{\textasciicircum}" in escaped
        assert r"{\oe}" in escaped and r"{\OE}" in escaped
        assert r"{\c{c}}" in escaped
        assert r"{\`A}" in escaped and r"{\'e}" in escaped and r"{\`e}" in escaped

    def test_bibtex_key_sanitization_and_collision_handling(self) -> None:
        c1 = Citation(
            id="cit-a",
            title="L'État & la réforme fiscale",
            authors=["Jean-François Côté"],
            year=2026,
            venue_or_institution="Revue Française",
            tier=EvidenceTier.TIER_2,
            url="https://example.fr/cote-1",
            verified_at=FIXED_TS,
        )
        c2 = Citation(
            id="cit-b",
            title="État de la réforme : bilan",
            authors=["Côté, Jean-François"],
            year=2026,
            venue_or_institution="Revue Française",
            tier=EvidenceTier.TIER_2,
            url="https://example.fr/cote-2",
            verified_at=FIXED_TS,
        )
        c_no_year = Citation(
            id="cit-c",
            title="2027 Perspectives",
            authors=[],
            year=None,
            venue_or_institution="Cour des comptes",
            tier=EvidenceTier.TIER_2,
            url="https://example.fr/cdc",
            verified_at=FIXED_TS,
        )
        used: set[str] = set()
        k1 = make_bibtex_key(c1, used_keys=used)
        k2 = make_bibtex_key(c2, used_keys=used)
        k3 = make_bibtex_key(c_no_year, used_keys=used)

        for key in (k1, k2, k3):
            assert re.fullmatch(r"[a-z][a-z0-9]*", key), f"Invalid BibTeX key: {key!r}"
        assert k1 == "cote2026etat"
        assert k2 == "cote2026etat2"
        assert k3 == "courdescomptesnd2027"

    def test_citation_deduplication_by_doi_and_url_order_independent(self) -> None:
        cits = _sample_citations()
        base_doi = cits["t1"]
        # Duplicate by case-differing DOI with different URL
        dup_doi_case = Citation(
            id="cit-piketty-dup-case",
            title="Inégalités fiscales (miroir)",
            authors=["Thomas Piketty"],
            year=2025,
            venue_or_institution="Mirror",
            tier=EvidenceTier.TIER_2,
            doi="10.1257/AER.20250001",
            url="https://mirror.example.org/paper",
            verified_at=FIXED_TS,
        )
        # Duplicate via doi.org URL without explicit doi field
        dup_doi_url = Citation(
            id="cit-piketty-doi-url",
            title="Inégalités fiscales (lien DOI)",
            authors=["Thomas Piketty"],
            year=2025,
            venue_or_institution="DOI Resolver",
            tier=EvidenceTier.TIER_2,
            doi=None,
            url="https://doi.org/10.1257/aer.20250001",
            verified_at=FIXED_TS,
        )
        # Duplicate of INSEE citation by URL (uppercase host + trailing slash + fragment)
        dup_insee_url = Citation(
            id="cit-insee-dup",
            title="Comptes nationaux 2025 (doublon)",
            authors=[],
            year=2026,
            venue_or_institution="INSEE",
            tier=EvidenceTier.TIER_2,
            doi=None,
            url="https://WWW.INSEE.FR:443/fr/statistiques/8000001/#table1",
            verified_at=FIXED_TS,
        )

        forward = deduplicate_citations(
            [base_doi, dup_doi_case, dup_doi_url, cits["t2"], dup_insee_url]
        )
        reverse = deduplicate_citations(
            list(reversed([base_doi, dup_doi_case, dup_doi_url, cits["t2"], dup_insee_url]))
        )

        assert len(forward) == 2
        assert [c.id for c in forward] == [c.id for c in reverse]
        # Kept richest records (Tier 1 with DOI & 2 authors; INSEE with author list)
        assert {c.id for c in forward} == {"cit-piketty-2025", "cit-insee-2026"}

        # BibTeX export deduplicates automatically
        bib = export_citations_bibtex([base_doi, dup_doi_case, dup_doi_url])
        assert bib.count("@article{") + bib.count("@techreport{") == 1
        assert "Entries: 1" in bib

    def test_apa_formatting_rules_locales_and_21_plus_authors(self, tmp_path: Path) -> None:
        cits = _sample_citations()
        apa_path = tmp_path / "citations_apa.txt"
        apa_en = export_citations_apa(list(cits.values()), output_path=apa_path, locale="en")
        assert apa_en == apa_path.read_text(encoding="utf-8")

        # 2 personal authors with initials and DOI link
        assert "Piketty, T., & Zucman, G. (2025)." in apa_en
        assert "https://doi.org/10.1257/aer.20250001" in apa_en
        # Preserves native French UTF-8 typography
        assert f"«{NNBSP}l'œuvre du capital{NNBSP}»" in apa_en

        # Group author identical to institution -> period & no duplication (APA 7th §9.7/§9.29)
        insee_line = format_citation_apa(cits["t2"], locale="en")
        assert insee_line.startswith("INSEE. (2026).")
        assert insee_line.count("INSEE") == 1

        # Title ending in '?' does not get double '?.' punctuation
        ofce_line = format_citation_apa(cits["t3"], locale="en")
        assert f"zone euro{NNBSP}? OFCE." in ofce_line
        assert "?." not in ofce_line

        # Tier 4 orientation disclosure in EN and FR (with NNBSP before colon in FR!)
        t4_en = format_citation_apa(cits["t4"], locale="en")
        assert "Evidence Tier 4 (Think tank / expert commentary)" in t4_en
        assert (
            "Orientation disclosure: Market-oriented think tank funded by corporate sponsors"
            in t4_en
        )

        t4_fr = format_citation_apa(cits["t4"], locale="fr")
        assert "Niveau de preuve 4" in t4_fr
        assert f"Note d'orientation{NNBSP}: Think tank libéral financé par des entreprises" in t4_fr

        # Hyphenated first name, particle surname, and 21+ author APA 7th ellipsis rule
        many_authors = [
            "Jean-Luc Mélenchon",
            "Charles de Gaulle",
            *[f"Prénom{i} Auteur{i}" for i in range(3, 23)],
        ]
        cit_many = Citation(
            id="cit-many",
            title="Large consortium study",
            authors=many_authors,
            year=None,
            venue_or_institution="Nature Climate Change",
            tier=EvidenceTier.TIER_1,
            doi="10.1038/s41558-026-00001-x",
            url="https://www.nature.com/articles/s41558-026-00001-x",
            verified_at=FIXED_TS,
        )
        apa_many = format_citation_apa(cit_many, locale="en")
        assert "Mélenchon, J.-L., de Gaulle, C.," in apa_many
        assert ", ... Auteur22, P. (n.d.)." in apa_many
        assert "Auteur20" not in apa_many
        assert "Auteur21" not in apa_many

        # Single BibTeX helper smoke check
        single_bib = format_citation_bibtex(cit_many)
        assert single_bib.startswith("@article{melenchonndlarge,")

    def test_doi_url_dedup_trailing_slash_and_percent_encoded_slash(self) -> None:
        cits = _sample_citations()
        base_doi = cits["t1"]
        trailing_slash = Citation(
            id="cit-doi-trailing-slash",
            title="Mirror with trailing slash",
            authors=["Thomas Piketty"],
            year=2025,
            venue_or_institution="DOI",
            tier=EvidenceTier.TIER_2,
            doi=None,
            url="https://doi.org/10.1257/aer.20250001/",
            verified_at=FIXED_TS,
        )
        encoded_slash = Citation(
            id="cit-doi-encoded-slash",
            title="Mirror with percent-encoded slash",
            authors=["Thomas Piketty"],
            year=2025,
            venue_or_institution="DOI",
            tier=EvidenceTier.TIER_2,
            doi=None,
            url="https://doi.org/10.1257%2Faer.20250001",
            verified_at=FIXED_TS,
        )
        deduped = deduplicate_citations([base_doi, trailing_slash, encoded_slash])
        assert len(deduped) == 1
        assert deduped[0].id == base_doi.id

    def test_bibtex_preserves_scientific_and_french_editorial_symbols(self) -> None:
        raw = f"Étude IPCC à +1,5 °C (±0,2{NNBSP}%), §{NNBSP}3.2, 2 × 10 − 1, n°{NNBSP}42"
        escaped = escape_bibtex(raw)
        assert escaped.isascii()
        assert r"{\textdegree}C" in escaped
        assert r"({\textpm}0,2\,\%)" in escaped
        assert r"{\S}\,3.2" in escaped
        assert r"2 {\texttimes} 10 - 1" in escaped
        assert r"n{\textdegree}\,42" in escaped

    def test_apa_french_locale_passes_imprimerie_nationale_typography(self) -> None:
        cits = _sample_citations()
        t4_with_archive = cits["t4"].model_copy(
            update={
                "archive_url": "https://web.archive.org/web/20261215/https://www.institutmontaigne.org/"
            }
        )
        for cit in [*cits.values(), t4_with_archive]:
            rendered_fr = format_citation_apa(cit, locale="fr")
            assert check_french_typography(rendered_fr) == [], (
                f"FR APA typography issue in {cit.id}: {rendered_fr}"
            )
        rendered_t4_fr = format_citation_apa(t4_with_archive, locale="fr")
        assert f"Archive{NNBSP}: https://web.archive.org/" in rendered_t4_fr
        assert f"{NNBSP}; " in rendered_t4_fr
        assert rendered_t4_fr.startswith("Institut Montaigne. (2026).")

    def test_particle_surname_sorting_matches_apa_and_bibtex_key(self) -> None:
        cit_le_pen = Citation(
            id="cit-le-pen",
            title="Discours économique",
            authors=["Marine Le Pen"],
            year=2026,
            venue_or_institution="Assemblée nationale",
            tier=EvidenceTier.TIER_4,
            url="https://example.fr/le-pen",
            verified_at=FIXED_TS,
            orientation_disclosure=_bt("Déclaration politique.", "Political statement."),
        )
        cit_martin = Citation(
            id="cit-martin",
            title="Analyse budgétaire",
            authors=["Alice Martin"],
            year=2026,
            venue_or_institution="Revue économique",
            tier=EvidenceTier.TIER_2,
            url="https://example.fr/martin",
            verified_at=FIXED_TS,
        )
        cit_de_gaulle_direct = Citation(
            id="cit-gaulle-1",
            title="Institutions de la Ve République",
            authors=["Charles de Gaulle"],
            year=1958,
            venue_or_institution="Journal officiel",
            tier=EvidenceTier.TIER_2,
            url="https://example.fr/gaulle-1",
            verified_at=FIXED_TS,
        )
        cit_de_gaulle_inverted = Citation(
            id="cit-gaulle-2",
            title="Mémoires d'espoir",
            authors=["de Gaulle, Charles"],
            year=1970,
            venue_or_institution="Plon",
            tier=EvidenceTier.TIER_3,
            url="https://example.fr/gaulle-2",
            verified_at=FIXED_TS,
        )

        ordered = deduplicate_citations(
            [cit_martin, cit_le_pen, cit_de_gaulle_inverted, cit_de_gaulle_direct]
        )
        assert [c.id for c in ordered] == [
            "cit-gaulle-1",
            "cit-gaulle-2",
            "cit-le-pen",
            "cit-martin",
        ]
        assert format_citation_apa(cit_le_pen).startswith("Le Pen, M. (2026).")
        assert format_citation_apa(cit_de_gaulle_direct).startswith("de Gaulle, C. (1958).")
        assert make_bibtex_key(cit_le_pen) == "lepen2026discours"
        assert make_bibtex_key(cit_de_gaulle_direct) == "degaulle1958institutions"
        assert make_bibtex_key(cit_de_gaulle_inverted) == "degaulle1970memoires"


# ---------------------------------------------------------------------------
# 5. Full Versioned Open-Data Release Bundle & Manifest Checksum Tests
# ---------------------------------------------------------------------------


class TestOpenDataBundle:
    def test_export_open_data_bundle_full_and_manifest_verification(self, tmp_path: Path) -> None:
        candidates = _sample_candidates()
        polls = _sample_polls()
        claims = _sample_claims()
        topic_briefs = _sample_topic_briefs()
        quiz_items = _sample_quiz_items()
        audit_report = _sample_audit_report()

        bundle_dir = tmp_path / "release-v0.1.0"
        outputs = export_open_data_bundle(
            bundle_dir,
            candidates=candidates,
            polls=polls,
            claims=claims,
            topic_briefs=topic_briefs,
            quiz_items=quiz_items,
            audit_report=audit_report,
            exported_at=FIXED_TS,
        )

        expected_files = {
            "candidates.json",
            "candidates.csv",
            "candidates.parquet",
            "polls.json",
            "polls.csv",
            "polls.parquet",
            "claims.json",
            "claims.csv",
            "claims.parquet",
            "topic_briefs.json",
            "quiz_items.json",
            "citations.bib",
            "citations_apa.txt",
            "audit_report.json",
            "manifest.json",
        }
        assert set(outputs.keys()) == expected_files
        assert all(path.is_file() for path in outputs.values())

        # Verify manifest schema, counts, and SHA-256 checksums independently
        manifest = ExportManifest.model_validate_json(
            outputs["manifest.json"].read_text(encoding="utf-8")
        )
        assert manifest.project_name == PROJECT_NAME
        assert manifest.project_slug == PROJECT_SLUG
        assert manifest.schema_version == SCHEMA_VERSION
        assert manifest.exported_at == FIXED_TS
        assert manifest.record_counts == {
            "candidates": 2,
            "polls": 2,
            "poll_rows": 4,
            "claims": 4,
            "topic_briefs": 2,
            "quiz_items": 2,
            "citations": 4,  # 4 unique citations deduplicated across claims + topic_briefs
        }
        assert {entry.filename for entry in manifest.files} == expected_files - {"manifest.json"}

        for entry in manifest.files:
            file_path = bundle_dir / entry.filename
            expected_sha = hashlib.sha256(file_path.read_bytes()).hexdigest()
            assert entry.sha256 == expected_sha
            assert entry.sha256 == compute_sha256(file_path)
            assert entry.size_bytes == file_path.stat().st_size

        # Built-in manifest verifier passes cleanly
        assert verify_bundle_manifest(bundle_dir) == []

        # Audit report round-trips cleanly via strict Pydantic schema
        loaded_audit = AuditReport.model_validate_json(
            outputs["audit_report.json"].read_text(encoding="utf-8")
        )
        assert loaded_audit == audit_report

        # Citations collected & deduplicated across claims and topic briefs match bundle files
        collected = collect_citations(claims=claims, topic_briefs=topic_briefs)
        assert len(collected) == 4
        assert "Entries: 4" in outputs["citations.bib"].read_text(encoding="utf-8")
        apa_paragraphs = outputs["citations_apa.txt"].read_text(encoding="utf-8").strip().split(
            "\n\n"
        )
        assert len(apa_paragraphs) == 4

        # Verify tampering and missing-file detection
        tampered_target = bundle_dir / "claims.csv"
        original_bytes = tampered_target.read_bytes()
        tampered_target.write_bytes(original_bytes + b" ")
        errors = verify_bundle_manifest(bundle_dir)
        assert any("Size mismatch for claims.csv" in e for e in errors)
        assert any("SHA-256 mismatch for claims.csv" in e for e in errors)

        tampered_target.unlink()
        missing_errors = verify_bundle_manifest(bundle_dir)
        assert missing_errors == ["Missing bundle file: claims.csv"]

    def test_bundle_without_audit_report_and_shuffled_determinism(self, tmp_path: Path) -> None:
        candidates = _sample_candidates()
        polls = _sample_polls()
        claims = _sample_claims()
        topic_briefs = _sample_topic_briefs()
        quiz_items = _sample_quiz_items()

        dir_a = tmp_path / "bundle_a"
        dir_b = tmp_path / "bundle_b"

        out_a = export_open_data_bundle(
            dir_a,
            candidates=candidates,
            polls=polls,
            claims=claims,
            topic_briefs=topic_briefs,
            quiz_items=quiz_items,
            audit_report=None,
            exported_at=FIXED_TS,
        )
        out_b = export_open_data_bundle(
            dir_b,
            candidates=list(reversed(candidates)),
            polls=list(reversed(polls)),
            claims=list(reversed(claims)),
            topic_briefs=list(reversed(topic_briefs)),
            quiz_items=list(reversed(quiz_items)),
            audit_report=None,
            exported_at=FIXED_TS,
        )

        assert "audit_report.json" not in out_a
        assert len(out_a) == 14
        assert verify_bundle_manifest(dir_a) == []
        assert verify_bundle_manifest(dir_b) == []

        # Deterministic byte-for-byte reproducibility across shuffled inputs
        for filename in sorted(out_a.keys()):
            assert out_a[filename].read_bytes() == out_b[filename].read_bytes(), (
                f"Non-deterministic bundle output detected in {filename}"
            )

    def test_empty_bundle_and_missing_manifest_error(self, tmp_path: Path) -> None:
        empty_dir = tmp_path / "empty_bundle"
        outputs = export_open_data_bundle(
            empty_dir,
            candidates=[],
            polls=[],
            claims=[],
            topic_briefs=[],
            quiz_items=[],
            audit_report=None,
            exported_at=FIXED_TS,
        )
        assert len(outputs) == 14
        assert verify_bundle_manifest(empty_dir) == []
        assert pl.read_parquet(outputs["claims.parquet"]).schema == CLAIM_TABLE_SCHEMA
        assert pl.read_parquet(outputs["polls.parquet"]).schema == POLL_TABLE_SCHEMA
        assert outputs["citations_apa.txt"].read_text(encoding="utf-8") == ""
        assert "Entries: 0" in outputs["citations.bib"].read_text(encoding="utf-8")

        missing_errors = verify_bundle_manifest(tmp_path / "does_not_exist")
        assert len(missing_errors) == 1
        assert "Missing manifest.json" in missing_errors[0]

    def test_bridging_doi_url_deduplication_all_permutations(self) -> None:
        cit_a = Citation(
            id="cit-1-a",
            title="Article A",
            authors=["Alice Martin"],
            year=2025,
            venue_or_institution="Journal",
            tier=EvidenceTier.TIER_1,
            doi="10.1257/aer.20259999",
            url="https://journal.example.org/a",
            verified_at=FIXED_TS,
        )
        cit_b = Citation(
            id="cit-2-bridge",
            title="Article A (mirror)",
            authors=["Alice Martin"],
            year=2025,
            venue_or_institution="Mirror",
            tier=EvidenceTier.TIER_2,
            doi="10.1257/AER.20259999",
            url="https://mirror.example.org/a",
            verified_at=FIXED_TS,
        )
        cit_c = Citation(
            id="cit-3-url-only",
            title="Article A (mirror no DOI)",
            authors=["Alice Martin"],
            year=2025,
            venue_or_institution="Mirror",
            tier=EvidenceTier.TIER_2,
            doi=None,
            url="https://MIRROR.EXAMPLE.ORG/a/",
            verified_at=FIXED_TS,
        )
        for perm in itertools.permutations([cit_a, cit_b, cit_c]):
            result = deduplicate_citations(list(perm))
            assert len(result) == 1
            assert result[0].id == "cit-1-a"

    def test_csv_and_parquet_preserve_commas_quotes_and_newlines(self, tmp_path: Path) -> None:
        claim = _sample_claims()[0].model_copy(
            update={
                "verbatim_quote_fr": (
                    f'«{NNBSP}Croissance, dette et inflation{NNBSP}: "zéro tabou" !{NNBSP}»\n'
                    "Deuxième ligne budgétaire."
                )
            }
        )
        csv_path = export_csv([claim], tmp_path / "special.csv")
        pq_path = export_parquet([claim], tmp_path / "special.parquet")

        assert pl.read_csv(csv_path)["verbatim_quote_fr"][0] == claim.verbatim_quote_fr
        assert pl.read_parquet(pq_path)["verbatim_quote_fr"][0] == claim.verbatim_quote_fr
