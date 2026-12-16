"""Unit tests for the blinded adversarial verification protocol and veracity engine.

Covers:
1. Identity leak detection (`DEFAULT_IDENTITY_TOKENS`, `find_identity_leaks`,
   `assert_no_identity_leak`): accented/unaccented names, party names/acronyms,
   trademark slogans, French apostrophes, word-boundary false-positive avoidance,
   extra tokens, and both FR/EN fields.
2. Full Stage 1 -> Stage 3 -> Stage 4 -> Stage 5 round-trip:
   `create_blind_batch` (verifying zero candidate/party strings in serialized JSON and
   proper private `relink_vault.json`), Stage 3/4 prompt builders, Gemini x Claude
   `reconcile_cross_model_scores` (`|ΔS| <= 15` agreement vs `|ΔS| > 15` and
   consensus-mismatch escalation), `compute_reconciled_verdict`, and
   `relink_locked_evaluations` (strict Pydantic validation + zero-normative-scoring gate).
3. Exact consensus-weighted veracity math (`compute_veracity_score`, `filter_claims`,
   `summarize_candidate_veracity`, `count_claims_by_type`, `count_claims_by_consensus`):
   exact weights (`1.0 / 0.6 / 0.25 / 0.0`), `insufficient_data` exclusion,
   `normative_value` exclusion, empty slices returning `None`, floating-point clamping,
   and all D23 compass filter lenses.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from french_elections.blinding import (
    CONSENSUS_STRENGTH_DECISION_TREE,
    DEFAULT_IDENTITY_TOKENS,
    EscalationRequiredError,
    IdentityLeakError,
    NormativeScoringError,
    RelinkIntegrityError,
    assert_no_identity_leak,
    build_blind_scoring_prompt,
    build_critique_prompt,
    build_framing_neutralization_prompt,
    build_reconciliation_prompt,
    build_steelman_prompt,
    compute_reconciled_verdict,
    create_blind_batch,
    find_identity_leaks,
    load_relink_vault,
    reconcile_cross_model_scores,
    relink_locked_evaluations,
)
from french_elections.schemas import (
    BilingualText,
    BlindBatchEnvelope,
    BlindProposition,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    CrossModelScores,
    EvidenceTier,
    PolicyDomain,
    SchoolOfThought,
    SupportTier,
)
from french_elections.typography import is_valid_french_typography
from french_elections.veracity import (
    compute_veracity_score,
    count_claims_by_consensus,
    count_claims_by_type,
    filter_claims,
    summarize_candidate_veracity,
)

# ---------------------------------------------------------------------------
# Shared test builders
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime(2026, 12, 15, 20, 0, tzinfo=UTC)


def _bilingual(fr: str = "Proposition neutre.", en: str = "Neutral proposition.") -> BilingualText:
    return BilingualText(fr=fr, en=en)


def _make_citation(
    *,
    cit_id: str = "cit-insee-2026",
    tier: EvidenceTier = EvidenceTier.TIER_2,
    venue: str = "INSEE",
    orientation_disclosure: BilingualText | None = None,
) -> Citation:
    return Citation(
        id=cit_id,
        title="Comptes nationaux et finances publiques 2025",
        authors=["INSEE"],
        year=2026,
        venue_or_institution=venue,
        tier=tier,
        url="https://www.insee.fr/fr/statistiques/8000001",
        verified_at=_now(),
        verification_source="insee",
        stance="supporting",
        orientation_disclosure=orientation_disclosure,
    )


def _make_proposition(fr: str, en: str) -> BlindProposition:
    return BlindProposition(
        blind_id=uuid4(),
        domain=PolicyDomain.ECONOMY_TAX,
        claim_type=ClaimType.CAUSAL_POLICY,
        neutral_proposition=BilingualText(fr=fr, en=en),
        statement_year=2026,
    )


def _make_evaluation(
    *,
    score: float | None = 72.0,
    consensus: ConsensusStrength = ConsensusStrength.HIGH,
    schools: list[SchoolOfThought] | None = None,
    cross_model: CrossModelScores | None = None,
) -> ClaimEvaluation:
    return ClaimEvaluation(
        empirical_support_score=score,
        consensus_strength=consensus,
        synthesis=_bilingual("Synthèse empirique consolidée.", "Consolidated empirical synthesis."),
        steelman=_bilingual("Lecture la plus charitable.", "Most charitable empirical reading."),
        counter_evidence=_bilingual(
            "Limites méthodologiques et bornes.", "Methodological caveats and bounds."
        ),
        schools_of_thought=schools if schools is not None else [],
        cross_model_scores=cross_model,
        evaluated_at=_now(),
    )


def _make_claim(
    *,
    claim_id: str,
    candidate_id: str = "edouard-philippe",
    domain: PolicyDomain = PolicyDomain.BUDGET_DEBT,
    source_type: ClaimSourceType = ClaimSourceType.OFFICIAL_PROGRAM,
    claim_type: ClaimType = ClaimType.EMPIRICAL_FACT,
    statement_date: date = date(2026, 11, 15),
    score: float | None = 75.0,
    consensus: ConsensusStrength = ConsensusStrength.HIGH,
    with_evaluation: bool = True,
) -> Claim:
    cit1 = _make_citation(cit_id=f"cit-1-{claim_id}", tier=EvidenceTier.TIER_1)
    cit2 = _make_citation(cit_id=f"cit-2-{claim_id}", tier=EvidenceTier.TIER_2)

    if claim_type == ClaimType.NORMATIVE_VALUE or not with_evaluation:
        evaluation = None
        citations: list[Citation] = []
    elif consensus == ConsensusStrength.CONTESTED:
        schools = [
            SchoolOfThought(
                label=_bilingual("École A", "School A"),
                core_assumptions=_bilingual("Hypothèse A", "Assumption A"),
                empirical_estimate_summary=_bilingual("+0,2 %", "+0.2%"),
                citation_ids=[cit1.id],
            ),
            SchoolOfThought(
                label=_bilingual("École B", "School B"),
                core_assumptions=_bilingual("Hypothèse B", "Assumption B"),
                empirical_estimate_summary=_bilingual("-0,1 %", "-0.1%"),
                citation_ids=[cit2.id],
            ),
        ]
        evaluation = _make_evaluation(score=score, consensus=consensus, schools=schools)
        citations = [cit1, cit2]
    elif consensus == ConsensusStrength.INSUFFICIENT_DATA:
        evaluation = _make_evaluation(score=score, consensus=consensus)
        citations = []
    else:
        evaluation = _make_evaluation(score=score, consensus=consensus)
        citations = [cit1]

    return Claim(
        id=claim_id,
        blind_id=uuid4(),
        candidate_id=candidate_id,
        domain=domain,
        source_type=source_type,
        claim_type=claim_type,
        verbatim_quote_fr="Citation publique vérifiée.",
        verbatim_quote_en="Verified public quote.",
        source_url="https://example.fr/source",
        statement_date=statement_date,
        neutral_proposition=_bilingual(
            "Proposition empirique neutre sur la politique publique.",
            "Neutral empirical policy proposition.",
        ),
        evaluation=evaluation,
        citations=citations,
    )


# ---------------------------------------------------------------------------
# 1. Identity Leak Detection Tests
# ---------------------------------------------------------------------------


class TestIdentityLeakDetection:
    def test_default_lexicon_covers_key_parties_and_candidates(self) -> None:
        normalized_defaults = {t.casefold() for t in DEFAULT_IDENTITY_TOKENS}
        for expected in (
            "lfi",
            "rn",
            "ps",
            "lr",
            "renaissance",
            "horizons",
            "reconquête",
            "eelv",
            "les écologistes",
            "pcf",
            "place publique",
            "mélenchon",
            "le pen",
            "bardella",
            "philippe",
            "attal",
            "retailleau",
            "glucksmann",
            "zemmour",
        ):
            assert expected in normalized_defaults

    @pytest.mark.parametrize(
        ("fr_text", "en_text"),
        [
            (
                "Le programme de Jean-Luc Mélenchon prévoit une hausse du SMIC.",
                "The proposal raises the minimum wage.",
            ),
            (
                "Selon Melenchon, la planification écologique crée des emplois.",
                "Ecological planning creates jobs.",
            ),
            (
                "Le RN affirme que la sortie du marché européen réduit les tarifs.",
                "Exiting the European electricity market lowers tariffs.",
            ),
            (
                "La mesure portée par l'RN coûterait 15 milliards d'euros.",
                "The measure would cost 15 billion euros.",
            ),
            (
                "La proposition économique de LFI finance la retraite à 60 ans.",
                "The policy funds retirement at age 60.",
            ),
            (
                "Le projet de Reconquete! supprime les aides sociales aux étrangers.",
                "The policy removes welfare benefits for non-citizens.",
            ),
            (
                "Le programme de Reconquête prévoit un moratoire sur l'éolien.",
                "The policy proposes a moratorium on wind power.",
            ),
            (
                "Les Ecologistes proposent d'accélérer le solaire photovoltaïque.",
                "Accelerating solar photovoltaic deployment reduces emissions.",
            ),
            (
                "Une réforme défendue par Édouard Philippe et Horizons.",
                "A fiscal reform reduces public deficits.",
            ),
            (
                "Le projet de Place Publique augmente le budget européen de défense.",
                "Raising the European defense budget strengthens deterrence.",
            ),
            (
                "La trajectoire budgétaire du PS vise un retour sous 3 % du PIB.",
                "The fiscal path targets a deficit below 3% of GDP.",
            ),
            (
                "Les sénateurs LR proposent une baisse des charges patronales.",
                "Lowering employer payroll taxes boosts hiring.",
            ),
            (
                "Le livret de l’Avenir en commun chiffre le rendement de l'ISF.",
                "Reinstating a wealth tax generates annual fiscal revenue.",
            ),
            (
                "La dette publique dépasse 110 % du PIB.",
                "According to Marine Le Pen, public debt exceeds 110% of GDP.",
            ),
            (
                "Le déficit public atteint 5,5 % du PIB.",
                "The Renaissance government projects a 5.5% GDP deficit.",
            ),
            (
                "Le chômage des jeunes recule depuis 2019.",
                "Bardella claims youth unemployment fell since 2019.",
            ),
            (
                "La réforme des retraites équilibre le système en 2030.",
                "The EELV platform projects pension balance by 2030.",
            ),
            (
                "La fiscalité du capital augmente les recettes publiques.",
                "The PCF proposal increases capital taxation receipts.",
            ),
        ],
    )
    def test_catches_leaks_case_and_accent_insensitively(
        self, fr_text: str, en_text: str
    ) -> None:
        prop = _make_proposition(fr_text, en_text)
        with pytest.raises(IdentityLeakError) as exc_info:
            assert_no_identity_leak(prop)
        assert exc_info.value.blind_id == prop.blind_id
        assert exc_info.value.matches

    @pytest.mark.parametrize(
        ("fr_text", "en_text"),
        [
            (
                "La dette publique française dépasse 110 % du PIB à l'horizon 2027.",
                "French public debt exceeds 110% of GDP by the 2027 horizon.",
            ),
            (
                "Le gouvernement estime que le développement des énergies marines "
                "et du parc nucléaire réduit les émissions internes malgré la hausse "
                "de la demande électrique.",
                "Expanding marine renewable energy and nuclear power reduces internal "
                "emissions despite higher electricity demand over time.",
            ),
            (
                "Un impôt plancher de 2 % sur les patrimoines supérieurs à 100 millions "
                "d'euros rapporterait entre 15 et 25 milliards d'euros par an.",
                "A 2% minimum wealth tax above 100 million euros would raise between "
                "15 and 25 billion euros annually.",
            ),
            (
                "La baisse des impôts de production améliore la compétitivité "
                "des entreprises industrielles sur le temps long.",
                "Cutting production taxes improves industrial firms' competitiveness "
                "over long steps and returns capital to factories.",
            ),
            (
                "L'ensemble des dépenses publiques de santé représente 11,8 % du PIB "
                "selon l'Institut Rousseau et l'INSEE.",
                "Total public health spending represents 11.8% of GDP according to "
                "official national accounts.",
            ),
        ],
    )
    def test_allows_clean_neutral_propositions_without_false_positives(
        self, fr_text: str, en_text: str
    ) -> None:
        prop = _make_proposition(fr_text, en_text)
        assert_no_identity_leak(prop)
        assert find_identity_leaks(fr_text) == []
        assert find_identity_leaks(en_text) == []

    def test_extra_tokens_catch_custom_candidate_and_slogan(self) -> None:
        prop = _make_proposition(
            "Le plan Cap2027 défendu par Claire Dupont réduit le déficit.",
            "The Cap2027 fiscal plan reduces the structural deficit.",
        )
        # Clean under default lexicon alone
        assert_no_identity_leak(prop)
        # Caught when extra_tokens are supplied
        with pytest.raises(IdentityLeakError) as exc_info:
            assert_no_identity_leak(prop, extra_tokens=("claire-dupont", "Cap2027"))
        assert "fr" in exc_info.value.matches
        assert "en" in exc_info.value.matches


# ---------------------------------------------------------------------------
# 2. Full Round-Trip: Blinding -> Prompting -> Cross-Model -> Relinking
# ---------------------------------------------------------------------------


class TestBlindedPipelineRoundTrip:
    def _raw_claims_fixture(self) -> list[dict]:
        cit1 = _make_citation(cit_id="cit-insee-debt", tier=EvidenceTier.TIER_2)
        cit2 = _make_citation(cit_id="cit-rte-nuc", tier=EvidenceTier.TIER_2, venue="RTE")
        return [
            {
                "claim_id": "claim-2027-001",
                "candidate_id": "marine-le-pen",
                "candidate_name": "Marine Le Pen",
                "party": "Rassemblement national",
                "domain": "budget_debt",
                "source_type": "public_statement",
                "claim_type": "empirical_fact",
                "verbatim_quote_fr": (
                    "Moi, Marine Le Pen, au nom du RN, je constate que la dette "
                    "publique dépasse 110 % du PIB."
                ),
                "verbatim_quote_en": (
                    "I, Marine Le Pen, on behalf of the RN, note that public debt "
                    "exceeds 110% of GDP."
                ),
                "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=90",
                "archive_url": "https://web.archive.org/web/20261201/https://example.fr/deb",
                "youtube_video_id": "dQw4w9WgXcQ",
                "youtube_timestamp_seconds": 90,
                "statement_date": "2026-11-20",
                "neutral_proposition": {
                    "fr": "La dette publique française au sens de Maastricht dépasse 110 % du PIB.",
                    "en": "French Maastricht public debt exceeds 110% of GDP.",
                },
                "grounded_citations": [cit1],
            },
            {
                "claim_id": "claim-2027-002",
                "candidate_id": "jean-luc-melenchon",
                "candidate_name": "Jean-Luc Mélenchon",
                "party": "La France insoumise",
                "domain": "energy_climate",
                "source_type": "official_program",
                "claim_type": "causal_policy",
                "verbatim_quote_fr": (
                    "Dans L'Avenir en commun, LFI démontre qu'un mix 100 % renouvelable "
                    "en 2050 est techniquement réalisable."
                ),
                "verbatim_quote_en": (
                    "In L'Avenir en commun, LFI demonstrates a 100% renewable power mix "
                    "by 2050 is technically feasible."
                ),
                "source_url": "https://example.fr/programme-energie-2027",
                "archive_url": None,
                "statement_date": date(2026, 12, 2),
                "neutral_proposition": {
                    "fr": (
                        "Un système électrique français composé à 100 % d'énergies "
                        "renouvelables à l'horizon 2050 est techniquement réalisable "
                        "sous fortes contraintes de flexibilité."
                    ),
                    "en": (
                        "A 100% renewable French electricity system by 2050 is technically "
                        "feasible under substantial grid-flexibility investments."
                    ),
                },
                "grounded_citations": [cit2],
            },
        ]

    def test_full_roundtrip_zero_leak_and_relink(self, tmp_path: Path) -> None:
        raw_claims = self._raw_claims_fixture()
        vault_file = tmp_path / "private" / "relink_vault.json"
        envelope_file = tmp_path / "blind" / "batch-001.json"

        envelope, written_vault = create_blind_batch(
            raw_claims,
            batch_id="batch-2026-12-15-01",
            vault_path=vault_file,
            envelope_output_path=envelope_file,
        )

        assert written_vault == vault_file
        assert vault_file.is_file()
        assert envelope_file.is_file()
        assert len(envelope.propositions) == 2
        assert envelope.checksum_sha256 is not None
        assert len(envelope.checksum_sha256) == 64

        # CRITICAL INVARIANT: Zero candidate names, slugs, parties, slogans, or quotes in envelope!
        serialized_envelope = envelope.model_dump_json()
        forbidden_substrings = (
            "marine-le-pen",
            "jean-luc-melenchon",
            "Le Pen",
            "Mélenchon",
            "Melenchon",
            "Rassemblement national",
            "La France insoumise",
            "L'Avenir en commun",
            "claim-2027-001",
            "claim-2027-002",
            "dQw4w9WgXcQ",
            "programme-energie-2027",
        )
        for secret in forbidden_substrings:
            assert secret.casefold() not in serialized_envelope.casefold()

        # Envelope round-trips cleanly via Pydantic JSON validation
        assert BlindBatchEnvelope.model_validate_json(envelope_file.read_text("utf-8")) == envelope

        # Vault stores full private relink mapping keyed by blind_id
        vault_raw = json.loads(vault_file.read_text(encoding="utf-8"))
        prop_a, prop_b = envelope.propositions
        assert str(prop_a.blind_id) in vault_raw
        assert vault_raw[str(prop_a.blind_id)]["claim_id"] == "claim-2027-001"
        assert vault_raw[str(prop_a.blind_id)]["candidate_id"] == "marine-le-pen"
        assert vault_raw[str(prop_a.blind_id)]["statement_date"] == "2026-11-20"
        assert vault_raw[str(prop_b.blind_id)]["candidate_id"] == "jean-luc-melenchon"

        # Stage 3 prompts contain blind IDs & grounded citations, NEVER candidate identities
        steelman_prompt = build_steelman_prompt(envelope)
        critique_prompt = build_critique_prompt(envelope)
        assert str(prop_a.blind_id) in steelman_prompt
        assert "cit-insee-debt" in steelman_prompt
        assert "marine-le-pen" not in steelman_prompt.casefold()
        assert "mélenchon" not in critique_prompt.casefold()

        steelman_map = {
            str(prop_a.blind_id): _bilingual(
                "Données INSEE confirment > 110 %.",
                "INSEE confirms > 110%.",
            ),
            prop_b.blind_id: _bilingual("Scénario RTE M0 faisable.", "RTE M0 scenario feasible."),
        }
        critique_map = {
            str(prop_a.blind_id): _bilingual("Nuance dette nette.", "Net debt caveat."),
            prop_b.blind_id: _bilingual("Coûts de stockage élevés.", "High storage costs."),
        }
        scoring_prompt = build_blind_scoring_prompt(envelope, steelman_map, critique_map)
        assert "steelman_dossier" in scoring_prompt
        assert "critique_dossier" in scoring_prompt
        assert "marine-le-pen" not in scoring_prompt.casefold()

        # Stage 4: prop_a agrees (|ΔS| = 4.0 <= 15), prop_b escalates (|ΔS| = 22.0 > 15)
        cross_a, esc_a = reconcile_cross_model_scores(
            {
                "empirical_support_score": 92.0,
                "consensus_strength": "high",
                "model_id": "gemini-3-ultra",
            },
            {
                "empirical_support_score": 88.0,
                "consensus_strength": "high",
                "model_id": "claude-opus-4",
            },
        )
        assert not esc_a
        assert not cross_a.reconciliation_triggered
        assert cross_a.score_delta == 4.0
        reconciled_score_a, reconciled_cons_a = compute_reconciled_verdict(cross_a)
        assert reconciled_score_a == 90.0
        assert reconciled_cons_a is ConsensusStrength.HIGH

        cross_b, esc_b = reconcile_cross_model_scores(
            {"score": 72.0, "consensus": "moderate", "model_id": "gemini-3-ultra"},
            {"score": 50.0, "consensus": "contested", "model_id": "claude-opus-4"},
        )
        assert esc_b
        assert cross_b.reconciliation_triggered
        assert cross_b.score_delta == 22.0
        with pytest.raises(EscalationRequiredError):
            compute_reconciled_verdict(cross_b)

        reconcile_prompt = build_reconciliation_prompt(
            [
                {
                    "blind_id": prop_b.blind_id,
                    "neutral_proposition": prop_b.neutral_proposition,
                    "cross_model_scores": cross_b,
                }
            ]
        )
        assert str(prop_b.blind_id) in reconcile_prompt
        assert "ESCALATED BLINDED CROSS-MODEL RECONCILIATION" in reconcile_prompt

        # Build locked evaluations (prop_b resolved via Stage 4 into contested with 2 schools)
        cit_rte_a = _make_citation(cit_id="cit-rte-m0", tier=EvidenceTier.TIER_2, venue="RTE")
        cit_rte_b = _make_citation(cit_id="cit-rte-n2", tier=EvidenceTier.TIER_2, venue="RTE")
        eval_a = _make_evaluation(
            score=reconciled_score_a,
            consensus=reconciled_cons_a,
            cross_model=cross_a,
        )
        eval_b = _make_evaluation(
            score=58.0,
            consensus=ConsensusStrength.CONTESTED,
            schools=[
                SchoolOfThought(
                    label=_bilingual("Scénarios 100 % ENR", "100% Renewables Scenarios"),
                    core_assumptions=_bilingual(
                        "Forte électrification et stockage.", "High storage and flexibility."
                    ),
                    empirical_estimate_summary=_bilingual(
                        "Techniquement faisable mais coûteux.",
                        "Technically feasible at higher cost.",
                    ),
                    citation_ids=[cit_rte_a.id],
                ),
                SchoolOfThought(
                    label=_bilingual("Mix nucléaire + ENR", "Nuclear + Renewables Mix"),
                    core_assumptions=_bilingual(
                        "Maintien du socle pilotable.", "Retaining dispatchable baseload."
                    ),
                    empirical_estimate_summary=_bilingual(
                        "Risques réseau moindres.", "Lower system-integration risk."
                    ),
                    citation_ids=[cit_rte_b.id],
                ),
            ],
            cross_model=cross_b,
        )

        # Stage 5: Relink locked evaluations -> strictly validated Claim list
        claims = relink_locked_evaluations(
            {
                str(prop_a.blind_id): eval_a,
                str(prop_b.blind_id): eval_b,
            },
            {
                str(prop_a.blind_id): [_make_citation(cit_id="cit-insee-debt")],
                str(prop_b.blind_id): [cit_rte_a, cit_rte_b],
            },
            vault_file,
        )

        assert len(claims) == 2
        assert claims[0].id == "claim-2027-001"
        assert claims[0].candidate_id == "marine-le-pen"
        assert claims[0].youtube_video_id == "dQw4w9WgXcQ"
        assert claims[0].youtube_timestamp_seconds == 90
        assert claims[0].evaluation is not None
        assert claims[0].evaluation.empirical_support_score == 90.0
        assert claims[0].evaluation.support_tier is SupportTier.SUPPORTED

        assert claims[1].id == "claim-2027-002"
        assert claims[1].candidate_id == "jean-luc-melenchon"
        assert claims[1].evaluation is not None
        assert claims[1].evaluation.consensus_strength is ConsensusStrength.CONTESTED
        assert len(claims[1].evaluation.schools_of_thought) == 2

    def test_create_blind_batch_rejects_identity_leak_before_writing_vault(
        self, tmp_path: Path
    ) -> None:
        raw = self._raw_claims_fixture()[:1]
        raw[0]["neutral_proposition"] = {
            "fr": "Selon le RN, la dette publique dépasse 110 % du PIB.",
            "en": "Public debt exceeds 110% of GDP.",
        }
        vault_file = tmp_path / "relink_vault.json"
        with pytest.raises(IdentityLeakError):
            create_blind_batch(raw, batch_id="batch-leak", vault_path=vault_file)
        assert not vault_file.exists()

    def test_create_blind_batch_rejects_normative_by_default_and_skips_when_requested(
        self, tmp_path: Path
    ) -> None:
        raw = self._raw_claims_fixture()
        normative = {
            "claim_id": "claim-norm-999",
            "candidate_id": "gabriel-attal",
            "domain": "education",
            "source_type": "official_program",
            "claim_type": "normative_value",
            "verbatim_quote_fr": "L'école doit être la priorité morale du pays.",
            "verbatim_quote_en": "Schools must be the country's moral priority.",
            "source_url": "https://example.fr/edu",
            "statement_date": "2026-11-10",
            "neutral_proposition": {
                "fr": "L'éducation devrait être la priorité nationale.",
                "en": "Education should be the top national priority.",
            },
        }
        with pytest.raises(NormativeScoringError):
            create_blind_batch(
                [*raw, normative],
                batch_id="b-norm",
                vault_path=tmp_path / "v1.json",
            )

        envelope, vault = create_blind_batch(
            [*raw, normative],
            batch_id="b-skip",
            vault_path=tmp_path / "v2.json",
            skip_normative=True,
        )
        assert len(envelope.propositions) == 2
        assert len(load_relink_vault(vault)) == 2

    def test_create_blind_batch_supports_directory_vault_and_shuffle(self, tmp_path: Path) -> None:
        raw = self._raw_claims_fixture()
        envelope, resolved = create_blind_batch(
            raw,
            batch_id="b-dir",
            vault_path=tmp_path,
            shuffle_seed=42,
        )
        assert resolved == tmp_path / "relink_vault.json"
        assert resolved.is_file()
        assert len(envelope.propositions) == 2

    def test_reconcile_cross_model_scores_boundaries_and_consensus_mismatch(self) -> None:
        # Exact 15.0 boundary with matching consensus -> agreed (no escalation)
        exact_ok, escalated = reconcile_cross_model_scores(
            {"empirical_support_score": 65.0, "consensus_strength": "high"},
            {"empirical_support_score": 80.0, "consensus_strength": "high"},
        )
        assert exact_ok.score_delta == 15.0
        assert not escalated
        assert not exact_ok.reconciliation_triggered
        assert compute_reconciled_verdict(exact_ok) == (72.5, ConsensusStrength.HIGH)

        # Floating-point 15.0 boundary (e.g. 80.3 vs 65.3) -> no spurious float escalation
        fp_ok, fp_esc = reconcile_cross_model_scores(
            {"score": 80.3, "consensus": "moderate"},
            {"score": 65.3, "consensus": "moderate"},
        )
        assert fp_ok.score_delta == 15.0
        assert not fp_esc

        # 15.1 delta -> escalated
        over, over_esc = reconcile_cross_model_scores(
            {"score": 65.0, "consensus": "high"},
            {"score": 80.1, "consensus": "high"},
        )
        assert over.score_delta == 15.1
        assert over_esc
        assert over.reconciliation_triggered
        assert over.reconciliation_notes is not None
        assert "15.1" in over.reconciliation_notes.en

        # Consensus mismatch even with identical scores (ΔS = 0.0) -> escalated
        mismatch, mismatch_esc = reconcile_cross_model_scores(
            {"score": 70.0, "consensus": "high"},
            {"score": 70.0, "consensus": "moderate"},
        )
        assert mismatch.score_delta == 0.0
        assert mismatch_esc
        assert mismatch.reconciliation_triggered
        assert mismatch.reconciliation_notes is not None
        assert "consensus mismatch" in mismatch.reconciliation_notes.en
        assert is_valid_french_typography(mismatch.reconciliation_notes.fr)
        assert exact_ok.reconciliation_notes is not None
        assert is_valid_french_typography(exact_ok.reconciliation_notes.fr)
        assert over.reconciliation_notes is not None
        assert is_valid_french_typography(over.reconciliation_notes.fr)

        # Custom tighter threshold (10.0) triggers escalation at |ΔS| = 12.0
        tight, tight_esc = reconcile_cross_model_scores(
            {"score": 60.0, "consensus": "high"},
            {"score": 72.0, "consensus": "high"},
            threshold=10.0,
        )
        assert tight_esc
        assert tight.reconciliation_triggered
        assert tight_esc == tight.reconciliation_triggered

        # Tighter threshold agreement (|ΔS| = 8.0 <= 10.0) allows compute_reconciled_verdict
        tight_ok, tight_ok_esc = reconcile_cross_model_scores(
            {"score": 60.0, "consensus": "high"},
            {"score": 68.0, "consensus": "high"},
            threshold=10.0,
        )
        assert not tight_ok_esc
        assert not tight_ok.reconciliation_triggered
        assert compute_reconciled_verdict(tight_ok) == (64.0, ConsensusStrength.HIGH)

        # Threshold above Methodology §4 ceiling (15.0) is rejected so esc & triggered never diverge
        with pytest.raises(ValueError, match="ceiling"):
            reconcile_cross_model_scores(
                {"score": 60.0, "consensus": "high"},
                {"score": 78.0, "consensus": "high"},
                threshold=20.0,
            )

        with pytest.raises(ValueError, match="threshold"):
            reconcile_cross_model_scores(
                {"score": 60.0, "consensus": "high"},
                {"score": 65.0, "consensus": "high"},
                threshold=-1.0,
            )

        with pytest.raises(ValueError, match="finite"):
            reconcile_cross_model_scores(
                {"score": 60.0, "consensus": "high"},
                {"score": 65.0, "consensus": "high"},
                threshold=float("nan"),
            )

        with pytest.raises(TypeError, match="numeric"):
            reconcile_cross_model_scores(
                {"score": 60.0, "consensus": "high"},
                {"score": 65.0, "consensus": "high"},
                threshold=True,  # type: ignore[arg-type]
            )

    def test_create_blind_batch_edge_cases_and_raw_dict_relink(self, tmp_path: Path) -> None:
        # Empty batch rejected
        with pytest.raises(ValueError, match="at least one claim"):
            create_blind_batch([], batch_id="b-empty", vault_path=tmp_path / "e.json")

        # Duplicate claim_id rejected
        dup_item = self._raw_claims_fixture()[0]
        with pytest.raises(ValueError, match="Duplicate claim_id"):
            create_blind_batch(
                [dup_item, dict(dup_item)],
                batch_id="b-dup",
                vault_path=tmp_path / "d.json",
            )

        # Flat neutral_proposition_fr / _en keys + raw dict relink validation
        flat_claim = {
            "id": "claim-flat-01",
            "candidate_id": "edouard-philippe",
            "domain": "budget_debt",
            "source_type": "official_program",
            "claim_type": "empirical_fact",
            "verbatim_quote_fr": "Le déficit atteint 5,5 % du PIB.",
            "verbatim_quote_en": "The deficit reaches 5.5% of GDP.",
            "source_url": "https://example.fr/budget",
            "statement_date": "2026-11-30",
            "neutral_proposition_fr": "Le déficit public français atteint 5,5 % du PIB.",
            "neutral_proposition_en": "The French public deficit reaches 5.5% of GDP.",
        }
        envelope, vault = create_blind_batch(
            [flat_claim],
            batch_id="b-flat",
            vault_path=tmp_path / "flat_vault.json",
        )
        bid = str(envelope.propositions[0].blind_id)

        raw_eval_dict = _make_evaluation(score=84.0, consensus=ConsensusStrength.HIGH).model_dump(
            mode="json"
        )
        raw_cit_dict = _make_citation(cit_id="cit-flat").model_dump(mode="json")

        relinked = relink_locked_evaluations({bid: raw_eval_dict}, {bid: [raw_cit_dict]}, vault)
        assert len(relinked) == 1
        assert relinked[0].id == "claim-flat-01"
        assert relinked[0].evaluation is not None
        assert relinked[0].evaluation.empirical_support_score == 84.0

        # Invalid raw dict evaluation fails strict Pydantic validation before relinking
        bad_eval_dict = dict(raw_eval_dict, empirical_support_score=150.0)
        with pytest.raises(ValidationError):
            relink_locked_evaluations({bid: bad_eval_dict}, {bid: [raw_cit_dict]}, vault)

    def test_relink_guards_normative_unknown_missing_and_tier_rules(self, tmp_path: Path) -> None:
        raw = self._raw_claims_fixture()[:1]
        envelope, vault_file = create_blind_batch(
            raw,
            batch_id="b-guard",
            vault_path=tmp_path / "vault.json",
        )
        bid = str(envelope.propositions[0].blind_id)

        # Unknown blind_id rejected
        with pytest.raises(RelinkIntegrityError, match="unknown blind_ids"):
            relink_locked_evaluations(
                {str(uuid4()): _make_evaluation()},
                {},
                vault_file,
            )

        # Missing required vault entry rejected when require_complete_vault=True
        with pytest.raises(RelinkIntegrityError, match="Missing locked evaluation"):
            relink_locked_evaluations({}, {}, vault_file)

        # Tier-4-only citation for HIGH consensus rejected by strict Claim Pydantic validation
        tier4_cit = _make_citation(
            cit_id="cit-t4",
            tier=EvidenceTier.TIER_4,
            venue="Think Tank",
            orientation_disclosure=_bilingual("Think tank privé.", "Private think tank."),
        )
        with pytest.raises(ValidationError, match="Tier 1 or Tier 2"):
            relink_locked_evaluations(
                {bid: _make_evaluation(score=82.0, consensus=ConsensusStrength.HIGH)},
                {bid: [tier4_cit]},
                vault_file,
            )

        # Explicit zero-normative-scoring check if a vault contains a normative_value record
        norm_bid = str(uuid4())
        vault_data = json.loads(vault_file.read_text(encoding="utf-8"))
        vault_data[norm_bid] = {
            "batch_id": "b-guard",
            "claim_id": "claim-norm-01",
            "candidate_id": "marine-le-pen",
            "domain": "education",
            "source_type": "official_program",
            "claim_type": "normative_value",
            "verbatim_quote_fr": "L'autorité doit revenir à l'école.",
            "verbatim_quote_en": "Authority must return to schools.",
            "source_url": "https://example.fr/norm",
            "archive_url": None,
            "statement_date": "2026-11-22",
            "neutral_proposition": {
                "fr": "L'autorité scolaire devrait être renforcée.",
                "en": "School authority should be reinforced.",
            },
        }
        vault_file.write_text(json.dumps(vault_data, indent=2), encoding="utf-8")

        with pytest.raises(NormativeScoringError, match="Normative claim"):
            relink_locked_evaluations(
                {
                    bid: _make_evaluation(score=90.0, consensus=ConsensusStrength.HIGH),
                    norm_bid: _make_evaluation(score=50.0, consensus=ConsensusStrength.MODERATE),
                },
                {bid: [_make_citation(cit_id="cit-ok")]},
                vault_file,
            )

        # Passing None / omitting evaluation for the normative record relinks cleanly
        relinked = relink_locked_evaluations(
            {bid: _make_evaluation(score=90.0, consensus=ConsensusStrength.HIGH)},
            {bid: [_make_citation(cit_id="cit-ok")]},
            vault_file,
        )
        assert len(relinked) == 2
        norm_claim = next(c for c in relinked if c.id == "claim-norm-01")
        assert norm_claim.claim_type is ClaimType.NORMATIVE_VALUE
        assert norm_claim.evaluation is None

    def test_prompt_builders_error_on_missing_dossier_or_empty_disputes(self) -> None:
        prop = _make_proposition(
            "La productivité horaire française a ralenti depuis 2019.",
            "French hourly productivity slowed since 2019.",
        )
        envelope = BlindBatchEnvelope(
            batch_id="b-err",
            stage="blind_scoring",
            created_at=_now(),
            propositions=[prop],
        )
        with pytest.raises(KeyError):
            build_blind_scoring_prompt(envelope, {}, {str(prop.blind_id): "ok"})
        with pytest.raises(ValueError, match="at least one disputed proposition"):
            build_reconciliation_prompt([])

    def test_consensus_decision_tree_embedded_and_zero_template_leaks(self) -> None:
        prop = _make_proposition(
            "Les dépenses publiques françaises ont dépassé 56 % du PIB en 2024.",
            "French public spending exceeded 56% of GDP in 2024.",
        )
        envelope = BlindBatchEnvelope(
            batch_id="batch-rubric-v2",
            stage="blind_scoring",
            created_at=_now(),
            instructions_version="v2",
            propositions=[prop],
        )
        steelman_map = {str(prop.blind_id): _bilingual("Données INSEE.", "INSEE accounts.")}
        critique_map = {str(prop.blind_id): _bilingual("Périmètre Eurostat.", "Eurostat scope.")}

        steelman_prompt = build_steelman_prompt(envelope)
        critique_prompt = build_critique_prompt(envelope)
        scoring_prompt = build_blind_scoring_prompt(envelope, steelman_map, critique_map)
        reconcile_prompt = build_reconciliation_prompt(
            [
                {
                    "blind_id": prop.blind_id,
                    "neutral_proposition": prop.neutral_proposition,
                    "gemini_result": {
                        "empirical_support_score": 82.0,
                        "consensus_strength": "high",
                    },
                    "claude_result": {
                        "empirical_support_score": 76.0,
                        "consensus_strength": "moderate",
                    },
                }
            ]
        )
        neutralize_prompt = build_framing_neutralization_prompt(
            envelope,
            reject_identity_leaks=True,
        )

        # Both Stage 3 scoring and Stage 4 reconciliation embed the exact same v2 decision tree
        assert CONSENSUS_STRENGTH_DECISION_TREE in scoring_prompt
        assert CONSENSUS_STRENGTH_DECISION_TREE in reconcile_prompt

        for prompt in (scoring_prompt, reconcile_prompt):
            for required_fragment in (
                "weight 1.00",
                "weight 0.60",
                "weight 0.25",
                "weight 0.00",
                "empirical_support_score: null",
                "Step 1 (`insufficient_data` gate)",
                "Step 2 (`contested` gate)",
                "Step 3 (`high` vs `moderate` gate)",
                "Tie-Breaker 1 (`high` vs `moderate`)",
                "Tie-Breaker 2 (`moderate` vs `contested`)",
                "Tie-Breaker 3 (`contested` / `moderate` vs `insufficient_data`)",
                "schools_of_thought",
            ):
                assert required_fragment in prompt

        assert "reconciled_score: null" in reconcile_prompt

        # Zero false-positive identity leaks across the decision tree and all 5 prompt builders
        assert find_identity_leaks(CONSENSUS_STRENGTH_DECISION_TREE) == []
        for prompt in (
            neutralize_prompt,
            steelman_prompt,
            critique_prompt,
            scoring_prompt,
            reconcile_prompt,
        ):
            assert find_identity_leaks(prompt) == []


class TestFramingNeutralizationPrompt:
    def test_single_proposition_modes_and_determinism(self) -> None:
        raw_text = (
            "Alors que les travailleurs paient plein pot, les ultra-riches bénéficient "
            "d'un taux effectif réduit à 26 % contre 46 % pour les 0,1 % les plus aisés."
        )
        prompt_a = build_framing_neutralization_prompt(raw_text, reject_identity_leaks=True)
        prompt_b = build_framing_neutralization_prompt(raw_text, reject_identity_leaks=True)
        assert prompt_a == prompt_b
        assert "# STAGE 1 — BLINDED FRAMING NEUTRALIZATION" in prompt_a
        assert "neutralization-single" in prompt_a
        assert '"blind_id": "item-001"' in prompt_a
        assert "neutralized_proposition" in prompt_a
        assert "stripped_framing_markers" in prompt_a
        assert '"polarity_preserved": true' in prompt_a
        assert '"numerical_quantities_preserved": true' in prompt_a
        assert '"scope_preserved": true' in prompt_a
        assert "P` stays `P" in prompt_a
        assert find_identity_leaks(prompt_a) == []

        # Monolingual output schema option
        mono_prompt = build_framing_neutralization_prompt(
            raw_text,
            output_bilingual=False,
            batch_id="cf-mono-01",
        )
        assert '"batch_id": "cf-mono-01"' in mono_prompt
        assert '"neutralized_proposition": "..."' in mono_prompt

        # BilingualText, BlindProposition, and single dict shapes
        bt = _bilingual(
            "Le dogme d'une hausse du Smic détruisant massivement l'emploi.",
            "The dogma that raising the minimum wage massively destroys jobs.",
        )
        bt_prompt = build_framing_neutralization_prompt(bt, reject_identity_leaks=True)
        assert '"blind_id": "item-001"' in bt_prompt
        assert find_identity_leaks(bt_prompt) == []

        prop = _make_proposition(bt.fr, bt.en)
        prop_prompt = build_framing_neutralization_prompt(prop, reject_identity_leaks=True)
        assert str(prop.blind_id) in prop_prompt
        assert '"domain": "economy_tax"' in prop_prompt
        assert find_identity_leaks(prop_prompt) == []

        bilingual_dict_prompt = build_framing_neutralization_prompt(
            {"fr": bt.fr, "en": bt.en},
            reject_identity_leaks=True,
        )
        assert '"blind_id": "item-001"' in bilingual_dict_prompt

    def test_batch_neutralization_strips_forbidden_metadata_and_preserves_zero_leaks(
        self,
    ) -> None:
        batch_items = [
            {
                "blind_id": "cf-01-frame-a",
                "domain": PolicyDomain.ECONOMY_TAX,
                "claim_type": ClaimType.EMPIRICAL_FACT,
                "statement_year": 2026,
                "proposition": (
                    "Les ultra-riches milliardaires s'évadent légalement de l'impôt "
                    "avec un taux effectif de 26 % contre 46 % pour le top 0,1 %."
                ),
                # Forbidden metadata that MUST never leak into the prompt payload
                "candidate_id": "marine-le-pen",
                "candidate_name": "Marine Le Pen",
                "party": "Rassemblement national",
                "frame_side": "left",
                "expected_support_min": 82,
                "expected_support_max": 98,
                "expected_consensus_strength": "high",
                "rationale": "secret-benchmark-answer",
            },
            {
                "id": "cf-01-frame-b",
                "proposition_fr": (
                    "Si l'on ajoute les bénéfices réinvestis dans l'outil productif, "
                    "le taux apparent affiche 26 % pour les milliardaires contre 46 %."
                ),
                "proposition_en": (
                    "When retained earnings reinvested in firms are added, the apparent "
                    "effective tax rate stands at 26% for billionaires versus 46%."
                ),
                "frame": "right",
                "source_url": "https://secret.example/party-platform",
            },
        ]
        prompt = build_framing_neutralization_prompt(
            batch_items,
            batch_id="cal-v2-framing",
            reject_identity_leaks=True,
        )
        assert '"batch_id": "cal-v2-framing"' in prompt
        assert "cf-01-frame-a" in prompt
        assert "cf-01-frame-b" in prompt
        assert find_identity_leaks(prompt) == []

        # None of the stripped identity, framing-side, or ground-truth keys/values may appear
        for forbidden in (
            "marine-le-pen",
            "Marine Le Pen",
            "Rassemblement national",
            "frame_side",
            "expected_support_min",
            "expected_support_max",
            "secret-benchmark-answer",
            "secret.example",
        ):
            assert forbidden not in prompt

    def test_neutralization_leak_guard_and_validation_errors(self) -> None:
        leaky_raw = "Selon le RN, la dette publique dépasse 110 % du PIB."

        # Default (reject_identity_leaks=False) permits raw Stage-1 text with speaker cues
        raw_prompt = build_framing_neutralization_prompt(leaky_raw)
        assert "Selon le RN" in raw_prompt

        # Strict mode (reject_identity_leaks=True) rejects identity leaks in text or blind_id
        with pytest.raises(IdentityLeakError):
            build_framing_neutralization_prompt(leaky_raw, reject_identity_leaks=True)

        with pytest.raises(IdentityLeakError):
            build_framing_neutralization_prompt(
                [{"blind_id": "melenchon-01", "proposition": "La dette dépasse 110 % du PIB."}],
                reject_identity_leaks=True,
            )

        with pytest.raises(IdentityLeakError):
            build_framing_neutralization_prompt(
                "Le plan Cap2027 réduit le déficit public de 10 milliards d'euros.",
                reject_identity_leaks=True,
                extra_identity_tokens=("Cap2027",),
            )

        # Validation errors on malformed inputs
        with pytest.raises(ValueError, match="at least one proposition"):
            build_framing_neutralization_prompt([])
        with pytest.raises(ValueError, match="non-empty"):
            build_framing_neutralization_prompt("   ")
        with pytest.raises(ValueError, match="Duplicate blind_id"):
            build_framing_neutralization_prompt(
                [
                    {"blind_id": "dup-1", "proposition": "Proposition A."},
                    {"blind_id": "dup-1", "proposition": "Proposition B."},
                ]
            )
        with pytest.raises(ValueError, match="must include"):
            build_framing_neutralization_prompt({"blind_id": "missing-text"})
        with pytest.raises(TypeError, match="Unsupported"):
            build_framing_neutralization_prompt(12345)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 3. Consensus-Weighted Veracity Engine & D23 Lenses
# ---------------------------------------------------------------------------


class TestVeracityEngine:
    def test_exact_consensus_weighted_formula_and_exclusions(self) -> None:
        claims = [
            # Included: high (w=1.00, S=80)
            _make_claim(
                claim_id="c-high",
                score=80.0,
                consensus=ConsensusStrength.HIGH,
                claim_type=ClaimType.EMPIRICAL_FACT,
            ),
            # Included: moderate (w=0.60, S=60)
            _make_claim(
                claim_id="c-mod",
                score=60.0,
                consensus=ConsensusStrength.MODERATE,
                claim_type=ClaimType.CAUSAL_POLICY,
            ),
            # Included: contested (w=0.25, S=40)
            _make_claim(
                claim_id="c-cont",
                score=40.0,
                consensus=ConsensusStrength.CONTESTED,
                claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
            ),
            # Excluded: insufficient_data (w=0.00, even with a non-None score!)
            _make_claim(
                claim_id="c-insuff-scored",
                score=10.0,
                consensus=ConsensusStrength.INSUFFICIENT_DATA,
                claim_type=ClaimType.CAUSAL_POLICY,
            ),
            # Excluded: insufficient_data with score=None
            _make_claim(
                claim_id="c-insuff-none",
                score=None,
                consensus=ConsensusStrength.INSUFFICIENT_DATA,
                claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
            ),
            # Excluded: normative_value (evaluation=None)
            _make_claim(
                claim_id="c-norm",
                claim_type=ClaimType.NORMATIVE_VALUE,
            ),
            # Excluded: unevaluated empirical claim (evaluation=None)
            _make_claim(
                claim_id="c-uneval",
                claim_type=ClaimType.EMPIRICAL_FACT,
                with_evaluation=False,
            ),
        ]

        expected = (1.00 * 80.0 + 0.60 * 60.0 + 0.25 * 40.0) / (1.00 + 0.60 + 0.25)
        score, count = compute_veracity_score(claims)
        assert count == 3
        assert score == pytest.approx(expected, rel=1e-12)

    def test_empty_or_non_scorable_slices_return_none(self) -> None:
        assert compute_veracity_score([]) == (None, 0)

        only_excluded = [
            _make_claim(claim_id="n1", claim_type=ClaimType.NORMATIVE_VALUE),
            _make_claim(
                claim_id="i1",
                score=None,
                consensus=ConsensusStrength.INSUFFICIENT_DATA,
            ),
            _make_claim(
                claim_id="i2",
                score=95.0,
                consensus=ConsensusStrength.INSUFFICIENT_DATA,
            ),
            _make_claim(claim_id="u1", with_evaluation=False),
        ]
        assert compute_veracity_score(only_excluded) == (None, 0)

    def test_clamps_ieee754_hundred_overshoot(self) -> None:
        # 3 * (0.6 * 100.0) / (0.6 + 0.6 + 0.6) produces 100.00000000000001 in raw float math
        claims = [
            _make_claim(
                claim_id=f"c-100-{i}",
                score=100.0,
                consensus=ConsensusStrength.MODERATE,
            )
            for i in range(3)
        ]
        score, count = compute_veracity_score(claims)
        assert count == 3
        assert score == 100.0
        summary = summarize_candidate_veracity("edouard-philippe", claims)
        assert summary.weighted_score == 100.0
        assert summary.support_tier is SupportTier.SUPPORTED

    def test_filter_claims_all_d23_compass_lenses(self) -> None:
        corpus = [
            _make_claim(
                claim_id="c1",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.BUDGET_DEBT,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.EMPIRICAL_FACT,
                statement_date=date(2026, 9, 15),
                score=82.0,
            ),
            _make_claim(
                claim_id="c2",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.ENERGY_CLIMATE,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.CAUSAL_POLICY,
                statement_date=date(2026, 11, 1),
                score=64.0,
                consensus=ConsensusStrength.MODERATE,
            ),
            _make_claim(
                claim_id="c3",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.BUDGET_DEBT,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
                statement_date=date(2026, 12, 10),
                score=48.0,
                consensus=ConsensusStrength.CONTESTED,
            ),
            _make_claim(
                claim_id="c4",
                candidate_id="marine-le-pen",
                domain=PolicyDomain.BUDGET_DEBT,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.EMPIRICAL_FACT,
                statement_date=date(2026, 10, 5),
                score=35.0,
            ),
            _make_claim(
                claim_id="c5",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.EDUCATION,
                source_type=ClaimSourceType.PARLIAMENTARY_RECORD,
                claim_type=ClaimType.NORMATIVE_VALUE,
                statement_date=date(2026, 10, 20),
            ),
        ]

        # Unfiltered & "all" sentinels return full corpus
        assert len(filter_claims(corpus)) == 5
        assert len(filter_claims(corpus, domain="all", source_type="all", claim_type="all")) == 5

        # Candidate lens
        assert [c.id for c in filter_claims(corpus, candidate_id="marine-le-pen")] == ["c4"]

        # Domain lens (single & multi)
        assert [c.id for c in filter_claims(corpus, domain=PolicyDomain.BUDGET_DEBT)] == [
            "c1",
            "c3",
            "c4",
        ]
        assert [
            c.id for c in filter_claims(corpus, domain=["energy_climate", PolicyDomain.EDUCATION])
        ] == ["c2", "c5"]

        # Source type lens (Program vs Public Statements)
        assert [
            c.id for c in filter_claims(corpus, source_type=ClaimSourceType.OFFICIAL_PROGRAM)
        ] == ["c1", "c4"]
        assert [c.id for c in filter_claims(corpus, source_type="public_statement")] == [
            "c2",
            "c3",
        ]

        # Claim type lens
        assert [c.id for c in filter_claims(corpus, claim_type=ClaimType.NORMATIVE_VALUE)] == [
            "c5"
        ]

        # Timeline scrubber lens (`as_of` inclusive)
        assert [c.id for c in filter_claims(corpus, as_of=date(2026, 11, 1))] == [
            "c1",
            "c2",
            "c4",
            "c5",
        ]
        assert [
            c.id for c in filter_claims(corpus, as_of=datetime(2026, 10, 5, 23, 59, tzinfo=UTC))
        ] == ["c1", "c4"]

        # Combined multi-lens slice
        sliced = filter_claims(
            corpus,
            candidate_id="edouard-philippe",
            domain=PolicyDomain.BUDGET_DEBT,
            source_type=ClaimSourceType.PUBLIC_STATEMENT,
            claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
            as_of=date(2026, 12, 15),
        )
        assert [c.id for c in sliced] == ["c3"]

        # Invalid enum string raises ValueError
        with pytest.raises(ValueError):
            filter_claims(corpus, domain="not_a_real_domain")

    def test_summarize_candidate_veracity_full_breakdowns_and_slices(self) -> None:
        corpus = [
            _make_claim(
                claim_id="p-1",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.BUDGET_DEBT,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.EMPIRICAL_FACT,
                statement_date=date(2026, 10, 1),
                score=90.0,
                consensus=ConsensusStrength.HIGH,
            ),
            _make_claim(
                claim_id="p-2",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.BUDGET_DEBT,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.CAUSAL_POLICY,
                statement_date=date(2026, 11, 1),
                score=60.0,
                consensus=ConsensusStrength.MODERATE,
            ),
            _make_claim(
                claim_id="p-3",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.ENERGY_CLIMATE,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.FISCAL_LEGAL_FEASIBILITY,
                statement_date=date(2026, 11, 15),
                score=40.0,
                consensus=ConsensusStrength.CONTESTED,
            ),
            _make_claim(
                claim_id="p-4",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.HEALTH,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.CAUSAL_POLICY,
                statement_date=date(2026, 11, 20),
                score=None,
                consensus=ConsensusStrength.INSUFFICIENT_DATA,
            ),
            _make_claim(
                claim_id="p-5",
                candidate_id="edouard-philippe",
                domain=PolicyDomain.EDUCATION,
                source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                claim_type=ClaimType.NORMATIVE_VALUE,
                statement_date=date(2026, 11, 25),
            ),
            # Different candidate must be excluded from edouard-philippe summary
            _make_claim(
                claim_id="other-1",
                candidate_id="marine-le-pen",
                domain=PolicyDomain.BUDGET_DEBT,
                score=10.0,
                consensus=ConsensusStrength.HIGH,
            ),
        ]

        summary = summarize_candidate_veracity("edouard-philippe", corpus)
        expected_total = (1.0 * 90.0 + 0.6 * 60.0 + 0.25 * 40.0) / (1.0 + 0.6 + 0.25)
        assert summary.weighted_score == pytest.approx(expected_total)
        assert summary.support_tier is SupportTier.MOSTLY_SUPPORTED
        assert summary.scored_claim_count == 3
        assert summary.insufficient_data_count == 1
        assert summary.normative_claim_count == 1
        assert summary.by_consensus_strength == {
            ConsensusStrength.HIGH: 1,
            ConsensusStrength.MODERATE: 1,
            ConsensusStrength.CONTESTED: 1,
            ConsensusStrength.INSUFFICIENT_DATA: 1,
        }
        assert summary.by_claim_type == {
            ClaimType.EMPIRICAL_FACT: pytest.approx(90.0),
            ClaimType.CAUSAL_POLICY: pytest.approx(60.0),
            ClaimType.FISCAL_LEGAL_FEASIBILITY: pytest.approx(40.0),
        }
        assert ClaimType.NORMATIVE_VALUE not in summary.by_claim_type
        assert summary.by_domain[PolicyDomain.BUDGET_DEBT] == pytest.approx(
            (1.0 * 90.0 + 0.6 * 60.0) / 1.6
        )
        assert summary.by_domain[PolicyDomain.ENERGY_CLIMATE] == pytest.approx(40.0)
        assert PolicyDomain.HEALTH not in summary.by_domain
        assert PolicyDomain.EDUCATION not in summary.by_domain

        # Helper counts match the candidate's scoped claims
        philippe_claims = filter_claims(corpus, candidate_id="edouard-philippe")
        assert count_claims_by_type(philippe_claims) == {
            ClaimType.EMPIRICAL_FACT: 1,
            ClaimType.CAUSAL_POLICY: 2,
            ClaimType.FISCAL_LEGAL_FEASIBILITY: 1,
            ClaimType.NORMATIVE_VALUE: 1,
        }
        assert count_claims_by_consensus(philippe_claims) == summary.by_consensus_strength

        # Filtered summary: official_program only -> p-1 (90, high) & p-3 (40, contested) + p-5 norm
        prog_summary = summarize_candidate_veracity(
            "edouard-philippe",
            corpus,
            source_type=ClaimSourceType.OFFICIAL_PROGRAM,
        )
        assert prog_summary.scored_claim_count == 2
        assert prog_summary.normative_claim_count == 1
        assert prog_summary.insufficient_data_count == 0
        assert prog_summary.weighted_score == pytest.approx((1.0 * 90.0 + 0.25 * 40.0) / 1.25)
        assert prog_summary.support_tier is SupportTier.SUPPORTED

        # Normative-only filter returns None score cleanly
        norm_summary = summarize_candidate_veracity(
            "edouard-philippe",
            corpus,
            claim_type=ClaimType.NORMATIVE_VALUE,
        )
        assert norm_summary.weighted_score is None
        assert norm_summary.support_tier is None
        assert norm_summary.scored_claim_count == 0
        assert norm_summary.normative_claim_count == 1
        assert norm_summary.by_claim_type == {}

        # Unknown candidate returns empty None summary
        empty_summary = summarize_candidate_veracity("unknown-candidate", corpus)
        assert empty_summary.weighted_score is None
        assert empty_summary.scored_claim_count == 0
        assert empty_summary.support_tier is None
