"""P9 of the retrieval protocol v1: write the stance seed and the stance evidence file.

The integrator may not change a value. Each stance comes from the cell of ``evidence.json``
and from the later steps of the deviations 22, 45 to 50 and 52.
The seed keeps its schema (protocol section 12: no change to the formula or to the schema).
Dates, levels, archives and history go into ``stance_evidence.json``.

1. :func:`stance_entry` makes one seed entry from one cell. The rationale is a fixed text
   from the value reason (or the type of ``null``) and the date and level of the quote.
2. :func:`coordinates_preview` computes the preview of the compass with ``compass_math``.
3. :func:`build_seed` makes the complete seed file.
4. :func:`build_evidence` makes ``stance_evidence.json``.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Final

import typer

from french_elections import compass_math
from french_elections.config import DATA_DIR
from french_elections.retrieval import core
from french_elections.retrieval.core import RUN_DIR
from french_elections.retrieval.freeze import on_host
from french_elections.schemas import QuizItem
from french_elections.typography import check_french_typography, format_french_typography

NNBSP: Final[str] = " "
PROTOCOL_REF: Final[str] = "D49"
REFUSED_REASON: Final[str] = "support_part_condition_refused"
VIDEO_HOSTS: Final[tuple[str, ...]] = ("youtube.com", "m.youtube.com", "youtu.be")

REASON_FR: Final[dict[str, str]] = {
    "support_all": "les déclarations retenues soutiennent toutes les clauses centrales de l’item",
    "support_part": "les déclarations retenues soutiennent l’item en partie",
    "oppose_all": "les déclarations retenues rejettent toutes les clauses centrales de l’item",
    "oppose_part": "les déclarations retenues rejettent l’item en partie",
    "support_other_clause_differs": (
        "soutien des clauses centrales, mais une autre clause va dans l’autre sens"
    ),
    "oppose_other_clause_differs": (
        "rejet des clauses centrales, mais une autre clause va dans l’autre sens"
    ),
    "support_without_means_or_concession": (
        "soutien de la demande, mais pas du moyen ou de la concession de l’item"
    ),
    "support_part_condition_refused": (
        "les déclarations retenues soutiennent la demande en partie, mais refusent le moyen "
        "ou la concession de l’item"
    ),
    "mixed_equal": "autant de clauses centrales soutenues que rejetées",
    "balance_only": "position d’équilibre explicite sur les clauses centrales",
    "null_searched": "aucune déclaration n’a été retenue après la procédure complète",
    "null_off_clause": (
        "des déclarations existent, mais aucune ne porte sur une clause centrale de l’item"
    ),
    "null_access": (
        "aucune déclaration retenue, et plus de la moitié des documents d’une source "
        "du candidat n’a pas pu être lue (accès technique)"
    ),
    "null_source_check": (
        "la vérification à la source a écarté une déclaration (auteur ou sens), et les autres "
        "ne suffisent pas à confirmer la position"
    ),
}
REASON_EN: Final[dict[str, str]] = {
    "support_all": "the selected statements support all core clauses of the item",
    "support_part": "the selected statements support the item in part",
    "oppose_all": "the selected statements reject all core clauses of the item",
    "oppose_part": "the selected statements reject the item in part",
    "support_other_clause_differs": (
        "support for the core clauses, but another clause goes the other way"
    ),
    "oppose_other_clause_differs": (
        "rejection of the core clauses, but another clause goes the other way"
    ),
    "support_without_means_or_concession": (
        "support for the demand, but not for the means or the concession of the item"
    ),
    "support_part_condition_refused": (
        "the selected statements support the demand in part, but refuse the means or the "
        "concession of the item"
    ),
    "mixed_equal": "as many core clauses supported as rejected",
    "balance_only": "an explicit middle position on the core clauses",
    "null_searched": "no statement qualified after the complete procedure",
    "null_off_clause": "statements exist, but none speaks about a core clause of the item",
    "null_access": (
        "no statement qualified, and more than half of the documents of one source of "
        "the candidate could not be read (technical access)"
    ),
    "null_source_check": (
        "the source check removed a statement (speaker or meaning), and the other statements "
        "do not confirm the position"
    ),
}
LEVEL_FR: Final[dict[str, str]] = {
    "S1": "propos du candidat",
    "S2": "site de campagne ou programme signé",
    "S3": "texte du parti dirigé par le candidat",
}
LEVEL_EN: Final[dict[str, str]] = {
    "S1": "the candidate's own words",
    "S2": "campaign site or signed programme",
    "S3": "text of the party that the candidate leads",
}


def _key(cell: Mapping[str, Any]) -> str:
    return str(cell["null_type"] or cell["value_reason"])


def quote_text(cell: Mapping[str, Any]) -> str | None:
    """Return the public quote with French micro-typography, or ``None``.

    Only spaces change (narrow no-break spaces, guillemets). The words stay the same.
    """
    quote = cell.get("quote")
    if not quote:
        return None
    return format_french_typography(str(quote["text"]))


MONTHS_FR: Final[tuple[str, ...]] = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
MONTHS_EN: Final[tuple[str, ...]] = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def date_fr(day: str) -> str:
    """Return an ISO date in French form: ``2026-12-01`` becomes ``1er décembre 2026``."""
    year, month, dom = (int(x) for x in day.split("-"))
    return f"{'1er' if dom == 1 else dom} {MONTHS_FR[month - 1]} {year}"


def date_en(day: str) -> str:
    """Return an ISO date in English form: ``2026-12-01`` becomes ``1 December 2026``."""
    year, month, dom = (int(x) for x in day.split("-"))
    return f"{dom} {MONTHS_EN[month - 1]} {year}"


def rationale(cell: Mapping[str, Any]) -> dict[str, str]:
    """Return the fixed bilingual rationale of one cell (no free text by a model)."""
    key = _key(cell)
    if "coverage_v034_captions" in cell.get("flags", []):
        fr = (
            "Protocole de recherche v1, recherche du 21 décembre 2026 dans les sous-titres "
            "de vidéos (déclarations depuis 2022, erreurs de transcription possibles)"
            f"{NNBSP}: {REASON_FR[key]}."
        )
        en = (
            "Retrieval protocol v1, search of 21 December 2026 in video captions "
            f"(statements since 2022, transcription errors possible): {REASON_EN[key]}."
        )
    elif "coverage_v034" in cell.get("flags", []):
        fr = (
            "Protocole de recherche v1, recherche complémentaire du 20 décembre 2026 "
            f"(déclarations depuis 2022, règle fixée après le contrôle d’accord){NNBSP}: "
            f"{REASON_FR[key]}."
        )
        en = (
            "Retrieval protocol v1, supplement search of 20 December 2026 "
            f"(statements since 2022, rule set after the agreement check): {REASON_EN[key]}."
        )
    elif "supplement" in cell.get("flags", []):
        fr = (
            "Protocole de recherche v1, recherche complémentaire du 19 décembre 2026 "
            f"(déclarations depuis 2022){NNBSP}: {REASON_FR[key]}."
        )
        en = (
            "Retrieval protocol v1, supplement search of 19 December 2026 "
            f"(statements since 2022): {REASON_EN[key]}."
        )
    else:
        fr = f"Protocole de recherche v1, gel du 19 décembre 2026{NNBSP}: {REASON_FR[key]}."
        en = f"Retrieval protocol v1, freeze of 19 December 2026: {REASON_EN[key]}."
    quote = cell.get("quote")
    if quote:
        level = str(quote["level"])
        estimated = "date_estimated" in cell.get("flags", [])
        day_fr, day_en = date_fr(str(quote["date"])), date_en(str(quote["date"]))
        if estimated:
            fr += f" Citation de date estimée{NNBSP}: {day_fr} ({LEVEL_FR[level]})."
            en += f" Quote with an estimated date: {day_en} ({LEVEL_EN[level]})."
        else:
            fr += f" Citation datée du {day_fr} ({LEVEL_FR[level]})."
            en += f" Quote dated {day_en} ({LEVEL_EN[level]})."
    return {"fr": fr, "en": en}


def stance_entry(cell: Mapping[str, Any], old: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return the seed entry of one cell. ``old`` gives only ``linked_claim_ids``."""
    quote = cell.get("quote")
    urls = [str(quote["url"])] if quote else []
    if cell["value_reason"] == REFUSED_REASON and cell["value"] is not None:
        # The page that refuses the condition is the second source (deviation 52).
        urls += [u for q in cell["quotes_other_side"] if (u := str(q["url"])) not in urls]
    return {
        "candidate_id": cell["candidate_id"],
        "stance": cell["value"],
        "rationale": rationale(cell),
        "source_urls": urls,
        "verbatim_quote_fr": quote_text(cell),
        "linked_claim_ids": list(old.get("linked_claim_ids", [])) if old else [],
    }


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: _round(v) for k, v in value.items()}
    return value


def quiz_items(
    quiz_seed: Mapping[str, Any], stances: Mapping[str, Sequence[Mapping[str, Any]]]
) -> list[QuizItem]:
    """Return the quiz items of the seed with the given stances."""
    items = []
    for raw in quiz_seed["quiz_items"]:
        data = {k: v for k, v in raw.items() if k in QuizItem.model_fields}
        data["candidate_positions"] = list(stances[raw["id"]])
        items.append(QuizItem.model_validate(data))
    return items


def coordinates_preview(
    candidate_id: str,
    items: Sequence[QuizItem],
    stances: Mapping[str, Sequence[Mapping[str, Any]]],
    ches: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the preview of the compass for one candidate, in the form of the seed."""
    ref = (ches["normalized_x"], ches["normalized_y"]) if ches.get("ches_available") else None
    coords = compass_math.compute_candidate_coordinates(candidate_id, items, ref)
    dump = coords.model_dump(mode="json")
    values = [
        r["stance"] for rows in stances.values() for r in rows if r["candidate_id"] == candidate_id
    ]
    coded = sum(v is not None for v in values)
    out: dict[str, Any] = {
        "x": dump["x"],
        "y": dump["y"],
        "coded_item_count": coded,
        "null_item_count": len(values) - coded,
        "coverage_pct": round(100.0 * coded / len(values), 1),
        "domain_breakdowns": dump["domain_breakdowns"],
        "ches_reference_x": dump["ches_reference_x"],
        "ches_reference_y": dump["ches_reference_y"],
    }
    out["ches_dx"] = dump["x"] - ref[0] if ref is not None else None
    out["ches_dy"] = dump["y"] - ref[1] if ref is not None else None
    out["ches_delta"] = dump["ches_delta"]
    out["calibration_notes"] = dump["calibration_notes"]
    return _round(out)


def item_variances(stances: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, float | None]:
    """Return the population variance of the values of each item (``null`` left out)."""
    out: dict[str, float | None] = {}
    for item_id, rows in stances.items():
        values = [float(r["stance"]) for r in rows if r["stance"] is not None]
        out[item_id] = round(statistics.pvariance(values), 4) if values else None
    return out


def _correlation(a: list[float], b: list[float], method: str) -> float | None:
    """Return the correlation rounded to 4 places, or ``None`` if one input is constant."""
    try:
        return round(statistics.correlation(a, b, method=method), 4)
    except statistics.StatisticsError:
        return None


def ches_summary(
    preview: Mapping[str, Mapping[str, Any]], ches: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Return the CHES comparison of the seed metadata for the candidates with a benchmark."""
    cands = [c for c in preview if ches[c].get("ches_available")]
    out: dict[str, Any] = {"benchmarked_candidate_count": len(cands)}
    for axis, ref_key, name in (
        ("x", "normalized_x", "economic_x"),
        ("y", "normalized_y", "galtan_y"),
    ):
        own = [float(preview[c][axis]) for c in cands]
        ref = [float(ches[c][ref_key]) for c in cands]
        errors = [abs(a - b) for a, b in zip(own, ref, strict=True)]
        out[f"{name}_pearson_r"] = _correlation(own, ref, "linear")
        out[f"{name}_spearman_rho"] = _correlation(own, ref, "ranked")
        out[f"{name}_mae"] = round(statistics.mean(errors), 4)
        out[f"{name}_median_ae"] = round(statistics.median(errors), 4)
    deltas = [float(preview[c]["ches_delta"]) for c in cands]
    out["mean_euclidean_delta"] = round(statistics.mean(deltas), 4)
    out["median_euclidean_delta"] = round(statistics.median(deltas), 4)
    out["min_euclidean_delta"] = round(min(deltas), 4)
    out["max_euclidean_delta"] = round(max(deltas), 4)
    return out


def merge_supplement(
    evidence: Mapping[str, Any], supplement: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return ``evidence`` with the supplement cells that have a value (deviation 22).

    A supplement cell replaces only a cell of ``evidence.json`` that is ``null``. A cell
    with a value never changes. A supplement cell without a value changes nothing.
    """
    cells = {c["cell"]: c for c in evidence["cells"]}
    for sup in supplement:
        main = cells.get(sup["cell"])
        if main is None:
            raise ValueError(f"unknown supplement cell {sup['cell']}")
        if main["value"] is not None:
            raise ValueError(f"supplement cell {sup['cell']} already has a value")
        if "supplement" not in sup.get("flags", []):
            raise ValueError(f"supplement cell {sup['cell']} has no flag 'supplement'")
        if sup["value"] is not None:
            # Keep what the main run found for this cell: its history, its unverified
            # statements and its counts. The supplement adds its own statements.
            n = dict(main["n"])
            n["supplement_statements"] = sup["n"]["statements"]
            cells[sup["cell"]] = {
                **sup,
                "history": sorted(
                    [*main["history"], *sup["history"]],
                    key=lambda h: (h["date"], h["statement_id"]),
                ),
                "not_verified": main["not_verified"],
                "n": n,
                "replaces_null_type": main["null_type"],
            }
    return {**evidence, "cells": [cells[k] for k in sorted(cells)]}


def apply_supplement_gates(
    evidence: Mapping[str, Any], gate_rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return ``evidence`` with gates G5 and G6 applied to the supplement quotes (deviation 33).

    G5 (the page answers today, or a working archive copy exists) must pass for each
    supplement quote. G6 (a Wayback copy) never removes a quote (protocol section 10): a
    pass writes the archive address, a failure keeps ``null`` and stores the reason.
    G11 (Gemini confirms the words and the speaker of a video) must be ``verified`` for
    each supplement quote from YouTube (D37, deviation 49).
    """
    rows = {r["cell"]: r for r in gate_rows}
    cells = []
    for cell in evidence["cells"]:
        quote = cell.get("quote")
        if quote is None or "supplement" not in cell.get("flags", []):
            cells.append(cell)
            continue
        row = rows.get(cell["cell"])
        if row is None:
            raise ValueError(f"supplement cell {cell['cell']} has no G5/G6 row")
        if row["url"] != quote["url"]:
            raise ValueError(f"supplement cell {cell['cell']}: gate URL is not the quote URL")
        is_video = any(on_host(str(quote["url"]), h) for h in VIDEO_HOSTS)
        if is_video and quote.get("g11") != "verified":
            raise ValueError(f"supplement cell {cell['cell']}: video quote without gate G11")
        if not row["g5_pass"]:
            raise ValueError(f"supplement cell {cell['cell']} fails gate G5: {row['g5_detail']}")
        new_quote = dict(quote)
        if row["g6_pass"]:
            new_quote["archive_url"] = row["g6_detail"]
        elif not quote.get("archive_url"):
            # G6 never removes an archive that the quote already has.
            new_quote["archive_url"] = None
            new_quote["archive_reason"] = row["g6_detail"]
        new_quote["gates_checked_on"] = row["checked_on"]
        cells.append({**cell, "quote": new_quote})
    return {**evidence, "cells": cells}


def apply_source_check(
    evidence: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return ``evidence`` with the result of the source check (deviation 50).

    ``action`` ``null`` removes the value of a cell. ``action`` ``quote`` replaces the public
    quotes of a cell, because its value did not change without the failed statement. The
    check never writes another value.
    """
    todo = {r["cell"]: r for r in rows}
    if len(todo) != len(rows):
        raise ValueError("the source check has two rows for one cell")
    cells = []
    for cell in evidence["cells"]:
        row = todo.pop(cell["cell"], None)
        if row is None:
            cells.append(cell)
            continue
        if cell["value"] is None or cell["value"] != row["old_value"]:
            raise ValueError(f"source check of {cell['cell']}: the value is not the checked one")
        checked = {**cell, "flags": sorted({*cell["flags"], "source_check"})}
        if row["action"] == "null":
            checked |= {
                "value": None,
                "null_type": "null_source_check",
                "quote": None,
                "quotes_other_side": [],
            }
        elif row["action"] == "quote":
            checked |= {"quote": row["quote"], "quotes_other_side": row["quotes_other_side"]}
        else:
            raise ValueError(f"source check of {cell['cell']}: unknown action {row['action']}")
        cells.append(checked)
    if todo:
        raise ValueError(f"source check of unknown cells: {sorted(todo)}")
    return {**evidence, "cells": cells}


def refused_conditions(
    clauses: Sequence[Mapping[str, Any]], codes: Mapping[str, str | None]
) -> list[str]:
    """Return the means and the concessions of the item that the final codes refuse.

    A condition is refused if its code is ``balance``, ``oppose`` or ``oppose_partial``.
    These are the triggers of rule v1 for the means and the concession.
    """
    return [
        str(c["id"])
        for c in clauses
        if c["kind"] in ("means_of_A", "concession")
        and (code := codes[str(c["id"])]) is not None
        and (code == "balance" or code.startswith("oppose"))
    ]


def apply_refused_condition(
    evidence: Mapping[str, Any],
    clauses: Mapping[str, Sequence[Mapping[str, Any]]],
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return ``evidence`` with the rule of the refused condition (deviation 52).

    Rule v1 lowers full support to +0.5 if a condition is refused, but it does not lower
    support in part. This rule sets support in part with a refused condition to 0. The
    script finds the cells from the published clause codes. ``rows`` gives only the quotes
    of the refusal, so a row cannot set a value or select a cell.
    """
    todo = {r["cell"]: r for r in rows}
    if len(todo) != len(rows):
        raise ValueError("the refused-condition file has two rows for one cell")
    cells = []
    for cell in evidence["cells"]:
        codes = {k: v["final"] for k, v in cell["clause_codes"].items()}
        if (
            cell["value"] != 0.5
            or cell["value_reason"] != "support_part"
            or not refused_conditions(clauses[cell["item_id"]], codes)
        ):
            cells.append(cell)
            continue
        row = todo.pop(cell["cell"], None)
        if row is None:
            raise ValueError(f"no refused-condition row for {cell['cell']}")
        cells.append(
            {
                **cell,
                "value": 0.0,
                "value_reason": REFUSED_REASON,
                "flags": sorted({*cell["flags"], "refused_condition"}),
                "quotes_other_side": list(row["quotes_other_side"]),
            }
        )
    if todo:
        raise ValueError(f"the rule does not change these cells: {sorted(todo)}")
    return {**evidence, "cells": cells}


def apply_quote_dates(
    evidence: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return ``evidence`` with the field ``date_estimated`` on each published quote.

    The flag of a cell speaks about one statement only. After the source check replaced a
    quote, the flag could be wrong. The flag now follows the public quote. No value, text
    or date changes.
    """
    todo = {r["cell"]: r for r in rows}
    if len(todo) != len(rows):
        raise ValueError("the quote-date file has two rows for one cell")
    cells = []
    for cell in evidence["cells"]:
        if cell.get("quote") is None:
            cells.append(cell)
            continue
        row = todo.pop(cell["cell"], None)
        others = cell["quotes_other_side"]
        if row is None or len(row["quotes_other_side"]) != len(others):
            raise ValueError(f"the quote-date file does not fit the quotes of {cell['cell']}")
        flags = set(cell["flags"]) - {"date_estimated"}
        cells.append(
            {
                **cell,
                "flags": sorted(flags | ({"date_estimated"} if row["quote"] else set())),
                "quote": {**cell["quote"], "date_estimated": row["quote"]},
                "quotes_other_side": [
                    {**q, "date_estimated": e}
                    for q, e in zip(others, row["quotes_other_side"], strict=True)
                ],
            }
        )
    if todo:
        raise ValueError(f"quote dates of cells without a quote: {sorted(todo)}")
    return {**evidence, "cells": cells}


def build_seed(
    old_seed: Mapping[str, Any],
    evidence: Mapping[str, Any],
    quiz_seed: Mapping[str, Any],
    as_of_date: str,
    variance_exceptions: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Return the new stance seed. Each value comes from ``evidence.json`` unchanged.

    ``variance_exceptions`` maps a deepen item to the owner decision that accepts it below
    the variance rule D20 (the item must separate the candidates). ``validate-all`` then
    reports the item as WARN, not FAIL.
    """
    cells = {c["cell"]: c for c in evidence["cells"]}
    stances: dict[str, list[dict[str, Any]]] = {}
    for item_id, old_rows in old_seed["stances_by_quiz_item"].items():
        rows = []
        for old in old_rows:
            cell = cells[f"{old['candidate_id']}|{item_id}"]
            rows.append(stance_entry(cell, old))
        stances[item_id] = rows
    if len(cells) != sum(len(r) for r in stances.values()):
        raise ValueError("evidence.json and the old seed have different cells")
    items = quiz_items(quiz_seed, stances)
    candidates = old_seed["metadata"]["active_candidate_ids"]
    preview = {
        cand: coordinates_preview(cand, items, stances, old_seed["ches_reference_coords"][cand])
        for cand in old_seed["computed_coordinates_preview"]
    }
    rows = [r for rs in stances.values() for r in rs]
    urls = {u for r in rows for u in r["source_urls"]}
    metadata = dict(old_seed["metadata"])
    metadata["decision_refs"] = sorted({*metadata["decision_refs"], PROTOCOL_REF})
    metadata["non_null_stance_count"] = sum(r["stance"] is not None for r in rows)
    metadata["null_stance_count"] = sum(r["stance"] is None for r in rows)
    metadata["unique_verified_urls"] = len(urls)
    metadata["live_http_200_verified_urls"] = len(urls)
    metadata["ches_all_40_summary"] = ches_summary(preview, old_seed["ches_reference_coords"])
    metadata["item_stance_variances"] = item_variances(stances)
    metadata["stance_evidence_file"] = "data/seeds/stance_evidence.json"
    metadata["retrieval_run_id"] = evidence["run_id"]
    if variance_exceptions:
        metadata["deepen_variance_exceptions"] = dict(sorted(variance_exceptions.items()))
    else:
        metadata.pop("deepen_variance_exceptions", None)
    if len(candidates) != metadata["active_candidate_count"]:
        raise ValueError("active candidate count does not match")
    seed = dict(old_seed)
    seed["as_of_date"] = as_of_date
    seed["metadata"] = metadata
    seed["stances_by_quiz_item"] = stances
    seed["computed_coordinates_preview"] = preview
    return seed


VARIANCE_EXCEPTION_REF: Final[str] = (
    "retrieval-v1 deviation 22: the owner ships v0.3.1 with this item below the rule"
)

EVIDENCE_FIELDS: Final[tuple[str, ...]] = (
    "cell",
    "candidate_id",
    "item_id",
    "value",
    "value_reason",
    "null_type",
    "flags",
    "clause_codes",
    "quote",
    "quotes_other_side",
    "history",
    "not_verified",
    "n",
)


def build_evidence(
    evidence: Mapping[str, Any],
    evidence_sha256: str,
    owner_review_open: Sequence[str],
    supplement_sha256: str | None = None,
    more: Sequence[str] = (),
) -> dict[str, Any]:
    """Return ``stance_evidence.json``: the public part of each cell of ``evidence.json``.

    ``owner_review_open`` lists the cells of the owner list that the owner did not review
    (deviation 20). The web does not read this field yet: its label "evidence under review"
    shows only a position without a quote. ``more`` holds the hashes of the later supplement
    rounds (deviation 46), in the order of the command line.
    """
    open_cells = set(owner_review_open)
    cells = []
    for c in sorted(evidence["cells"], key=lambda c: c["cell"]):
        row = {k: c[k] for k in EVIDENCE_FIELDS}
        if "replaces_null_type" in c:
            row["replaces_null_type"] = c["replaces_null_type"]
        # The site shows these quotes. Like the public quote in the seed, only the spaces
        # and the guillemets change.
        row["quotes_other_side"] = [
            {**q, "display_text": format_french_typography(str(q["text"]))}
            for q in c["quotes_other_side"]
        ]
        row["owner_review_open"] = c["cell"] in open_cells
        cells.append(row)
    return {
        "schema_version": "1.0.0",
        "run_id": evidence["run_id"],
        "t0": evidence["t0"],
        "seed": evidence["seed"],
        "evidence_sha256": evidence_sha256,
        **({"supplement_sha256": supplement_sha256} if supplement_sha256 else {}),
        **({"supplement_sha256_more": list(more)} if more else {}),
        "protocol": "docs/retrieval-protocol-v1.md",
        "cells": cells,
    }


def typography_errors(seed: Mapping[str, Any]) -> list[str]:
    """Return the cells whose French texts fail ``check_french_typography`` (gate G8)."""
    errors = []
    for item_id, rows in seed["stances_by_quiz_item"].items():
        for r in rows:
            for text in (r["rationale"]["fr"], r["verbatim_quote_fr"] or ""):
                if check_french_typography(text):
                    errors.append(f"{r['candidate_id']}|{item_id}")
    return sorted(set(errors))


# --- command line ------------------------------------------------------------------------------

app = typer.Typer(help="P9: write the v0.3.1 stance seed from the locked evidence.json.")


@app.command()
def write(
    run_dir: Annotated[Path, typer.Option(help="Run folder with evidence.json.")] = RUN_DIR,
    seeds_dir: Annotated[Path, typer.Option(help="Seeds folder.")] = DATA_DIR / "seeds",
    as_of_date: Annotated[str, typer.Option(help="Date of the values (the freeze).")] = (
        "2026-12-19"
    ),
    owner_review_open: Annotated[
        bool, typer.Option(help="Mark the cells of owner_list.json as not reviewed.")
    ] = True,
    variance_exception: Annotated[
        list[str] | None,
        typer.Option(help="A deepen item that the owner accepts below the variance rule D20."),
    ] = None,
    exception_ref: Annotated[
        str, typer.Option(help="The decision that accepts the variance exceptions.")
    ] = VARIANCE_EXCEPTION_REF,
    supplement: Annotated[
        list[Path] | None,
        typer.Option(
            help="supplement_cells.json of a supplement search (deviations 22 and 46). Repeat "
            "the option for more rounds, oldest first; two rounds never write the same cell."
        ),
    ] = None,
    supplement_gates: Annotated[
        list[Path] | None,
        typer.Option(help="Locked G5/G6 rows of the supplement quotes (deviation 33). Repeatable."),
    ] = None,
    source_check: Annotated[
        Path | None,
        typer.Option(help="Locked result.json of the source check (deviation 50)."),
    ] = None,
    refused_condition: Annotated[
        Path | None,
        typer.Option(help="Locked quotes of the refused conditions (deviation 52)."),
    ] = None,
    quote_dates: Annotated[
        Path | None,
        typer.Option(help="Locked file that says if the date of each quote is estimated."),
    ] = None,
) -> None:
    """Write candidate_stances_seed.json and stance_evidence.json.

    The source check can remove a value. The rule of the refused condition (deviation 52)
    sets support in part to 0. No other step changes a value.
    """
    core.check_lock(run_dir, "evidence.json")
    evidence = core.load_json(run_dir / "evidence.json")
    digest = core.sha256_file(run_dir / "evidence.json")
    supplements = list(supplement or [])
    for path in supplements:
        core.check_lock(path.parent, path.name)
        # merge_supplement refuses a cell that already has a value, so two rounds
        # never write the same cell.
        evidence = merge_supplement(evidence, core.load_json(path))
    gate_rows: list[dict[str, Any]] = []
    for path in supplement_gates or []:
        core.check_lock(path.parent, path.name)
        gate_rows += list(core.read_jsonl(path))
    if len({r["cell"] for r in gate_rows}) != len(gate_rows):
        raise typer.BadParameter("two G5/G6 files have a row for the same cell")
    if gate_rows:
        evidence = apply_supplement_gates(evidence, gate_rows)
    if source_check:
        core.check_lock(source_check.parent, source_check.name)
        evidence = apply_source_check(evidence, core.load_json(source_check))
    if refused_condition:
        core.check_lock(refused_condition.parent, refused_condition.name)
        clauses = {i["id"]: i["clauses"] for i in core.load_json(core.CODEBOOK_PATH)["items"]}
        evidence = apply_refused_condition(evidence, clauses, core.load_json(refused_condition))
    if quote_dates:
        core.check_lock(quote_dates.parent, quote_dates.name)
        evidence = apply_quote_dates(evidence, core.load_json(quote_dates))
    seed_path = seeds_dir / "candidate_stances_seed.json"
    old = core.load_json(seed_path)
    quiz = core.load_json(seeds_dir / "quiz_items_seed.json")
    exceptions = {item: exception_ref for item in variance_exception or []}
    seed = build_seed(old, evidence, quiz, as_of_date, exceptions)
    errors = typography_errors(seed)
    if errors:
        raise typer.BadParameter(f"gate G8 (French typography) fails for {errors}")
    errors = [
        str(c["cell"])
        for c in evidence["cells"]
        for q in c["quotes_other_side"]
        if check_french_typography(format_french_typography(str(q["text"])))
    ]
    if errors:
        raise typer.BadParameter(f"gate G8 (French typography) fails for {errors}")
    open_cells: list[str] = []
    if owner_review_open:
        by_mask = {
            r["mask_key"]: r["cell"] for r in core.read_jsonl(run_dir / "packet_index.jsonl")
        }
        open_cells = sorted(
            {by_mask[r["mask_key"]] for r in core.load_json(run_dir / "owner_list.json")}
        )
    # A cell that the supplement replaced is not the cell of the owner list any more.
    replaced = {c["cell"] for c in evidence["cells"] if "replaces_null_type" in c}
    open_cells = [c for c in open_cells if c not in replaced]
    sup_digests = [core.sha256_file(path) for path in supplements]
    ev = build_evidence(evidence, digest, open_cells, *sup_digests[:1], more=sup_digests[1:])
    if source_check:
        ev["source_check_sha256"] = core.sha256_file(source_check)
    if refused_condition:
        ev["refused_condition_sha256"] = core.sha256_file(refused_condition)
    if quote_dates:
        ev["quote_dates_sha256"] = core.sha256_file(quote_dates)
    for path, data in ((seed_path, seed), (seeds_dir / "stance_evidence.json", ev)):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    values = sum(
        r["stance"] is not None for rows in seed["stances_by_quiz_item"].values() for r in rows
    )
    typer.echo(
        f"seed: {values} values; evidence: {len(ev['cells'])} cells, {len(open_cells)} under review"
    )
