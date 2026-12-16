"""Offline unit tests for multi-source ingestion modules (D15, D16, D37).

All network-facing clients are tested strictly offline via `respx` HTTP mocks and
synthetic French VTT / JSON3 / parliamentary JSON fixtures (ZERO live network calls).
"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from french_elections.config import CORE_DOMAINS, YOUTUBE_CURATED_CHANNELS
from french_elections.ingestion import (
    DATAN_BASE_URL,
    EP_API_V2_BASE_URL,
    HOWTHEYVOTE_BASE_URL,
    NOSDEPUTES_BASE_URL,
    SENAT_BASE_URL,
    CaptionNotFoundError,
    ParliamentaryVoteClient,
    RawClaimInput,
    StatedStance,
    TranscriptSegment,
    VoteRecord,
    append_claim_revision,
    build_gemini_youtube_extraction_prompt,
    build_nocookie_embed_url,
    build_timestamped_youtube_url,
    canonicalize_curated_channel,
    classify_manifesto_source_type,
    compare_program_vs_votes,
    extract_youtube_video_id,
    fetch_ytdlp_captions,
    get_verdict_timeline,
    infer_policy_domain,
    ingest_raw_claim,
    is_archive_snapshot_url,
    is_channel_in_curated_roster,
    normalize_french_for_matching,
    normalize_vote_position,
    parse_assemblee_scrutin_json,
    parse_json3_segments,
    parse_vtt_segments,
    tag_pre_manifesto_context,
    verify_quote_against_transcript,
)
from french_elections.ingestion.parliament import (
    build_senat_scrutin_url,
    parse_assemblee_scrutins_payload,
    parse_ep_api_v2_votes,
    parse_ep_rcv_xml,
    parse_howtheyvote_bulk_csv,
    parse_howtheyvote_votes,
    parse_senat_scrutin_html,
    parse_senat_votes,
)
from french_elections.schemas import (
    BilingualText,
    Citation,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    EvidenceTier,
    PolicyDomain,
    SchoolOfThought,
)
from french_elections.typography import (
    NNBSP,
    check_french_typography,
    is_valid_french_typography,
)

# ===========================================================================
# Synthetic Fixtures (French VTT, JSON3, and Citations)
# ===========================================================================

SYNTHETIC_FRENCH_VTT = """WEBVTT
Kind: captions
Language: fr

NOTE Synthetic French presidential TV debate excerpt for offline verification tests.

STYLE
::cue { color: white; }

1
00:00:12.000 --> 00:00:16.500 align:start position:0%
Bonsoir à toutes et à tous, merci de nous rejoindre sur France 2.

2
00:01:40.200 --> 00:01:44.800
<00:01:40.500><c>Nous devons</c> <00:01:41.200><c>ramener le déficit public</c>
sous la barre des 3 % du PIB

3
00:01:44.810 --> 00:01:49.500
sous la barre des 3 % du PIB
d&apos;ici 2029 sans augmenter les impôts des ménages.

4
00:01:49.510 --> 00:01:49.520
sous la barre des 3 % du PIB
d&apos;ici 2029 sans augmenter les impôts des ménages.

5
00:04:15.000 --> 00:04:22.400
L&apos;énergie nucléaire représente près de 70 % de la production électrique française
et garantit notre souveraineté énergétique.

6
00:09:30.000 --> 00:09:35.000
Nous devons ramener le déficit public sous la barre des 3 % du PIB d&apos;ici 2029.
"""

SYNTHETIC_FRENCH_JSON3: dict[str, Any] = {
    "wireMagic": "pb3",
    "events": [
        {"tStartMs": 0, "dDurationMs": 3000, "segs": [{"utf8": "\n"}]},
        {
            "tStartMs": 62500,
            "dDurationMs": 4200,
            "segs": [
                {"utf8": "Le pouvoir d'achat "},
                {"utf8": "des Français a progressé "},
            ],
        },
        {
            "tStartMs": 66700,
            "dDurationMs": 3800,
            "segs": [{"utf8": "de 1,2 % selon l'INSEE en 2025."}],
        },
        {
            "tStartMs": 120000,
            "segs": [{"utf8": "La réforme des retraites porte l'âge légal à 64 ans."}],
        },
    ],
}


def _make_citation(
    cid: str,
    tier: EvidenceTier = EvidenceTier.TIER_2,
    *,
    stance: str = "supporting",
) -> Citation:
    """Create a valid verified Citation fixture."""
    return Citation(
        id=cid,
        title=f"Empirical Study {cid}",
        authors=["INSEE"],
        year=2025,
        venue_or_institution="INSEE" if tier <= EvidenceTier.TIER_2 else "OFCE",
        tier=tier,
        doi="10.1234/fe.2025.001" if tier == EvidenceTier.TIER_1 else None,
        url=f"https://www.insee.fr/fr/statistiques/{cid}",  # type: ignore[arg-type]
        verified_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        stance=stance,  # type: ignore[arg-type]
        orientation_disclosure=(
            BilingualText(fr="Institut indépendant", en="Independent think tank")
            if tier == EvidenceTier.TIER_4
            else None
        ),
    )


def _make_evaluation(
    score: float,
    consensus: ConsensusStrength,
    *,
    schools: list[SchoolOfThought] | None = None,
) -> ClaimEvaluation:
    """Create a valid ClaimEvaluation fixture."""
    return ClaimEvaluation(
        empirical_support_score=score,
        consensus_strength=consensus,
        synthesis=BilingualText(
            fr=f"Synthèse empirique : score de {score}\u202f%.",
            en=f"Empirical synthesis: score of {score}%.",
        ),
        steelman=BilingualText(
            fr="Interprétation charitable fondée sur les séries macroéconomiques.",
            en="Charitable interpretation grounded in macroeconomic series.",
        ),
        counter_evidence=BilingualText(
            fr="Limites méthodologiques relevées par la Cour des comptes.",
            en="Methodological caveats noted by the Cour des comptes.",
        ),
        schools_of_thought=schools or [],
        evaluated_at=datetime(2026, 12, 10, 9, 0, tzinfo=UTC),
    )


# ===========================================================================
# 1. Parliament / EU Voting Record Ingestion & Consistency Checks (D15)
# ===========================================================================


class TestParliamentIngestion:
    """Tests for `french_elections.ingestion.parliament`."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("pour", "for"),
            ("POUR", "for"),
            ("FOR", "for"),
            ("favorable", "for"),
            ("contre", "against"),
            ("AGAINST", "against"),
            ("défavorable", "against"),
            ("Abstention", "abstain"),
            ("ABSTENTION", "abstain"),
            ("absent", "absent"),
            ("DID_NOT_VOTE", "absent"),
            ("non-votant", "non_voting"),
            ("Ne prend pas part au vote", "non_voting"),
        ],
    )
    def test_normalize_vote_position(self, raw: str, expected: str) -> None:
        assert normalize_vote_position(raw) == expected

    def test_normalize_vote_position_rejects_unknown(self) -> None:
        with pytest.raises(ValueError, match="Unrecognized"):
            normalize_vote_position("indéterminé")

    def test_infer_policy_domain(self) -> None:
        assert (
            infer_policy_domain("Projet de loi relatif à la relance du nucléaire et du climat")
            == PolicyDomain.ENERGY_CLIMATE
        )
        assert (
            infer_policy_domain("Projet de loi de finances (PLF 2026) : dette publique")
            == PolicyDomain.BUDGET_DEBT
        )
        assert (
            infer_policy_domain("Loi pour contrôler l'immigration et améliorer l'intégration")
            == PolicyDomain.IMMIGRATION
        )
        assert (
            infer_policy_domain("PLFSS 2026 : financement de l'hôpital et assurance maladie")
            == PolicyDomain.HEALTH
        )
        assert (
            infer_policy_domain("Résolution quelconque", explicit_domain="education")
            == PolicyDomain.EDUCATION
        )

    def test_infer_policy_domain_word_boundaries_prevent_substring_collisions(self) -> None:
        # Must NOT false-match "plf" inside "plfss"
        assert infer_policy_domain("PLFSS 2026") == PolicyDomain.HEALTH
        # Must NOT false-match "securite" ahead of "securite sociale"
        assert infer_policy_domain("Financement de la sécurité sociale") == PolicyDomain.HEALTH

        # Unrelated titles with embedded substrings ("eu", "eau", "arme", "isf") must fall back
        # cleanly to explicit `default` rather than misclassifying into unrelated domains!
        sentinel = PolicyDomain.EDUCATION
        assert (
            infer_policy_domain("Projet de loi relatif au milieu rural", default=sentinel)
            == sentinel
        )
        assert infer_policy_domain("Loi sur l'enjeu démographique", default=sentinel) == sentinel
        assert (
            infer_policy_domain("Réforme du bureau de l'Assemblée nationale", default=sentinel)
            == sentinel
        )
        assert infer_policy_domain("Loi sur les alarmes incendie", default=sentinel) == sentinel
        assert (
            infer_policy_domain(
                "Loi visant à améliorer la satisfaction des usagers", default=sentinel
            )
            == sentinel
        )

        # Positive whole-word matches still work as expected
        assert infer_policy_domain("Loi sur l'eau et les milieux aquatiques") == (
            PolicyDomain.ENERGY_CLIMATE
        )
        assert infer_policy_domain("Loi sur la détention d'armes") == PolicyDomain.SECURITY_JUSTICE
        assert infer_policy_domain("Rétablissement de l'ISF") == PolicyDomain.ECONOMY_TAX
        assert infer_policy_domain("Projet de loi de finances (PLF 2026)") == (
            PolicyDomain.BUDGET_DEBT
        )
        assert infer_policy_domain("Directive UE sur la défense") == PolicyDomain.EUROPE_FOREIGN

    def test_vote_record_rejects_bool_and_non_finite_bill_polarity(self) -> None:
        base_kwargs: dict[str, Any] = {
            "vote_id": "an-17-500",
            "chamber": "assemblee_nationale",
            "legislature_or_term": "17",
            "vote_date": date(2025, 11, 1),
            "bill_title": "Texte test",
            "domain": PolicyDomain.BUDGET_DEBT,
            "candidate_id": "candidate-x",
            "member_name": "Candidat X",
            "position": "for",
            "source_url": "https://datan.fr/votes/legislature-17/vote_500",
        }
        for bad_val in (math.nan, math.inf, -math.inf, 0.0):
            with pytest.raises(ValueError, match="bill_polarity"):
                VoteRecord(**base_kwargs, bill_polarity=bad_val)
        for bad_bool in (True, False):
            with pytest.raises(TypeError, match="bill_polarity"):
                VoteRecord(**base_kwargs, bill_polarity=bad_bool)

    def test_compare_program_vs_votes_neutral_stance_does_not_miscount_abstentions(self) -> None:
        v_for = VoteRecord(
            vote_id="an-17-701",
            chamber="assemblee_nationale",
            legislature_or_term="17",
            vote_date=date(2025, 10, 1),
            bill_title="Projet énergétique A",
            domain=PolicyDomain.ENERGY_CLIMATE,
            candidate_id="candidate-n",
            member_name="Candidat N",
            position="for",
            source_url="https://datan.fr/votes/legislature-17/vote_701",
        )
        v_against = VoteRecord(
            vote_id="an-17-702",
            chamber="assemblee_nationale",
            legislature_or_term="17",
            vote_date=date(2025, 10, 2),
            bill_title="Projet énergétique B",
            domain=PolicyDomain.ENERGY_CLIMATE,
            candidate_id="candidate-n",
            member_name="Candidat N",
            position="against",
            source_url="https://datan.fr/votes/legislature-17/vote_702",
        )
        report = compare_program_vs_votes(
            "candidate-n",
            [
                StatedStance(
                    domain=PolicyDomain.ENERGY_CLIMATE,
                    summary="Approche mixte pragmatique sans position tranchée",
                    expected_direction="neutral",
                )
            ],
            [v_for, v_against],
        )
        res = report["by_domain"]["energy_climate"]
        assert res.status == "nuanced"
        assert res.matched_vote_count == 2
        assert res.abstain_or_absent_count == 0
        assert res.abstain_or_absent_votes == ()
        assert len(res.neutral_context_votes) == 2
        assert res.alignment_ratio is None
        assert "2 vote(s) décisif(s)" in res.summary_fr
        assert "0 abstention(s)" in res.summary_fr
        assert "2 decisive vote(s)" in res.summary_en
        assert "0 abstention(s)" in res.summary_en
        assert is_valid_french_typography(res.summary_fr)

        with pytest.raises(ValueError, match="finite"):
            compare_program_vs_votes(
                "candidate-n",
                [
                    StatedStance(
                        domain=PolicyDomain.ENERGY_CLIMATE,
                        summary="NaN direction",
                        expected_direction=math.nan,
                    )
                ],
                [v_for],
            )

    @respx.mock
    def test_client_fetches_all_french_and_eu_sources_offline(self) -> None:
        # 1. Assemblée nationale / Datan
        respx.get(f"{DATAN_BASE_URL}/deputes/PA720614/votes").mock(
            return_value=httpx.Response(
                200,
                json={
                    "votes": [
                        {
                            "voteNumero": "1420",
                            "legislature": "16",
                            "dateScrutin": "2023-05-16",
                            "titre": "Accélération des procédures liées au nouveau nucléaire",
                            "position": "pour",
                            "depute": "Marine Le Pen",
                            "groupe": "RN",
                            "theme": "énergie, nucléaire",
                            "scrutinUrl": "https://datan.fr/votes/legislature-16/vote_1420",
                        }
                    ]
                },
            )
        )

        # 2. NosDéputés
        respx.get(f"{NOSDEPUTES_BASE_URL}/marine-le-pen/votes/json").mock(
            return_value=httpx.Response(
                200,
                json={
                    "votes": [
                        {
                            "vote": {
                                "position": "contre",
                                "parlementaire_nom": "Marine Le Pen",
                                "parlementaire_groupe_acronyme": "RN",
                                "scrutin": {
                                    "numero": "2050",
                                    "date": "2024-01-18",
                                    "titre": "Loi de finances pour 2024 (PLF budget)",
                                    "url_institution": "https://www.assemblee-nationale.fr/dyn/16/scrutins/2050",
                                },
                            }
                        }
                    ]
                },
            )
        )

        # 3. Sénat open data
        respx.get(f"{SENAT_BASE_URL}/api/senateurs/sen-retailleau/votes.json").mock(
            return_value=httpx.Response(
                200,
                json={
                    "scrutins": [
                        {
                            "numero": "88",
                            "session": "2023-2024",
                            "date_scrutin": "2023-12-19",
                            "intitule": "Projet de loi immigration et asile",
                            "vote": "Pour",
                            "senateur": "Bruno Retailleau",
                            "groupe": "LR",
                            "url_scrutin": "https://www.senat.fr/scrutin-public/2023/scr2023-88.html",
                        },
                        {
                            "numero": "112",
                            "session": "2023-2024",
                            "date_scrutin": "2024-03-14",
                            "intitule": "Budget rectificatif finances publiques",
                            "vote": "Ne prend pas part au vote",
                            "senateur": "Bruno Retailleau",
                            "groupe": "LR",
                        },
                    ]
                },
            )
        )

        # 4. European Parliament (howtheyvote.eu)
        respx.get(f"{HOWTHEYVOTE_BASE_URL}/members/197533/votes").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "position": "AGAINST",
                            "member": {
                                "first_name": "Jordan",
                                "last_name": "Bardella",
                                "group": {"code": "PfE"},
                            },
                            "vote": {
                                "id": "169001",
                                "timestamp": "2024-07-18T11:30:00Z",
                                "display_title": (
                                "EU Green Deal climate emissions reduction directive"
                            ),
                                "term": "EP10",
                            },
                        }
                    ]
                },
            )
        )

        # 5. European Parliament Open Data API v2
        respx.get(f"{EP_API_V2_BASE_URL}/meps/197533/votes").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "https://data.europarl.europa.eu/eli/dl/event/MTG-PL-2025-02-12",
                            "identifier": "MTG-PL-2025-02-12",
                            "activity_date": "2025-02-12",
                            "activity_label": {
                                "fr": "Soutien européen à la défense de l'Ukraine",
                                "en": "European support for Ukraine defense",
                            },
                            "vote_position": "ABSTENTION",
                            "mep_name": "Jordan Bardella",
                            "political_group": "PfE",
                            "parliamentary_term": "EP10",
                        }
                    ]
                },
            )
        )

        with ParliamentaryVoteClient() as client:
            datan_votes = client.fetch_datan_votes(
                "PA720614", candidate_id="marine-le-pen", legislature="16"
            )
            nosdep_votes = client.fetch_nosdeputes_votes(
                "marine-le-pen", candidate_id="marine-le-pen", legislature="16"
            )
            senat_votes = client.fetch_senat_votes(
                "sen-retailleau", candidate_id="bruno-retailleau", session="2023-2024"
            )
            htv_votes = client.fetch_howtheyvote_votes(
                197533, candidate_id="jordan-bardella", term="EP10"
            )
            ep_v2_votes = client.fetch_ep_api_v2_votes(
                197533, candidate_id="jordan-bardella", term="EP10"
            )

        assert len(datan_votes) == 1
        assert datan_votes[0].chamber == "assemblee_nationale"
        assert datan_votes[0].position == "for"
        assert datan_votes[0].domain == PolicyDomain.ENERGY_CLIMATE
        assert datan_votes[0].vote_date == date(2023, 5, 16)

        assert len(nosdep_votes) == 1
        assert nosdep_votes[0].position == "against"
        assert nosdep_votes[0].domain == PolicyDomain.BUDGET_DEBT

        assert len(senat_votes) == 2
        assert senat_votes[0].chamber == "senat"
        assert senat_votes[0].domain == PolicyDomain.IMMIGRATION
        assert senat_votes[1].position == "non_voting"

        assert len(htv_votes) == 1
        assert htv_votes[0].chamber == "european_parliament"
        assert htv_votes[0].position == "against"
        assert htv_votes[0].domain == PolicyDomain.ENERGY_CLIMATE
        assert htv_votes[0].group_or_party == "PfE"

        assert len(ep_v2_votes) == 1
        assert ep_v2_votes[0].chamber == "european_parliament"
        assert ep_v2_votes[0].position == "abstain"
        assert ep_v2_votes[0].domain == PolicyDomain.EUROPE_FOREIGN

    def test_compare_program_vs_votes_all_consistency_states(self) -> None:
        votes = [
            # Energy: aligned (2 FOR votes matching expected "for")
            VoteRecord(
                vote_id="an-16-1420",
                chamber="assemblee_nationale",
                legislature_or_term="16",
                vote_date=date(2023, 5, 16),
                bill_title="Relance du nucléaire civil",
                domain=PolicyDomain.ENERGY_CLIMATE,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="for",
                source_url="https://datan.fr/votes/legislature-16/vote_1420",
                topic_tags=("nucleaire",),
            ),
            VoteRecord(
                vote_id="an-16-1501",
                chamber="assemblee_nationale",
                legislature_or_term="16",
                vote_date=date(2023, 6, 20),
                bill_title="Motion de rejet contre le nucléaire (polarité inversée)",
                domain=PolicyDomain.ENERGY_CLIMATE,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="against",
                bill_polarity=-1.0,  # Voting AGAINST rejection aligns with pro-nuclear stance
                source_url="https://datan.fr/votes/legislature-16/vote_1501",
                topic_tags=("nucleaire",),
            ),
            # Budget: contradicted (stated "for" fiscal restraint, voted AGAINST)
            VoteRecord(
                vote_id="an-17-205",
                chamber="assemblee_nationale",
                legislature_or_term="17",
                vote_date=date(2025, 11, 14),
                bill_title="Amendement de réduction du déficit structurel",
                domain=PolicyDomain.BUDGET_DEBT,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="against",
                source_url="https://datan.fr/votes/legislature-17/vote_205",
            ),
            # Europe: nuanced (1 aligned + 1 contradicted + 1 abstain)
            VoteRecord(
                vote_id="ep-htv-901",
                chamber="european_parliament",
                legislature_or_term="EP10",
                vote_date=date(2025, 3, 12),
                bill_title="Fonds européen de défense",
                domain=PolicyDomain.EUROPE_FOREIGN,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="for",
                source_url="https://howtheyvote.eu/votes/901",
            ),
            VoteRecord(
                vote_id="ep-htv-902",
                chamber="european_parliament",
                legislature_or_term="EP10",
                vote_date=date(2025, 5, 8),
                bill_title="Financement commun de la défense européenne",
                domain=PolicyDomain.EUROPE_FOREIGN,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="against",
                source_url="https://howtheyvote.eu/votes/902",
            ),
            VoteRecord(
                vote_id="ep-htv-903",
                chamber="european_parliament",
                legislature_or_term="EP10",
                vote_date=date(2025, 6, 4),
                bill_title="Résolution défense UE",
                domain=PolicyDomain.EUROPE_FOREIGN,
                candidate_id="candidate-a",
                member_name="Candidat A",
                position="abstain",
                source_url="https://howtheyvote.eu/votes/903",
            ),
            # Another candidate's vote in education — MUST be ignored for candidate-a!
            VoteRecord(
                vote_id="an-17-999",
                chamber="assemblee_nationale",
                legislature_or_term="17",
                vote_date=date(2025, 9, 10),
                bill_title="Réforme de l'école",
                domain=PolicyDomain.EDUCATION,
                candidate_id="other-candidate",
                member_name="Autre Candidat",
                position="for",
                source_url="https://datan.fr/votes/legislature-17/vote_999",
            ),
        ]

        stances = [
            StatedStance(
                domain=PolicyDomain.ENERGY_CLIMATE,
                summary="Développer le parc nucléaire français",
                expected_direction="for",
                topic_tags=("nucleaire",),
            ),
            StatedStance(
                domain=PolicyDomain.BUDGET_DEBT,
                summary="Réduire rapidement le déficit structurel",
                expected_direction="for",
            ),
            StatedStance(
                domain=PolicyDomain.EUROPE_FOREIGN,
                summary="Soutenir une défense européenne commune",
                expected_direction=1.0,
            ),
            StatedStance(
                domain=PolicyDomain.EDUCATION,
                summary="Doubler le nombre de professeurs",
                expected_direction="for",
            ),
        ]

        report = compare_program_vs_votes("candidate-a", stances, votes)

        assert report["candidate_id"] == "candidate-a"
        assert report["overall_status"] == "nuanced"
        assert report["total_domains_checked"] == 4
        assert report["total_votes_matched"] == 6
        assert report["status_counts"] == {
            "aligned": 1,
            "contradicted": 1,
            "nuanced": 1,
            "no_vote_record": 1,
        }

        assert report["by_domain"]["energy_climate"].status == "aligned"
        assert report["by_domain"]["energy_climate"].alignment_ratio == 1.0
        assert report["by_domain"]["budget_debt"].status == "contradicted"
        assert report["by_domain"]["budget_debt"].alignment_ratio == 0.0
        assert report["by_domain"]["europe_foreign"].status == "nuanced"
        assert report["by_domain"]["europe_foreign"].alignment_ratio == 0.5
        assert report["by_domain"]["education"].status == "no_vote_record"
        assert report["by_domain"]["education"].alignment_ratio is None

        discrepancy_ids = {c["vote_id"] for c in report["discrepancy_citations"]}
        assert discrepancy_ids == {"an-17-205", "ep-htv-902"}

        # French summaries must obey Imprimerie nationale typography!
        assert is_valid_french_typography(report["summary_fr"])
        for res in report["results"]:
            assert is_valid_french_typography(res.summary_fr)
            assert res.to_dict()["status"] == res.status

    def test_compare_program_vs_votes_domain_mapping_and_abstention_only(self) -> None:
        abstain_vote = VoteRecord(
            vote_id="senat-2024-2025-44",
            chamber="senat",
            legislature_or_term="2024-2025",
            vote_date=date(2025, 2, 3),
            bill_title="Financement des hôpitaux publics",
            domain=PolicyDomain.HEALTH,
            candidate_id="candidate-b",
            member_name="Candidat B",
            position="abstain",
            source_url="https://www.senat.fr/scrutin-public/2024/scr2024-44.html",
        )
        report = compare_program_vs_votes(
            "candidate-b",
            {
                "health": {
                    "summary": "Augmenter massivement le budget de l'hôpital public",
                    "direction": "for",
                }
            },
            [abstain_vote],
        )
        assert report["by_domain"]["health"].status == "nuanced"
        assert report["by_domain"]["health"].abstain_or_absent_count == 1
        assert report["by_domain"]["health"].alignment_ratio is None

    def test_compare_program_vs_votes_explicit_vote_ids_linkage(self) -> None:
        v1 = VoteRecord(
            vote_id="an-17-100",
            chamber="assemblee_nationale",
            legislature_or_term="17",
            vote_date=date(2025, 4, 10),
            bill_title="Projet de loi fiscalité du capital",
            domain=PolicyDomain.ECONOMY_TAX,
            candidate_id="candidate-c",
            member_name="Candidat C",
            position="against",
            source_url="https://datan.fr/votes/legislature-17/vote_100",
        )
        v2 = VoteRecord(
            vote_id="an-17-101",
            chamber="assemblee_nationale",
            legislature_or_term="17",
            vote_date=date(2025, 4, 11),
            bill_title="Autre texte économique non lié",
            domain=PolicyDomain.ECONOMY_TAX,
            candidate_id="candidate-c",
            member_name="Candidat C",
            position="for",
            source_url="https://datan.fr/votes/legislature-17/vote_101",
        )
        report = compare_program_vs_votes(
            "candidate-c",
            [
                StatedStance(
                    domain=PolicyDomain.ECONOMY_TAX,
                    summary="Rétablir un impôt sur la fortune financière",
                    expected_direction="for",
                    vote_ids=("an-17-100",),
                )
            ],
            [v1, v2],
        )
        assert report["total_votes_matched"] == 1
        assert report["by_domain"]["economy_tax"].status == "contradicted"
        assert [c["vote_id"] for c in report["discrepancy_citations"]] == ["an-17-100"]

    def test_parse_assemblee_scrutin_json_17e_legislature_schema(self) -> None:
        scrutin_payload = {
            "scrutin": {
                "uid": "VTANR5L17V412",
                "legislature": "17",
                "numero": "412",
                "dateScrutin": "2025-11-22",
                "titre": "Projet de loi de finances (PLF 2026) : équilibre budgétaire",
                "ventilationVotes": {
                    "organe": {
                        "groupes": {
                            "groupe": [
                                {
                                    "organeRef": "PO845401",
                                    "vote": {
                                        "decompteNominatif": {
                                            "contres": {
                                                "votant": [
                                                    {"acteurRef": "PA720614"},
                                                ]
                                            }
                                        }
                                    },
                                }
                            ]
                        }
                    }
                },
            }
        }
        record = parse_assemblee_scrutin_json(
            scrutin_payload,
            actor_pa_id="PA720614",
            candidate_id="marine-le-pen",
            member_name="Marine Le Pen",
        )
        assert record is not None
        assert record.vote_id == "an-17-412"
        assert record.chamber == "assemblee_nationale"
        assert record.position == "against"
        assert record.domain == PolicyDomain.BUDGET_DEBT
        assert record.group_or_party == "PO845401"

        assert (
            parse_assemblee_scrutin_json(
                scrutin_payload,
                actor_pa_id="PA999999",
                candidate_id="other-deputy",
            )
            is None
        )

    def test_parse_assemblee_scrutins_14e_bundle_and_singular_buckets(self) -> None:
        """14e Scrutins_XIV bundles wrap scrutins[] and use singular pour/contre keys."""
        l14_bundle: dict[str, Any] = {
            "scrutins": {
                "scrutin": [
                    {
                        "uid": "VTANR5L14V30",
                        "numero": "30",
                        "legislature": "14",
                        "dateScrutin": "2012-10-09",
                        "titre": (
                            "l'ensemble du projet de loi autorisant la ratification du "
                            "traité sur la stabilité, la coordination et la gouvernance "
                            "au sein de l'Union économique et monétaire (1re lecture)."
                        ),
                        "ventilationVotes": {
                            "organe": {
                                "groupes": {
                                    "groupe": [
                                        {
                                            "organeRef": "PO656006",
                                            "vote": {
                                                "decompteNominatif": {
                                                    "pour": {
                                                        "votant": {"acteurRef": "PA345619"},
                                                    }
                                                }
                                            },
                                        },
                                        {
                                            "organeRef": "PO645633",
                                            "vote": {
                                                "decompteNominatif": {
                                                    "contre": {
                                                        "votant": {"acteurRef": "PA1206"},
                                                    }
                                                }
                                            },
                                        },
                                    ]
                                }
                            }
                        },
                    },
                    {
                        "uid": "VTANR5L14V1109",
                        "numero": "1109",
                        "legislature": "14",
                        "dateScrutin": "2015-05-05",
                        "titre": (
                            "l'ensemble du projet de loi relatif au renseignement "
                            "(première lecture)"
                        ),
                        "ventilationVotes": {
                            "organe": {
                                "groupes": {
                                    "groupe": [
                                        {
                                            "organeRef": "PO656006",
                                            "vote": {
                                                "decompteNominatif": {
                                                    "contre": {
                                                        "votant": {"acteurRef": "PA345619"},
                                                    }
                                                }
                                            },
                                        }
                                    ]
                                }
                            }
                        },
                    },
                ]
            }
        }
        records = parse_assemblee_scrutins_payload(
            l14_bundle,
            actor_pa_id="PA345619",
            candidate_id="philippe",
            member_name="Édouard Philippe",
            organe_labels={"PO656006": "UMP"},
        )
        assert len(records) == 2
        assert records[0].vote_id == "an-14-30"
        assert records[0].position == "for"
        assert records[0].group_or_party == "UMP"
        assert records[0].domain == PolicyDomain.EUROPE_FOREIGN
        assert records[0].source_url == "https://www.assemblee-nationale.fr/dyn/14/scrutins/30"

        assert records[1].vote_id == "an-14-1109"
        assert records[1].position == "against"
        assert records[1].group_or_party == "UMP"
        assert records[1].domain == PolicyDomain.SECURITY_JUSTICE

    def test_parse_assemblee_scrutin_congres_guard_po0_and_voluntary_non_voters(self) -> None:
        """Congrès VTCGR ballots must not collide with an-16-1, and PO0 coerces to None."""
        congres_payload = {
            "scrutin": {
                "uid": "VTCGR5L16V1",
                "numero": "1",
                "legislature": "16",
                "dateScrutin": "2024-03-04",
                "titre": (
                    "le projet de loi constitutionnelle relatif à la liberté de recourir "
                    "à l'interruption volontaire de grossesse."
                ),
                "ventilationVotes": {
                    "organe": {
                        "groupes": {
                            "groupe": [
                                {
                                    "organeRef": "PO800520",
                                    "vote": {
                                        "decompteNominatif": {
                                            "pour": {"votant": {"acteurRef": "PA720614"}},
                                        }
                                    },
                                }
                            ]
                        }
                    }
                },
            }
        }
        assert (
            parse_assemblee_scrutin_json(
                congres_payload,
                actor_pa_id="PA720614",
                candidate_id="lepen",
            )
            is None
        )
        congres_rec = parse_assemblee_scrutin_json(
            congres_payload,
            actor_pa_id="PA720614",
            candidate_id="lepen",
            organe_labels={"PO800520": "RN"},
            include_congres=True,
        )
        assert congres_rec is not None
        assert congres_rec.vote_id == "congres-16-1"
        assert congres_rec.position == "for"
        assert congres_rec.group_or_party == "RN"

        po0_payload = {
            "scrutin": {
                "uid": "VTANR5L17V501",
                "numero": "501",
                "legislature": "17",
                "dateScrutin": "2024-12-02",
                "titre": "Amendement sur les maladies affectant les cultures végétales",
                "ventilationVotes": {
                    "organe": {
                        "groupes": {
                            "groupe": [
                                {
                                    "organeRef": "PO0",
                                    "vote": {
                                        "decompteNominatif": {
                                            "contres": {"votant": {"acteurRef": "PA722190"}},
                                            "nonVotantsVolontaires": {
                                                "votant": {"acteurRef": "PA720614"}
                                            },
                                        }
                                    },
                                }
                            ]
                        }
                    }
                },
            }
        }
        attal_rec = parse_assemblee_scrutin_json(
            po0_payload,
            actor_pa_id="PA722190",
            candidate_id="attal",
            member_name="Gabriel Attal",
        )
        assert attal_rec is not None
        assert attal_rec.position == "against"
        assert attal_rec.group_or_party is None

        non_voter_rec = parse_assemblee_scrutin_json(
            po0_payload,
            actor_pa_id="PA720614",
            candidate_id="lepen",
        )
        assert non_voter_rec is not None
        assert non_voter_rec.position == "non_voting"

    def test_infer_policy_domain_an_live_title_regressions(self) -> None:
        assert (
            infer_policy_domain(
                "l'ensemble de la proposition de loi visant à reconnaître une présomption "
                "de légitime défense pour les forces de l'ordre"
            )
            == PolicyDomain.SECURITY_JUSTICE
        )
        assert (
            infer_policy_domain("l'ensemble du projet de loi relatif au renseignement")
            == PolicyDomain.SECURITY_JUSTICE
        )
        assert (
            infer_policy_domain(
                "l'ensemble de la proposition de loi relative au droit à l'aide à mourir"
            )
            == PolicyDomain.HEALTH
        )
        assert (
            infer_policy_domain(
                "l'ensemble de la proposition de loi relative à la lutte contre "
                "l'antisémitisme dans l'enseignement supérieur"
            )
            == PolicyDomain.EDUCATION
        )
        assert (
            infer_policy_domain(
                "l'ensemble du projet de loi spéciale prévue par l'article 45 de la loi "
                "organique relative aux lois de finances"
            )
            == PolicyDomain.BUDGET_DEBT
        )

    def test_build_senat_scrutin_url_and_fallback_format(self) -> None:
        assert (
            build_senat_scrutin_url("2023-2024", "109")
            == "https://www.senat.fr/scrutin-public/2023/scr2023-109.html"
        )
        assert (
            build_senat_scrutin_url("2026-2027", "260")
            == "https://www.senat.fr/scrutin-public/2026/scr2026-260.html"
        )
        parsed = parse_senat_votes(
            {
                "scrutins": [
                    {
                        "numero": "112",
                        "session": "2023-2024",
                        "date_scrutin": "2024-03-14",
                        "intitule": "Budget rectificatif finances publiques",
                        "vote": "Pour",
                        "senateur": "Bruno Retailleau",
                    }
                ]
            },
            candidate_id="retailleau",
        )
        assert len(parsed) == 1
        assert parsed[0].source_url == "https://www.senat.fr/scrutin-public/2023/scr2023-112.html"

    @respx.mock
    def test_parse_and_fetch_senat_scrutin_html_filters_ministerial_leave(self) -> None:
        senat_html = """<!DOCTYPE html>
<html lang="fr">
<body><main>
  <header class="page-header">
    <h1 class="page-title">Scrutin n&deg;109 - s&eacute;ance du 19 d&eacute;cembre 2023</h1>
    <p class="page-lead">
      sur l'ensemble du texte &eacute;labor&eacute; par la commission mixte paritaire
      sur le projet de loi pour contr&ocirc;ler l'immigration, am&eacute;liorer l'int&eacute;gration
    </p>
  </header>
  <section class="section">
    <h2>Analyse par groupes politiques</h2>
    <div class="accordion">
      <div class="accordion-item">
        <h3>Groupe Les R&eacute;publicains&nbsp;: 132</h3>
        <div><p>Pour : M. Bruno Retailleau.</p></div>
      </div>
      <div class="accordion-item">
        <h3>Groupe Socialiste, &Eacute;cologiste et R&eacute;publicain&nbsp;: 64</h3>
        <div><p>Contre : M. Patrick Kanner.</p></div>
      </div>
    </div>
  </section>
  <section class="section">
    <h2>Analyse d&eacute;taill&eacute;e</h2>
    <div class="accordion">
      <div class="accordion-item">
        <h3><button>Ont vot&eacute; pour</button></h3>
        <ul>
          <li><a href="/senateur/retailleau_bruno04033b.html">
            <span>Bruno Retailleau</span></a></li>
        </ul>
      </div>
      <div class="accordion-item">
        <h3><button>Ont vot&eacute; contre</button></h3>
        <ul>
          <li><a href="/senateur/kanner_patrick14155r.html">
            <span>Patrick Kanner</span></a></li>
        </ul>
      </div>
      <div class="accordion-item">
        <h3><button>Abstentions</button></h3>
        <ul>
          <li><a href="/senateur/carrere_maryse17065v.html">
            <span>Maryse Carr&egrave;re</span></a></li>
        </ul>
      </div>
      <div class="accordion-item">
        <h3><button>N'ont pas pris part au vote</button></h3>
        <ul>
          <li><a href="/senateur/larcher_gerard86034e.html">
            <span>G&eacute;rard Larcher</span></a></li>
        </ul>
        <p>
          Ne peut prendre part au vote en application de l'article L.O.153
          du code &eacute;lectoral - membre du Gouvernement&nbsp;:
        </p>
        <ul>
          <li><a href="/senateur/ministre_exemple00001a.html">
            <span>Exemple Ministre</span></a></li>
        </ul>
      </div>
    </div>
  </section>
</main></body></html>"""

        rec_for = parse_senat_scrutin_html(
            senat_html,
            senator_slug="retailleau_bruno04033b",
            candidate_id="retailleau",
        )
        assert rec_for is not None
        assert rec_for.vote_id == "senat-2023-2024-109"
        assert rec_for.vote_date == date(2023, 12, 19)
        assert rec_for.position == "for"
        assert rec_for.domain == PolicyDomain.IMMIGRATION
        assert rec_for.group_or_party == "Groupe Les Républicains"
        assert rec_for.source_url == "https://www.senat.fr/scrutin-public/2023/scr2023-109.html"

        rec_against = parse_senat_scrutin_html(
            senat_html, senator_slug="kanner_patrick14155r", candidate_id="kanner"
        )
        assert rec_against is not None
        assert rec_against.position == "against"
        assert rec_against.group_or_party == "Groupe Socialiste, Écologiste et Républicain"

        rec_abstain = parse_senat_scrutin_html(
            senat_html, senator_slug="carrere_maryse17065v", candidate_id="carrere"
        )
        assert rec_abstain is not None
        assert rec_abstain.position == "abstain"

        rec_nv = parse_senat_scrutin_html(
            senat_html, senator_slug="larcher_gerard86034e", candidate_id="larcher"
        )
        assert rec_nv is not None
        assert rec_nv.position == "non_voting"

        # Ministerial leave (L.O.153) excluded by default, opt-in when flag is False
        assert (
            parse_senat_scrutin_html(
                senat_html, senator_slug="ministre_exemple00001a", candidate_id="ministre"
            )
            is None
        )
        rec_minister = parse_senat_scrutin_html(
            senat_html,
            senator_slug="ministre_exemple00001a",
            candidate_id="ministre",
            exclude_constitutional_incompatibility=False,
        )
        assert rec_minister is not None
        assert rec_minister.position == "non_voting"
        assert (
            parse_senat_scrutin_html(
                senat_html, senator_slug="inexistant_00000x", candidate_id="none"
            )
            is None
        )

        # Client fetch_senat_scrutin_html offline via respx
        respx.get("https://www.senat.fr/scrutin-public/2023/scr2023-109.html").mock(
            return_value=httpx.Response(200, text=senat_html)
        )
        with ParliamentaryVoteClient() as client:
            fetched = client.fetch_senat_scrutin_html(
                "2023-2024",
                109,
                senator_slug="retailleau_bruno04033b",
                candidate_id="retailleau",
            )
        assert fetched is not None
        assert fetched.vote_id == "senat-2023-2024-109"
        assert fetched.position == "for"

    def test_parse_howtheyvote_votes_handles_live_dict_lists_and_ep9_inference(self) -> None:
        live_payload: dict[str, Any] = {
            "results": [
                {
                    "id": "201618",
                    "timestamp": "2026-12-16T12:14:17",
                    "display_title": "Dock dues scheme in the French outermost regions",
                    "description": "Proposition de la Commission au Conseil",
                    "reference": "A10-0325/2026",
                    "geo_areas": [{"code": "FRA", "label": "France"}],
                    "oeil_subjects": [{"code": "2.70.02", "label": "Indirect taxation, VAT"}],
                    "topics": [{"code": "taxation", "label": "Taxation"}],
                    "position": "DID_NOT_VOTE",
                },
                {
                    "id": "164499",
                    "timestamp": "2024-02-27T12:28:30",
                    "display_title": "Nature restoration",
                    "description": "Accord provisoire - Am 137",
                    "reference": "A9-0220/2023",
                    "geo_areas": [{"code": "EUR", "label": "European Union"}],
                    "topics": [
                        {"code": "climate-and-environment", "label": "Climate and environment"}
                    ],
                    "position": "FOR",
                },
            ]
        }
        records = parse_howtheyvote_votes(
            live_payload,
            candidate_id="glucksmann",
            member_name="Raphaël Glucksmann",
        )
        assert len(records) == 2
        assert records[0].vote_id == "ep-htv-201618"
        assert records[0].legislature_or_term == "EP10"
        assert records[0].position == "absent"
        assert records[0].domain == PolicyDomain.ECONOMY_TAX

        assert records[1].vote_id == "ep-htv-164499"
        assert records[1].legislature_or_term == "EP9"
        assert records[1].position == "for"
        assert records[1].domain == PolicyDomain.ENERGY_CLIMATE

    def test_parse_howtheyvote_bulk_csv_extracts_target_mep(self) -> None:
        votes_csv = (
            "id,timestamp,display_title,reference,description,is_main,procedure_title\n"
            "164499,2024-02-27 12:28:30,Nature restoration,A9-0220/2023,"
            "Accord provisoire - Am 137,True,Nature restoration climate\n"
            "181587,2025-11-25 12:29:35,European Defence Industry Programme (EDIP),"
            "A10-0084/2025,Accord provisoire - Am 2,True,European Defence Industry\n"
        )
        member_votes_csv = (
            "vote_id,member_id,position,group_code,group_short_label\n"
            "164499,131580,AGAINST,ID,ID\n"
            "164499,197694,FOR,SD,S&D\n"
            "181587,131580,AGAINST,PFE,PfE\n"
            "181587,197694,FOR,SD,S&D\n"
        )
        records = parse_howtheyvote_bulk_csv(
            votes_csv,
            member_votes_csv,
            mep_id=197694,
            candidate_id="glucksmann",
            member_name="Raphaël Glucksmann",
            main_only=True,
        )
        assert len(records) == 2
        assert [r.vote_id for r in records] == ["ep-htv-164499", "ep-htv-181587"]
        assert [r.legislature_or_term for r in records] == ["EP9", "EP10"]
        assert all(r.group_or_party == "S&D" for r in records)
        assert records[0].domain == PolicyDomain.ENERGY_CLIMATE
        assert records[1].domain == PolicyDomain.EUROPE_FOREIGN

    @respx.mock
    def test_ep_api_v2_meeting_decisions_and_ep8_rcv_xml_disambiguation(self) -> None:
        decisions_payload: dict[str, Any] = {
            "data": [
                {
                    "id": "eli/dl/event/MTG-PL-2025-03-12-DEC-172284",
                    "activity_date": "2025-03-12",
                    "activity_id": "MTG-PL-2025-03-12-DEC-172284",
                    "activity_label": {"fr": "§ 35"},
                    "decision_method": "def/ep-decision-methods/VOTE_HAND",
                },
                {
                    "id": "eli/dl/event/MTG-PL-2025-03-12-DEC-172648",
                    "activity_date": "2025-03-12",
                    "activity_id": "MTG-PL-2025-03-12-DEC-172648",
                    "activity_label": {"fr": "RC-B10-0156/2025 - Am 29"},
                    "headingLabel": {"fr": "Défense européenne et soutien à l'Ukraine"},
                    "decision_method": "def/ep-decision-methods/VOTE_ELECTRONIC_ROLLCALL",
                    "had_voter_favor": ["person/197694", "person/257117"],
                    "had_voter_against": ["person/131580"],
                    "had_voter_abstention": ["person/257133"],
                },
            ]
        }
        direct = parse_ep_api_v2_votes(
            decisions_payload,
            candidate_id="glucksmann",
            member_name="Raphaël Glucksmann",
            mep_id=197694,
        )
        assert len(direct) == 1
        assert direct[0].vote_id == "ep-v2-MTG-PL-2025-03-12-DEC-172648"
        assert direct[0].position == "for"
        assert direct[0].domain == PolicyDomain.EUROPE_FOREIGN

        respx.get(f"{EP_API_V2_BASE_URL}/meetings/MTG-PL-2025-03-12/decisions").mock(
            return_value=httpx.Response(200, json=decisions_payload)
        )
        with ParliamentaryVoteClient() as client:
            via_client = client.fetch_ep_api_v2_meeting_decisions(
                "MTG-PL-2025-03-12",
                mep_id=197694,
                candidate_id="glucksmann",
                member_name="Raphaël Glucksmann",
            )
        assert len(via_client) == 1
        assert via_client[0].position == "for"

        ep8_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<PV.RollCallVoteResults Sitting.Date="2017-02-15" EP.Reference="PV-8-2017-02-15-RCV">'
            '<RollCallVote.Result Identifier="77143" Date="2017-02-15 12:14:57">'
            "<RollCallVote.Description.Text>"
            "A8-0009/2017 - Approbation CETA UE-Canada"
            "</RollCallVote.Description.Text>"
            "<Result.For>"
            '<Result.PoliticalGroup.List Identifier="PPE">'
            '<PoliticalGroup.Member.Name MepId="4501">Alliot-Marie</PoliticalGroup.Member.Name>'
            "</Result.PoliticalGroup.List></Result.For>"
            "<Result.Against>"
            '<Result.PoliticalGroup.List Identifier="ENF">'
            '<PoliticalGroup.Member.Name MepId="5332">Le Pen Marine</PoliticalGroup.Member.Name>'
            "</Result.PoliticalGroup.List>"
            '<Result.PoliticalGroup.List Identifier="GUE/NGL">'
            '<PoliticalGroup.Member.Name MepId="5916">Mélenchon</PoliticalGroup.Member.Name>'
            "</Result.PoliticalGroup.List>"
            '<Result.PoliticalGroup.List Identifier="NI">'
            '<PoliticalGroup.Member.Name MepId="1529">Le Pen Jean-Marie'
            "</PoliticalGroup.Member.Name>"
            "</Result.PoliticalGroup.List></Result.Against>"
            "</RollCallVote.Result></PV.RollCallVoteResults>"
        )
        mlp_recs = parse_ep_rcv_xml(
            ep8_xml,
            candidate_id="lepen",
            member_name="Marine Le Pen",
            mep_xml_id="5332",
        )
        assert len(mlp_recs) == 1
        assert mlp_recs[0].vote_id == "ep-ep8-77143"
        assert mlp_recs[0].position == "against"
        assert mlp_recs[0].group_or_party == "ENF"
        assert mlp_recs[0].source_url.endswith("PV-8-2017-02-15-RCV-FNL_fr.xhtml")

        jlm_recs = parse_ep_rcv_xml(
            ep8_xml,
            candidate_id="melenchon",
            member_name="Jean-Luc Mélenchon",
            mep_xml_id="5916",
        )
        assert len(jlm_recs) == 1
        assert jlm_recs[0].position == "against"
        assert jlm_recs[0].group_or_party == "GUE/NGL"


# ===========================================================================
# 2. YouTube Multimodal Prompting & Deterministic yt-dlp Verification (D37)
# ===========================================================================


class TestYouTubeIngestion:
    """Tests for `french_elections.ingestion.youtube`."""

    @pytest.mark.parametrize(
        ("url", "expected_id"),
        [
            ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://m.youtube.com/watch?v=AbCdEfGhI_1&t=125s&list=PL123", "AbCdEfGhI_1"),
            ("https://youtu.be/XyZ-0123456?t=42", "XyZ-0123456"),
            ("https://www.youtube.com/live/LiveDeb_202?feature=share", "LiveDeb_202"),
            ("https://www.youtube.com/shorts/ShortVid-99", "ShortVid-99"),
            ("https://www.youtube-nocookie.com/embed/NoCookie_12?start=30", "NoCookie_12"),
            ("youtu.be/NoScheme_12", "NoScheme_12"),
        ],
    )
    def test_extract_youtube_video_id_all_variants(self, url: str, expected_id: str) -> None:
        assert extract_youtube_video_id(url) == expected_id

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "https://vimeo.com/12345678901",
            "https://youtube.com.evil.org/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/watch?v=too_short",
            "https://www.youtube.com/channel/UC1234567890",
            "ftp://www.youtube.com/watch?v=dQw4w9WgXcQ",
        ],
    )
    def test_extract_youtube_video_id_rejects_invalid(self, bad_url: str) -> None:
        with pytest.raises(ValueError):
            extract_youtube_video_id(bad_url)

    def test_timestamped_and_nocookie_url_formatting(self) -> None:
        vid = "Debate2027_"
        assert (
            build_timestamped_youtube_url(vid, 124.9)
            == "https://www.youtube.com/watch?v=Debate2027_&t=124s"
        )
        assert (
            build_nocookie_embed_url(f"https://youtu.be/{vid}", 124.9)
            == "https://www.youtube-nocookie.com/embed/Debate2027_?start=124"
        )
        assert (
            build_nocookie_embed_url(vid, 0)
            == "https://www.youtube-nocookie.com/embed/Debate2027_?start=0"
        )

    def test_curated_channel_roster(self) -> None:
        for channel in YOUTUBE_CURATED_CHANNELS:
            assert is_channel_in_curated_roster(channel) is True

        assert canonicalize_curated_channel("@FranceInter") == "France Inter"
        assert canonicalize_curated_channel("@francetv") == "France 2"
        assert canonicalize_curated_channel("@franceinfo") == "France 2"
        assert canonicalize_curated_channel("@lcpassembleenationale") == "LCP"
        assert canonicalize_curated_channel("Public Senat") == "Public Sénat"
        assert canonicalize_curated_channel("HugoDécrypte - Actus du jour") == "HugoDécrypte"
        assert canonicalize_curated_channel("@hugodecryptegrandsformats") == "HugoDécrypte"
        assert canonicalize_curated_channel("TF1 INFO") == "TF1"
        assert canonicalize_curated_channel("LCP - Assemblée nationale") == "LCP"
        assert canonicalize_curated_channel("@CNEWSofficiel") == "CNEWS"
        assert canonicalize_curated_channel("@lemondefr") == "Le Monde"

        # Critical handle-collision trap verified in source-scout #18: `@CNEWS` is Taiwanese!
        assert is_channel_in_curated_roster("@CNEWS") is False
        assert is_channel_in_curated_roster("Fake France 2 Fanclub") is False
        assert is_channel_in_curated_roster("Chaîne Partisane Inconnue") is False
        assert (
            is_channel_in_curated_roster("ARTE", extra_channels=("ARTE",)) is True
        )

    def test_build_gemini_youtube_extraction_prompt(self) -> None:
        spec = build_gemini_youtube_extraction_prompt(
            video_url="https://youtu.be/Debate2027_?t=10",
            channel_name="Public Senat",
            expected_speakers=["Édouard Philippe", "Marine Le Pen"],
            video_date=date(2026, 11, 20),
        )
        assert spec["video_id"] == "Debate2027_"
        assert spec["channel_name"] == "Public Sénat"
        assert spec["is_curated_channel"] is True
        assert spec["video_date"] == "2026-11-20"
        assert "Édouard Philippe" in spec["user_prompt"]
        assert "yt-dlp" in spec["system_instruction"]
        assert check_french_typography(spec["system_instruction"]) == []
        assert check_french_typography(spec["user_prompt"]) == []

        schema = spec["response_json_schema"]
        item_props = schema["properties"]["extracted_claims"]["items"]["properties"]
        assert item_props["domain"]["enum"] == list(CORE_DOMAINS)
        assert item_props["claim_type"]["enum"] == [ct.value for ct in ClaimType]

    def test_parse_vtt_segments_with_rolling_dedup_and_tags(self) -> None:
        segments = parse_vtt_segments(SYNTHETIC_FRENCH_VTT)
        # Cue 4 is an exact 10ms transition duplicate of cue 3 -> skipped!
        assert len(segments) == 5
        assert segments[0].start_sec == 12.0
        assert "France 2" in segments[0].text
        # Cue 2 strips karaoke tags <00:...><c>
        assert segments[1].start_sec == 100.2
        assert (
            segments[1].text
            == "Nous devons ramener le déficit public sous la barre des 3 % du PIB"
        )
        # Cue 3 deduplicates repeated first line from cue 2 and decodes &apos;
        assert segments[2].start_sec == 104.81
        assert segments[2].text == "d'ici 2029 sans augmenter les impôts des ménages."

    def test_parse_json3_segments(self) -> None:
        segments = parse_json3_segments(json.dumps(SYNTHETIC_FRENCH_JSON3))
        assert len(segments) == 3
        assert segments[0].start_sec == 62.5
        assert segments[0].end_sec == 66.7
        assert segments[0].text == "Le pouvoir d'achat des Français a progressé"
        assert segments[1].start_sec == 66.7
        assert segments[2].start_sec == 120.0
        assert segments[2].end_sec == 122.0  # inferred fallback duration

        with pytest.raises(ValueError, match="Invalid json3"):
            parse_json3_segments("{not valid json")

    @respx.mock
    def test_fetch_ytdlp_captions_offline_manual_and_auto_fallback(self) -> None:
        json3_url = "https://captions.example.test/fr.json3"
        vtt_url = "https://captions.example.test/fr-auto.vtt"

        respx.get(json3_url).mock(return_value=httpx.Response(200, json=SYNTHETIC_FRENCH_JSON3))
        respx.get(vtt_url).mock(return_value=httpx.Response(200, text=SYNTHETIC_FRENCH_VTT))

        class _FakeYDL:
            def __init__(self, info: dict[str, Any]) -> None:
                self._info = info

            def __enter__(self) -> _FakeYDL:
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
                assert download is False
                return self._info

        # Case 1: Human JSON3 subtitles preferred over auto captions
        manual_info = {
            "subtitles": {"fr": [{"ext": "json3", "url": json3_url}]},
            "automatic_captions": {"fr": [{"ext": "vtt", "url": vtt_url}]},
        }
        manual_segs = fetch_ytdlp_captions(
            "https://www.youtube.com/watch?v=Debate2027_",
            lang="fr",
            ydl_factory=lambda opts: _FakeYDL(manual_info),
        )
        assert len(manual_segs) == 3
        assert manual_segs[0].start_sec == 62.5

        # Case 2: Fallback to auto VTT when manual captions absent (`fr-orig` preferred)
        fr_orig_url = "https://captions.example.test/fr-orig.vtt"
        respx.get(fr_orig_url).mock(return_value=httpx.Response(200, text=SYNTHETIC_FRENCH_VTT))
        auto_only_info = {
            "subtitles": {},
            "automatic_captions": {
                "fr": [{"ext": "vtt", "url": vtt_url}],
                "fr-orig": [{"ext": "vtt", "url": fr_orig_url}],
            },
        }
        auto_segs = fetch_ytdlp_captions(
            "https://www.youtube.com/watch?v=Debate2027_",
            lang="fr",
            ydl_factory=lambda opts: _FakeYDL(auto_only_info),
        )
        assert len(auto_segs) == 5
        assert auto_segs[1].start_sec == 100.2
        assert respx.calls.last.request.url == fr_orig_url

        # Case 3: Missing language or auto disabled raises CaptionNotFoundError
        with pytest.raises(CaptionNotFoundError):
            fetch_ytdlp_captions(
                "https://www.youtube.com/watch?v=Debate2027_",
                lang="fr",
                allow_auto_captions=False,
                ydl_factory=lambda opts: _FakeYDL(auto_only_info),
            )

    def test_verify_quote_against_transcript_exact_and_french_normalization(self) -> None:
        segments = parse_vtt_segments(SYNTHETIC_FRENCH_VTT)
        quote = (
            "«\u202fNous devons ramener le déficit public sous la barre des 3 pour cent du PIB "
            "d'ici 2029 sans augmenter les impôts des ménages.\u202f»"
        )
        result = verify_quote_against_transcript(
            quote_fr=quote,
            claimed_timestamp_sec=103.0,
            segments=segments,
            max_drift_sec=10.0,
            video_url="https://www.youtube.com/live/Debate2027_",
        )

        assert result.verified is True
        assert result.quote_matched is True
        assert result.within_drift_tolerance is True
        assert result.verified_timestamp_sec == 100.2
        assert result.drift_sec == pytest.approx(2.8, abs=0.01)
        assert result.signed_drift_sec == pytest.approx(-2.8, abs=0.01)
        assert result.similarity_score >= 0.95
        assert result.timestamped_url == "https://www.youtube.com/watch?v=Debate2027_&t=100s"
        assert (
            result.nocookie_embed_url
            == "https://www.youtube-nocookie.com/embed/Debate2027_?start=100"
        )
        assert result.failure_reason is None

    def test_verify_quote_detects_timestamp_drift_and_returns_corrected_urls(self) -> None:
        segments = parse_vtt_segments(SYNTHETIC_FRENCH_VTT)
        # Nuclear quote is spoken at t=255.0s (04:15), but Gemini hallucinated t=310.0s!
        result = verify_quote_against_transcript(
            quote_fr=(
                "L'énergie nucléaire représente près de 70 % de la production électrique française"
            ),
            claimed_timestamp_sec=310.0,
            segments=segments,
            max_drift_sec=10.0,
            video_id="Debate2027_",
        )

        assert result.verified is False
        assert result.quote_matched is True
        assert result.within_drift_tolerance is False
        assert result.failure_reason == "timestamp_drift_exceeded"
        assert result.verified_timestamp_sec == 255.0
        assert result.drift_sec == pytest.approx(55.0, abs=0.01)
        # Corrected URLs point to the TRUE verified timestamp (255s), not hallucinated 310s!
        assert result.timestamped_url == "https://www.youtube.com/watch?v=Debate2027_&t=255s"
        assert (
            result.nocookie_embed_url
            == "https://www.youtube-nocookie.com/embed/Debate2027_?start=255"
        )

    def test_verify_quote_disambiguates_repeated_phrase_by_timestamp(self) -> None:
        segments = parse_vtt_segments(SYNTHETIC_FRENCH_VTT)
        # Phrase appears at ~100.2s AND at 570.0s (09:30); claiming 572s must pick 570.0s!
        result = verify_quote_against_transcript(
            quote_fr=(
                "Nous devons ramener le déficit public sous la barre des 3 % du PIB d'ici 2029."
            ),
            claimed_timestamp_sec=572.0,
            segments=segments,
            max_drift_sec=10.0,
            video_id="Debate2027_",
        )
        assert result.verified is True
        assert result.verified_timestamp_sec == 570.0
        assert result.drift_sec == pytest.approx(2.0, abs=0.01)

    def test_verify_quote_without_video_id_returns_null_urls(self) -> None:
        segments = parse_json3_segments(SYNTHETIC_FRENCH_JSON3)
        result = verify_quote_against_transcript(
            quote_fr="Le pouvoir d'achat des Français a progressé de 1,2 % selon l'INSEE en 2025.",
            claimed_timestamp_sec=63.0,
            segments=segments,
            max_drift_sec=10.0,
        )
        assert result.verified is True
        assert result.verified_timestamp_sec == 62.5
        assert result.timestamped_url is None
        assert result.nocookie_embed_url is None

    def test_verify_quote_rejects_hallucinated_quote_and_empty_inputs(self) -> None:
        segments = parse_json3_segments(SYNTHETIC_FRENCH_JSON3)
        miss = verify_quote_against_transcript(
            quote_fr="La France a supprimé totalement sa dette publique dès 2024.",
            claimed_timestamp_sec=65.0,
            segments=segments,
            video_id="Debate2027_",
        )
        assert miss.verified is False
        assert miss.quote_matched is False
        assert miss.failure_reason == "quote_not_found"
        assert miss.timestamped_url is None
        assert miss.nocookie_embed_url is None

        empty_transcript = verify_quote_against_transcript(
            quote_fr="Une citation quelconque",
            claimed_timestamp_sec=10.0,
            segments=[],
        )
        assert empty_transcript.failure_reason == "empty_transcript"

        empty_quote = verify_quote_against_transcript(
            quote_fr="   ",
            claimed_timestamp_sec=10.0,
            segments=[TranscriptSegment(0.0, 5.0, "Bonjour")],
        )
        assert empty_quote.failure_reason == "empty_quote"

    def test_verify_quote_rejects_bool_non_finite_and_out_of_range_params(self) -> None:
        segs = [TranscriptSegment(0.0, 5.0, "Bonjour la France")]

        for bad_ts in (math.nan, math.inf, -math.inf, -1.0):
            with pytest.raises(ValueError, match="claimed_timestamp_sec"):
                verify_quote_against_transcript("Bonjour", bad_ts, segs)
        with pytest.raises(TypeError, match="claimed_timestamp_sec"):
            verify_quote_against_transcript("Bonjour", True, segs)

        for bad_drift in (math.nan, math.inf, -math.inf, -0.5):
            with pytest.raises(ValueError, match="max_drift_sec"):
                verify_quote_against_transcript("Bonjour", 1.0, segs, max_drift_sec=bad_drift)
        with pytest.raises(TypeError, match="max_drift_sec"):
            verify_quote_against_transcript("Bonjour", 1.0, segs, max_drift_sec=False)

        for bad_sim in (math.nan, math.inf, -0.1, 1.5):
            with pytest.raises(ValueError, match="min_similarity"):
                verify_quote_against_transcript("Bonjour", 1.0, segs, min_similarity=bad_sim)
        with pytest.raises(TypeError, match="min_similarity"):
            verify_quote_against_transcript("Bonjour", 1.0, segs, min_similarity=True)

    def test_normalize_french_for_matching_handles_ligatures_and_percent(self) -> None:
        assert normalize_french_for_matching("Cœur : 5,2 % !") == "coeur 5 2 pourcent"
        assert normalize_french_for_matching("coeur 5 2 pour cent") == "coeur 5 2 pourcent"


# ===========================================================================
# 3. Manifesto Ingestion, Pre-Manifesto Tagging & Claim Versioning (D15, D16)
# ===========================================================================


class TestManifestosIngestion:
    """Tests for `french_elections.ingestion.manifestos`."""

    def test_pre_manifesto_vs_official_2027_classification_and_tagging(self) -> None:
        # 2022-2026 default -> party_platform (pre-manifesto context)
        tag_2024 = tag_pre_manifesto_context(
            date(2024, 6, 15),
            document_title="Projet législatif 2024",
        )
        assert tag_2024.source_type == ClaimSourceType.PARTY_PLATFORM
        assert tag_2024.is_pre_manifesto is True
        assert tag_2024.context_period == "pre_manifesto_2022_2026"
        assert is_valid_french_typography(tag_2024.badge.fr)
        assert is_valid_french_typography(tag_2024.disclosure_note.fr)

        # Late 2026 explicitly marked as official 2027 manifesto -> official_program
        tag_2026_official = tag_pre_manifesto_context(
            date(2026, 11, 28),
            is_official_2027_manifesto=True,
            document_title="Programme présidentiel 2027",
        )
        assert tag_2026_official.source_type == ClaimSourceType.OFFICIAL_PROGRAM
        assert tag_2026_official.is_pre_manifesto is False
        assert tag_2026_official.context_period == "official_program_2027"

        # 2027 manifesto -> official_program automatically
        tag_2027 = tag_pre_manifesto_context("2027-02-10")
        assert tag_2027.source_type == ClaimSourceType.OFFICIAL_PROGRAM
        assert tag_2027.is_pre_manifesto is False

        # Pre-2026 document CANNOT be labeled official_program for 2027!
        with pytest.raises(ValueError, match="predates 2026"):
            classify_manifesto_source_type(date(2024, 5, 1), is_official_2027_manifesto=True)

        # Non-manifesto streams preserved cleanly
        assert (
            classify_manifesto_source_type(
                date(2026, 10, 1), source_type_hint=ClaimSourceType.PUBLIC_STATEMENT
            )
            == ClaimSourceType.PUBLIC_STATEMENT
        )

    def test_ingest_raw_claim_normalizes_french_typography_and_provenance(self) -> None:
        raw = RawClaimInput(
            candidate_id="edouard-philippe",
            domain=PolicyDomain.BUDGET_DEBT,
            claim_type=ClaimType.EMPIRICAL_FACT,
            verbatim_quote_fr='La dette publique dépasse "112 %" du PIB : c\'est un record!',
            verbatim_quote_en='Public debt exceeds "112%" of GDP: it is a record!',
            statement_date=date(2026, 9, 15),
            source_url="https://horizonsleparti.fr/programme-budget",
            archive_url="https://web.archive.org/web/20260916100000/https://horizonsleparti.fr/programme-budget",
            neutral_proposition_fr="La dette publique française dépasse 112 % du PIB en 2026.",
            neutral_proposition_en="French public debt exceeds 112% of GDP in 2026.",
            document_title="Plateforme budgétaire Horizons 2026",
        )
        result = ingest_raw_claim(raw)

        # Typography issues detected BEFORE formatting, ZERO issues AFTER!
        assert len(result.typography_issues_before) > 0
        assert result.typography_issues_after == ()
        assert is_valid_french_typography(result.claim.verbatim_quote_fr)
        assert is_valid_french_typography(result.claim.neutral_proposition.fr)
        assert f"«{NNBSP}112{NNBSP}%{NNBSP}»" in result.claim.verbatim_quote_fr
        assert f"{NNBSP}:" in result.claim.verbatim_quote_fr
        assert f"{NNBSP}!" in result.claim.verbatim_quote_fr

        # Pre-manifesto tag & archive provenance
        assert result.claim.source_type == ClaimSourceType.PARTY_PLATFORM
        assert result.pre_manifesto_tag is not None
        assert result.pre_manifesto_tag.is_pre_manifesto is True
        assert result.archive_url_verified_host is True
        assert is_archive_snapshot_url(str(result.claim.archive_url)) is True
        assert result.wayback_lookup_url.startswith("https://web.archive.org/web/*/")

    def test_ingest_raw_claim_strict_typography_catches_anglo_decimal(self) -> None:
        raw_dict = {
            "candidate_id": "gabriel-attal",
            "domain": "economy_tax",
            "claim_type": "empirical_fact",
            "verbatim_quote_fr": "La croissance atteindra 2.5 % en 2027.",
            "verbatim_quote_en": "Growth will reach 2.5% in 2027.",
            "statement_date": "2027-01-20",
            "source_url": "https://renaissance.fr/programme-2027",
            "neutral_proposition_fr": "La croissance française atteindra 2,5 % en 2027.",
            "neutral_proposition_en": "French growth will reach 2.5% in 2027.",
        }
        with pytest.raises(ValueError, match="anglo_decimal"):
            ingest_raw_claim(raw_dict, strict_typography=True)

        # Non-strict mode still flags remaining issue in typography_issues_after
        non_strict = ingest_raw_claim(raw_dict, strict_typography=False)
        assert any(i.rule == "anglo_decimal" for i in non_strict.typography_issues_after)
        assert non_strict.claim.source_type == ClaimSourceType.OFFICIAL_PROGRAM
        assert non_strict.claim.archive_url is None
        assert non_strict.archive_url_verified_host is False

    def test_append_claim_revision_is_immutable_and_preserves_full_history(self) -> None:
        base = ingest_raw_claim(
            RawClaimInput(
                candidate_id="marine-le-pen",
                domain=PolicyDomain.ENERGY_CLIMATE,
                claim_type=ClaimType.CAUSAL_POLICY,
                verbatim_quote_fr="La sortie du marché européen réduira la facture de 30 %.",
                verbatim_quote_en="Leaving the European market will cut bills by 30%.",
                statement_date=date(2026, 10, 12),
                source_url="https://rassemblementnational.fr/energie",
                neutral_proposition_fr=(
                    "Sortir du marché européen de l'électricité réduirait les factures de 30 %."
                ),
                neutral_proposition_en=(
                    "Exiting the European electricity market would reduce bills by 30%."
                ),
                claim_id="clm-energy-001",
            )
        ).claim

        cit_1 = _make_citation("cit-rte-2025", tier=EvidenceTier.TIER_2, stance="contradicting")
        eval_v1 = _make_evaluation(32.0, ConsensusStrength.MODERATE)

        # Revision 1: initial scoring attached via immutable append
        claim_v1 = append_claim_revision(
            base,
            eval_v1,
            reason_fr="Évaluation initiale : rapport RTE 2025 publié.",
            reason_en="Initial evaluation: 2025 RTE report published.",
            new_source_url="https://www.rte-france.com/analyses-tendances-et-prospectives",
            new_citations=[cit_1],
            revised_at=datetime(2026, 11, 1, 10, 0, tzinfo=UTC),
        )

        # Base claim MUST remain completely untouched!
        assert base.evaluation is None
        assert base.revisions == []
        assert base.citations == []

        assert claim_v1.evaluation is not None
        assert claim_v1.evaluation.empirical_support_score == 32.0
        assert len(claim_v1.revisions) == 1
        assert claim_v1.revisions[0].revision_id == "clm-energy-001-rev-001"
        assert claim_v1.revisions[0].previous_score is None
        assert claim_v1.revisions[0].new_score == 32.0
        assert is_valid_french_typography(claim_v1.revisions[0].reason.fr)

        # Revision 2: new meta-analysis updates verdict to contested with 2 schools
        cit_2 = _make_citation("cit-cae-2026", tier=EvidenceTier.TIER_1, stance="supporting")
        eval_v2 = _make_evaluation(
            48.0,
            ConsensusStrength.CONTESTED,
            schools=[
                SchoolOfThought(
                    label=BilingualText(fr="Courant régulation nationale", en="National pricing"),
                    core_assumptions=BilingualText(
                        fr="Tarif coût de production nucléaire",
                        en="Nuclear cost-plus tariff",
                    ),
                    empirical_estimate_summary=BilingualText(
                        fr="Baisse de 10 à 20 % à court terme",
                        en="10-20% short-term decline",
                    ),
                    citation_ids=["cit-cae-2026"],
                ),
                SchoolOfThought(
                    label=BilingualText(fr="Courant marché intégré", en="Integrated EU market"),
                    core_assumptions=BilingualText(
                        fr="Sécurité d'approvisionnement aux pointes hivernales",
                        en="Winter peak import security",
                    ),
                    empirical_estimate_summary=BilingualText(
                        fr="Surcoût de pointe de 5 à 15 %",
                        en="5-15% winter peak cost increase",
                    ),
                    citation_ids=["cit-rte-2025"],
                ),
            ],
        )

        claim_v2 = append_claim_revision(
            claim_v1,
            eval_v2,
            reason_fr="Mise à jour : publication d'une note du CAE en décembre 2026.",
            reason_en="Updated following publication of a December 2026 CAE report.",
            new_source_url="https://www.cae-eco.fr/note-electricite-2026",
            new_archive_url="https://web.archive.org/web/20261212/https://www.cae-eco.fr/note-electricite-2026",
            new_citations=[cit_2],
            revised_at=datetime(2026, 12, 12, 14, 30, tzinfo=UTC),
        )

        # Immutability check: claim_v1 MUST still hold score 32.0 and only 1 revision!
        assert claim_v1.evaluation.empirical_support_score == 32.0
        assert claim_v1.evaluation.consensus_strength == ConsensusStrength.MODERATE
        assert len(claim_v1.revisions) == 1
        assert len(claim_v1.citations) == 1

        # claim_v2 preserves full chain & original primary source_url
        assert str(claim_v2.source_url) == "https://rassemblementnational.fr/energie"
        assert claim_v2.evaluation is not None
        assert claim_v2.evaluation.empirical_support_score == 48.0
        assert claim_v2.evaluation.consensus_strength == ConsensusStrength.CONTESTED
        assert len(claim_v2.citations) == 2
        assert len(claim_v2.revisions) == 2
        assert claim_v2.revisions[0].revision_id == "clm-energy-001-rev-001"
        assert claim_v2.revisions[0].new_score == 32.0
        assert claim_v2.revisions[1].revision_id == "clm-energy-001-rev-002"
        assert claim_v2.revisions[1].previous_score == 32.0
        assert claim_v2.revisions[1].new_score == 48.0
        assert claim_v2.revisions[1].previous_consensus == ConsensusStrength.MODERATE
        assert claim_v2.revisions[1].new_consensus == ConsensusStrength.CONTESTED

        timeline = get_verdict_timeline(claim_v2)
        assert [step["stage"] for step in timeline] == [
            "clm-energy-001-rev-001",
            "clm-energy-001-rev-002",
        ]
        assert [step["score"] for step in timeline] == [32.0, 48.0]

        # Duplicate explicit revision_id rejected
        with pytest.raises(ValueError, match="Duplicate revision_id"):
            append_claim_revision(
                claim_v2,
                eval_v2,
                reason_fr="Doublon interdit.",
                reason_en="Duplicate forbidden.",
                revision_id="clm-energy-001-rev-001",
            )

    def test_append_claim_revision_enforces_normative_exclusion(self) -> None:
        normative = ingest_raw_claim(
            RawClaimInput(
                candidate_id="jean-luc-melenchon",
                domain=PolicyDomain.EDUCATION,
                claim_type=ClaimType.NORMATIVE_VALUE,
                verbatim_quote_fr="L'école publique doit être la priorité absolue de la Nation.",
                verbatim_quote_en="Public schooling must be the Nation's top priority.",
                statement_date=date(2026, 10, 5),
                source_url="https://lafranceinsoumise.fr/education",
                neutral_proposition_fr="L'école publique doit être la priorité nationale.",
                neutral_proposition_en="Public schooling should be the national priority.",
            )
        ).claim

        with pytest.raises(ValidationError, match="normative_value"):
            append_claim_revision(
                normative,
                _make_evaluation(80.0, ConsensusStrength.HIGH),
                reason_fr="Tentative d'évaluation d'une valeur normative.",
                reason_en="Attempt to evaluate a normative value.",
                new_citations=[_make_citation("cit-tier1", tier=EvidenceTier.TIER_1)],
            )

    def test_ingest_raw_claim_youtube_public_statement_metadata(self) -> None:
        result = ingest_raw_claim(
            RawClaimInput(
                candidate_id="bruno-retailleau",
                domain=PolicyDomain.IMMIGRATION,
                claim_type=ClaimType.EMPIRICAL_FACT,
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                verbatim_quote_fr="Les titres de séjour ont atteint 330\u202f000 en 2024.",
                verbatim_quote_en="Residence permits reached 330,000 in 2024.",
                statement_date="2026-11-18",
                source_url="https://www.youtube.com/watch?v=Debate2027_&t=255s",
                neutral_proposition_fr=(
                    "La France a délivré environ 330\u202f000 premiers titres de séjour en 2024."
                ),
                neutral_proposition_en=(
                    "France issued approximately 330,000 first residence permits in 2024."
                ),
                youtube_video_id="Debate2027_",
                youtube_timestamp_seconds=255,
            )
        )
        assert result.claim.source_type == ClaimSourceType.PUBLIC_STATEMENT
        assert result.claim.youtube_video_id == "Debate2027_"
        assert result.claim.youtube_timestamp_seconds == 255
        assert result.pre_manifesto_tag is None
        assert result.typography_issues_after == ()
