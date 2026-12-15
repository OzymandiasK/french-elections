"""Imprimerie nationale French micro-typography formatting and linting utilities.

Enforces clean French editorial typography across bilingual copy, claim summaries,
and data exports:
- Narrow no-break space (`\\u202F`) before high punctuation (`:`, `;`, `!`, `?`, `%`).
- French guillemets with narrow no-break spaces (`«\\u202F...\\u202F»`).
- French decimal comma and `\\u202F` thousands grouping for numbers and percentages.
- Automated linter (`check_french_typography`) that safely ignores URLs, DOIs, and
  clock timestamps (e.g. `20:00`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

NNBSP: Final[str] = "\u202f"
NBSP: Final[str] = "\u00a0"
GUILLEMET_OPEN: Final[str] = "«"
GUILLEMET_CLOSE: Final[str] = "»"
HIGH_PUNCTUATION: Final[tuple[str, ...]] = (":", ";", "!", "?", "%")

# Protected spans that must not be mutated or flagged by punctuation/decimal rules:
# URLs, DOIs (with or without `doi:` prefix, e.g. `10.xxxx/...`), and clock timestamps.
_PROTECTED_SPAN_RE: Final[re.Pattern[str]] = re.compile(
    r"https?://[^\s<>\"»]+|mailto:[^\s<>\"»]+|\b(?:doi:)?10\.\d{4,9}/[^\s<>\"»]+|\b\d{1,2}:\d{2}(?::\d{2})?\b",
    re.IGNORECASE,
)

# Paired straight double quotes (non-greedy, single-paragraph).
_STRAIGHT_QUOTES_RE: Final[re.Pattern[str]] = re.compile(r'"([^"\n]+)"')

# High punctuation (: ; ! ? %) preceded by a character that requires NNBSP before it.
# Excludes start-of-string, opening delimiters, and consecutive high punctuation (e.g. `?!`).
_HIGH_PUNCT_FIX_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<=[^\s\(\[\{«:;!?%])[ \t\u00a0\u202f]*([:;!?%])"
)

# Existing guillemets spacing normalization.
_GUILLEMET_OPEN_FIX_RE: Final[re.Pattern[str]] = re.compile(r"«[ \t\u00a0\u202f]*")
_GUILLEMET_CLOSE_FIX_RE: Final[re.Pattern[str]] = re.compile(r"[ \t\u00a0\u202f]*»")

# Linter patterns (evaluated on text with protected spans masked by same-length filler).
_LINT_HIGH_PUNCT_RE: Final[re.Pattern[str]] = re.compile(
    r"(?P<prev>[^\s\(\[\{«:;!?%])(?P<space>[ \t\u00a0\u202f]*)(?P<punct>[:;!?%])"
)
_LINT_GUILLEMET_OPEN_RE: Final[re.Pattern[str]] = re.compile(r"«(?!\u202f)")
_LINT_GUILLEMET_CLOSE_RE: Final[re.Pattern[str]] = re.compile(r"(?<!\u202f)»")
_LINT_ANGLO_DECIMAL_RE: Final[re.Pattern[str]] = re.compile(r"(?<![\w.])\d+\.\d+(?![\w.])")


@dataclass(frozen=True, slots=True)
class TypographyIssue:
    """Single French micro-typography lint finding."""

    rule: str
    message: str
    index: int
    excerpt: str

    def __str__(self) -> str:
        return f"[{self.rule}@{self.index}] {self.message} ({self.excerpt!r})"


def _protect_spans(text: str) -> tuple[str, dict[str, str]]:
    """Replace URLs, DOIs, and clock timestamps with neutral alphanumeric tokens."""
    placeholders: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        token = f"XPROTECTEDSPAN{len(placeholders)}X"
        placeholders[token] = match.group(0)
        return token

    return _PROTECTED_SPAN_RE.sub(_replace, text), placeholders


def _restore_spans(text: str, placeholders: dict[str, str]) -> str:
    for token, original in placeholders.items():
        text = text.replace(token, original)
    return text


def _mask_spans_same_length(text: str) -> str:
    """Mask URLs, DOIs, and timestamps with same-length safe chars to preserve indices."""
    return _PROTECTED_SPAN_RE.sub(lambda m: "x" * len(m.group(0)), text)


def _excerpt_around(text: str, index: int, radius: int = 12) -> str:
    start = max(0, index - radius)
    end = min(len(text), index + radius)
    return text[start:end]


def quote_fr(text: str) -> str:
    """Wrap a French passage in Imprimerie nationale guillemets (`«\\u202F...\\u202F»`)."""
    cleaned = text.strip().strip('"\u00ab\u00bb').strip()
    formatted = format_french_typography(cleaned, convert_straight_quotes=False)
    return f"{GUILLEMET_OPEN}{NNBSP}{formatted}{NNBSP}{GUILLEMET_CLOSE}"


def apply_french_guillemets(text: str) -> str:
    """Convert paired straight double quotes to `«\\u202F...\\u202F»` and normalize spacing."""
    protected, placeholders = _protect_spans(text)
    converted = _STRAIGHT_QUOTES_RE.sub(
        lambda m: f"{GUILLEMET_OPEN}{NNBSP}{m.group(1).strip()}{NNBSP}{GUILLEMET_CLOSE}",
        protected,
    )
    converted = _GUILLEMET_OPEN_FIX_RE.sub(f"{GUILLEMET_OPEN}{NNBSP}", converted)
    converted = _GUILLEMET_CLOSE_FIX_RE.sub(f"{NNBSP}{GUILLEMET_CLOSE}", converted)
    return _restore_spans(converted, placeholders)


def format_french_typography(text: str, *, convert_straight_quotes: bool = True) -> str:
    """Normalize French micro-typography while preserving URLs, DOIs, and timestamps.

    Applies:
    1. Optional conversion of paired straight quotes `"..."` into `«\\u202F...\\u202F»`.
    2. Narrow no-break space (`\\u202F`) inside existing French guillemets.
    3. Narrow no-break space (`\\u202F`) before `:`, `;`, `!`, `?`, and `%`.
    """
    if not text:
        return text

    protected, placeholders = _protect_spans(text)
    result = protected
    if convert_straight_quotes:
        result = _STRAIGHT_QUOTES_RE.sub(
            lambda m: f"{GUILLEMET_OPEN}{NNBSP}{m.group(1).strip()}{NNBSP}{GUILLEMET_CLOSE}",
            result,
        )
    result = _GUILLEMET_OPEN_FIX_RE.sub(f"{GUILLEMET_OPEN}{NNBSP}", result)
    result = _GUILLEMET_CLOSE_FIX_RE.sub(f"{NNBSP}{GUILLEMET_CLOSE}", result)
    result = _HIGH_PUNCT_FIX_RE.sub(f"{NNBSP}\\1", result)
    return _restore_spans(result, placeholders)


def _group_thousands_fr(integer_digits: str) -> str:
    """Insert narrow no-break spaces every 3 digits from the right."""
    chunks: list[str] = []
    idx = len(integer_digits)
    while idx > 0:
        start = max(0, idx - 3)
        chunks.append(integer_digits[start:idx])
        idx = start
    return NNBSP.join(reversed(chunks))


def format_french_number(
    value: int | float | Decimal,
    decimals: int | None = None,
    *,
    signed: bool = False,
) -> str:
    """Format a number with French thousands grouping (`\\u202F`) and decimal comma.

    Examples:
        >>> format_french_number(1234567)
        '1\\u202f234\\u202f567'
        >>> format_french_number(1234.56, decimals=1)
        '1\\u202f234,6'
        >>> format_french_number(2.5, signed=True)
        '+2,5'
    """
    if isinstance(value, bool):
        raise TypeError("Boolean values are not valid numeric inputs")

    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        raise ValueError(f"Non-finite float cannot be formatted: {value!r}")

    dec = Decimal(str(value)) if not isinstance(value, Decimal) else value
    if not dec.is_finite():
        raise ValueError(f"Non-finite Decimal cannot be formatted: {value!r}")

    is_negative = dec < 0
    abs_dec = abs(dec)

    if decimals is not None:
        if decimals < 0:
            raise ValueError(f"decimals must be >= 0, got {decimals}")
        raw = f"{abs_dec:.{decimals}f}"
    elif isinstance(value, int):
        raw = f"{int(abs_dec):d}"
    else:
        raw = format(abs_dec, "f")

    if "." in raw:
        int_part, frac_part = raw.split(".", 1)
        formatted = f"{_group_thousands_fr(int_part)},{frac_part}"
    else:
        formatted = _group_thousands_fr(raw)

    # Avoid '-0' or '-0,0' after rounding small negative values to zero.
    is_zero = set(formatted.replace(NNBSP, "").replace(",", "")) == {"0"}
    if is_negative and not is_zero:
        return f"-{formatted}"
    if signed and not is_zero:
        return f"+{formatted}"
    return formatted


def format_french_percent(
    value: int | float | Decimal,
    decimals: int = 1,
    *,
    signed: bool = False,
) -> str:
    """Format a percentage-point value (e.g. `24.5` -> `'24,5\\u202f%'`)."""
    num_str = format_french_number(value, decimals=decimals, signed=signed)
    return f"{num_str}{NNBSP}%"


def check_french_typography(text: str) -> list[TypographyIssue]:
    """Lint French text against Imprimerie nationale micro-typography conventions.

    Checks:
    - `high_punctuation_space`: `:`, `;`, `!`, `?`, `%` must be preceded by `\\u202F`.
    - `straight_double_quotes`: straight `"` should be replaced by `«\\u202F...\\u202F»`.
    - `guillemet_open_space`: `«` must be followed by `\\u202F`.
    - `guillemet_close_space`: `»` must be preceded by `\\u202F`.
    - `anglo_decimal`: decimal points (e.g. `2.5`) should use a French comma (`2,5`).

    URLs, DOIs, and clock timestamps (`HH:MM`) are safely ignored.
    """
    if not text:
        return []

    masked = _mask_spans_same_length(text)
    issues: list[TypographyIssue] = []

    for match in _LINT_HIGH_PUNCT_RE.finditer(masked):
        space = match.group("space")
        punct = match.group("punct")
        if space != NNBSP:
            idx = match.start("punct")
            issues.append(
                TypographyIssue(
                    rule="high_punctuation_space",
                    message=f"Expected narrow no-break space (\\u202F) before '{punct}'",
                    index=idx,
                    excerpt=_excerpt_around(text, idx),
                )
            )

    for idx, ch in enumerate(masked):
        if ch == '"':
            issues.append(
                TypographyIssue(
                    rule="straight_double_quotes",
                    message=(
                        "Use French guillemets («\\u202F...\\u202F») instead of straight quotes"
                    ),
                    index=idx,
                    excerpt=_excerpt_around(text, idx),
                )
            )

    for match in _LINT_GUILLEMET_OPEN_RE.finditer(masked):
        idx = match.start()
        issues.append(
            TypographyIssue(
                rule="guillemet_open_space",
                message="Opening guillemet '«' must be followed by \\u202F",
                index=idx,
                excerpt=_excerpt_around(text, idx),
            )
        )

    for match in _LINT_GUILLEMET_CLOSE_RE.finditer(masked):
        idx = match.start()
        issues.append(
            TypographyIssue(
                rule="guillemet_close_space",
                message="Closing guillemet '»' must be preceded by \\u202F",
                index=idx,
                excerpt=_excerpt_around(text, idx),
            )
        )

    for match in _LINT_ANGLO_DECIMAL_RE.finditer(masked):
        idx = match.start()
        issues.append(
            TypographyIssue(
                rule="anglo_decimal",
                message=f"Use French decimal comma instead of period in '{match.group(0)}'",
                index=idx,
                excerpt=_excerpt_around(text, idx),
            )
        )

    issues.sort(key=lambda issue: (issue.index, issue.rule))
    return issues


def is_valid_french_typography(text: str) -> bool:
    """Return True if `text` has zero French micro-typography lint issues."""
    return not check_french_typography(text)


__all__ = [
    "GUILLEMET_CLOSE",
    "GUILLEMET_OPEN",
    "HIGH_PUNCTUATION",
    "NBSP",
    "NNBSP",
    "TypographyIssue",
    "apply_french_guillemets",
    "check_french_typography",
    "format_french_number",
    "format_french_percent",
    "format_french_typography",
    "is_valid_french_typography",
    "quote_fr",
]
