"""Tests of the mask and the identity check (protocol, section 6.1, gate G9)."""

from __future__ import annotations

from pathlib import Path

import pytest

from french_elections.retrieval import core
from french_elections.retrieval.mask import (
    identity_words,
    mask_key,
    mask_text,
    mask_words,
    masked_leaks,
    masked_passage,
)

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "find"
IDENTITY = core.load_json(FIXTURES / "identity.json")


def test_longest_phrase_first() -> None:
    text = "Jean Dupuis a parlé. Puis Dupuis est parti."
    assert mask_text(text, "alpha", IDENTITY) == "[CANDIDAT] a parlé. Puis [CANDIDAT] est parti."


def test_case_accent_and_hyphen_do_not_matter() -> None:
    text = "JEAN DUPUIS, élodie MARCHAND et port saint remy ; Port-Saint-Remy."
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked == "[CANDIDAT], [AUTRE PERSONNE] et [AUTRE] ; [AUTRE]."


def test_french_elision_keeps_the_article() -> None:
    text = "Le projet d'Élodie Marchand et l'Horizon civique, qu’Ensemble pour demain."
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked.startswith("Le projet d'[AUTRE PERSONNE] et l'[PARTI],")
    assert "qu’[SLOGAN]" in masked


def test_every_category_of_the_own_candidate() -> None:
    text = (
        "Jean Dupuis du Mouvement Horizon avec Claire Martel, maire de Lormont, "
        "auteur de Le Temps des choix : Ensemble pour demain."
    )
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked == (
        "[CANDIDAT] du [PARTI] avec [ALLIÉ], [FONCTION], auteur de [LIVRE] : [SLOGAN]."
    )


def test_other_candidates_and_their_parties() -> None:
    text = "Marie Lenoir, du Parti du Nord, répond à Louis Bastide et à l'Union des Rives."
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked == (
        "[AUTRE PERSONNE], du [AUTRE PARTI], répond à [AUTRE PERSONNE] et à l'[AUTRE PARTI]."
    )
    other = mask_text(text, "beta", IDENTITY)
    assert other.startswith("[CANDIDAT], du [PARTI], répond à [AUTRE PERSONNE]")


def test_other_words_of_other_candidates_get_a_neutral_placeholder() -> None:
    text = "Valmont, La Voie claire, Paul Verdier, la présidente de la région Nord-Ouest."
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked == "[AUTRE], [AUTRE], [AUTRE], la [AUTRE PERSONNE]."


def test_default_tokens_are_masked_by_kind() -> None:
    text = "Macron et Bayrou du PS, du NFP, de Renaissance et du Nouveau Front populaire."
    text += " La macroniste lit L'Avenir en commun."
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked == (
        "[AUTRE PERSONNE] et [AUTRE PERSONNE] du [AUTRE PARTI], du [AUTRE PARTI], "
        "de [AUTRE PARTI] et du [AUTRE PARTI]. La [AUTRE PERSONNE] lit [AUTRE]."
    )
    assert masked_leaks(text, IDENTITY)
    assert masked_leaks(masked, IDENTITY) == []


def test_word_boundary() -> None:
    masked = mask_text("Les Lormontaises, le JDK et Dupuisat.", "alpha", IDENTITY)
    assert masked == "Les Lormontaises, le JDK et Dupuisat."


def test_link_is_masked() -> None:
    masked = mask_text("Voir https://www.example.org/a?b=1 et www.site.fr/x.", "alpha", IDENTITY)
    assert masked == "Voir [LIEN] et [LIEN]"


def test_link_with_a_space_after_the_scheme_is_masked() -> None:
    masked = mask_text("6. https:// site.fr/pdfs/ projet.pdf [7]", "alpha", IDENTITY)
    assert masked == "6. [LIEN] projet.pdf [7]"


def test_unknown_candidate_is_an_error() -> None:
    with pytest.raises(ValueError):
        mask_text("texte", "zeta", IDENTITY)


def test_same_phrase_in_two_lists_gives_the_own_placeholder() -> None:
    identity = {
        "candidates": {
            "a": {"candidate": ["Anna Roux"], "party": ["Les Rives"]},
            "b": {"candidate": ["Bob Noir"], "party": ["Les Rives"]},
        }
    }
    assert mask_text("Les Rives", "a", identity) == "[PARTI]"
    assert mask_text("Les Rives", "b", identity) == "[PARTI]"


def test_no_leak_after_the_mask() -> None:
    text = (
        "Jean Dupuis (Mouvement Horizon) et Marie Lenoir, du PDN, à Lormont puis Valmont, "
        "disent « Un pays qui avance » avec Claire Martel. Lisez La Voie claire."
    )
    assert masked_leaks(text, IDENTITY, table_only=True)
    masked = mask_text(text, "alpha", IDENTITY)
    assert masked_leaks(masked, IDENTITY, table_only=True) == []
    assert masked_leaks(masked, IDENTITY) == []


def test_masked_leaks_uses_the_default_lexicon() -> None:
    assert masked_leaks("Le discours de Macron.", IDENTITY)
    assert masked_leaks("Le discours de Macron.", IDENTITY, table_only=True) == []


def test_identity_words_are_sorted_and_unique() -> None:
    words = identity_words(IDENTITY)
    assert words == sorted(set(words))
    assert "Claire Martel" in words


def test_mask_words_gives_the_source_word_of_each_word() -> None:
    text = "Jean Dupuis a dit que l'Horizon civique, Élodie Marchand et Lormont gagnent."
    words, origin = mask_words(text, "alpha", IDENTITY)
    assert words == [
        "[CANDIDAT]",
        "a",
        "dit",
        "que",
        "l'[PARTI],",
        "[AUTRE",
        "PERSONNE]",
        "et",
        "[VILLE]",
        "gagnent.",
    ]
    assert origin == [0, 2, 3, 4, 5, 7, 7, 9, 10, 11]
    assert masked_passage(words, origin, 3, 6) == "dit que l'[PARTI],"
    # A phrase that starts before the cut stays out. A phrase that starts inside stays in.
    assert masked_passage(words, origin, 1, 8) == "a dit que l'[PARTI]," + " [AUTRE PERSONNE]"


def test_mask_words_agrees_with_mask_text() -> None:
    text = "Jean  Dupuis\nvoit https://a.b/c puis\tMarie Lenoir."
    words, _ = mask_words(text, "alpha", IDENTITY)
    assert words == mask_text(text, "alpha", IDENTITY).split()


def test_mask_is_deterministic() -> None:
    text = "Jean Dupuis et Marie Lenoir. " * 20
    assert mask_text(text, "alpha", IDENTITY) == mask_text(text, "alpha", IDENTITY)


def test_mask_key_form() -> None:
    key = mask_key("fe-retrieval-v1-2027-01-01", "d-abc")
    assert key == "m-" + core.order_key("fe-retrieval-v1-2027-01-01", "d-abc")[:12]
    assert len(key) == 14
