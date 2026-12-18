"""YouTube TV debate & interview ingestion and deterministic caption verification (D37).

Implements the two-stage media verification protocol from `docs/methodology.md` §4 & D37:
1. Structured prompt & JSON schema generation for **Gemini native multimodal YouTube URL
   analysis** (capturing speech, speaker attribution, on-screen visual figures, and timestamps).
2. Deterministic **`yt-dlp` caption retrieval & transcript verification** (VTT and JSON3
   parsers + normalized French fuzzy quote alignment) to eliminate timestamp drift and
   prevent misquoting, producing canonical `?t=<sec>s` links and zero-cookie
   `youtube-nocookie.com/embed/<id>?start=<sec>` facade URLs.
"""

from __future__ import annotations

import difflib
import html
import json
import math
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final, Literal
from urllib.parse import parse_qs, urlparse

import httpx
import yt_dlp

from french_elections.config import CORE_DOMAINS, YOUTUBE_CURATED_CHANNELS
from french_elections.schemas import ClaimType
from french_elections.typography import format_french_typography

DEFAULT_MAX_DRIFT_SEC: Final[float] = 10.0
DEFAULT_MIN_SIMILARITY: Final[float] = 0.72
DEFAULT_CAPTION_TIMEOUT_SEC: Final[float] = 15.0

_YOUTUBE_ID_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS: Final[frozenset[str]] = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }
)
_YOUTU_BE_HOSTS: Final[frozenset[str]] = frozenset({"youtu.be", "www.youtu.be"})

_VTT_TIMESTAMP_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<start>(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s*-->\s*"
    r"(?P<end>(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})(?:\s+.*)?$"
)
_VTT_TAG_RE: Final[re.Pattern[str]] = re.compile(r"<[^>]+>")
_NON_ALNUM_RE: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9]+")

# Official YouTube display names / live-verified handles mapped to canonical names
# (aligned with `config.YOUTUBE_CURATED_CHANNELS` and `data/raw/youtube_channel_roster.json`).
_CURATED_CHANNEL_ALIASES: Final[dict[str, str]] = {
    "france 2": "France 2",
    "france2": "France 2",
    "france tv": "France 2",
    "francetv": "France 2",
    "franceinfo": "France 2",
    "tf1": "TF1",
    "tf1 info": "TF1",
    "tf1info": "TF1",
    "france inter": "France Inter",
    "franceinter": "France Inter",
    "bfmtv": "BFMTV",
    "bfm tv": "BFMTV",
    "bfm": "BFMTV",
    "lci": "LCI",
    "lci la chaine info": "LCI",
    "public senat": "Public Sénat",
    "publicsenat": "Public Sénat",
    "lcp": "LCP",
    "lcp assemblee nationale": "LCP",
    "lcpassembleenationale": "LCP",
    "lcp an": "LCP",
    "hugodecrypte": "HugoDécrypte",
    "hugo decrypte": "HugoDécrypte",
    "hugodecrypte actus du jour": "HugoDécrypte",
    "hugodecrypteactus": "HugoDécrypte",
    "hugodecrypte grands formats": "HugoDécrypte",
    "hugodecryptegrandsformats": "HugoDécrypte",
    "thinkerview": "Thinkerview",
    # Extended 16-channel balanced roster from `data/raw/youtube_channel_roster.json` (D37)
    "backseat": "Backseat",
    "backseat fr": "Backseat",
    "le monde": "Le Monde",
    "lemondefr": "Le Monde",
    "mediapart": "Mediapart",
    "le figaro": "Le Figaro",
    "lefigaro": "Le Figaro",
    "europe 1": "Europe 1",
    "europe1": "Europe 1",
    "cnews": "CNEWS",
    "cnewsofficiel": "CNEWS",
}

# Known handle-collision traps verified live on 2026-12-15:
# `@CNEWS` belongs to an unrelated Taiwanese outlet (French CNEWS is `@CNEWSofficiel`).
_DISALLOWED_HANDLE_TRAPS: Final[frozenset[str]] = frozenset({"@cnews"})


class CaptionNotFoundError(LookupError):
    """Raised when no matching YouTube caption track is available for the requested language."""


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    """Single timed caption cue parsed from VTT or JSON3 subtitles.

    Attributes:
        start_sec: Cue start timestamp in seconds.
        end_sec: Cue end timestamp in seconds.
        text: Cleaned UTF-8 caption text.
    """

    start_sec: float
    end_sec: float
    text: str

    @property
    def duration_sec(self) -> float:
        """Duration of the segment in seconds (non-negative)."""
        return max(0.0, self.end_sec - self.start_sec)


@dataclass(frozen=True, slots=True)
class TranscriptVerificationResult:
    """Deterministic verification outcome for a claimed YouTube quote and timestamp (D37).

    Attributes:
        verified: ``True`` iff the quote matched above threshold AND timestamp drift is
            within ``max_drift_sec``.
        quote_matched: ``True`` iff the normalized quote matched the transcript above
            ``min_similarity``.
        within_drift_tolerance: ``True`` iff ``drift_sec <= max_drift_sec``.
        claimed_timestamp_sec: Timestamp initially reported by multimodal extraction.
        verified_timestamp_sec: Exact start timestamp of the matched transcript window,
            or ``None`` if the quote could not be matched.
        verified_end_sec: End timestamp of the matched transcript window, or ``None``.
        drift_sec: Absolute drift ``|verified_timestamp_sec - claimed_timestamp_sec|`` in
            seconds, or ``None`` if unmatched.
        signed_drift_sec: Signed drift ``verified_timestamp_sec - claimed_timestamp_sec``,
            or ``None`` if unmatched.
        max_drift_sec: Configured drift tolerance in seconds.
        similarity_score: Combined normalized fuzzy similarity score in ``[0.0, 1.0]``.
        token_overlap_score: Token overlap recall/F1 score in ``[0.0, 1.0]``.
        matched_text_fr: Verbatim text of the matched caption window.
        matched_segment_indices: Inclusive ``(start_idx, end_idx)`` into ``segments``,
            or ``None`` if unmatched.
        video_id: Optional 11-character YouTube video ID.
        timestamped_url: Canonical ``https://www.youtube.com/watch?v=<id>&t=<sec>s`` URL
            when ``video_id`` and ``verified_timestamp_sec`` are available.
        nocookie_embed_url: Zero-cookie facade embed URL
            ``https://www.youtube-nocookie.com/embed/<id>?start=<sec>`` when available.
        failure_reason: Machine-readable reason if ``verified`` is ``False``
            (``"empty_transcript"``, ``"empty_quote"``, ``"quote_not_found"``,
            or ``"timestamp_drift_exceeded"``), else ``None``.
    """

    verified: bool
    quote_matched: bool
    within_drift_tolerance: bool
    claimed_timestamp_sec: float
    verified_timestamp_sec: float | None
    verified_end_sec: float | None
    drift_sec: float | None
    signed_drift_sec: float | None
    max_drift_sec: float
    similarity_score: float
    token_overlap_score: float
    matched_text_fr: str
    matched_segment_indices: tuple[int, int] | None
    video_id: str | None = None
    timestamped_url: str | None = None
    nocookie_embed_url: str | None = None
    failure_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the verification result into a JSON-ready dictionary."""
        return {
            "verified": self.verified,
            "quote_matched": self.quote_matched,
            "within_drift_tolerance": self.within_drift_tolerance,
            "claimed_timestamp_sec": self.claimed_timestamp_sec,
            "verified_timestamp_sec": self.verified_timestamp_sec,
            "verified_end_sec": self.verified_end_sec,
            "drift_sec": self.drift_sec,
            "signed_drift_sec": self.signed_drift_sec,
            "max_drift_sec": self.max_drift_sec,
            "similarity_score": self.similarity_score,
            "token_overlap_score": self.token_overlap_score,
            "matched_text_fr": self.matched_text_fr,
            "matched_segment_indices": (
                list(self.matched_segment_indices)
                if self.matched_segment_indices is not None
                else None
            ),
            "video_id": self.video_id,
            "timestamped_url": self.timestamped_url,
            "nocookie_embed_url": self.nocookie_embed_url,
            "failure_reason": self.failure_reason,
        }


# ---------------------------------------------------------------------------
# Video ID parsing & zero-cookie URL builders
# ---------------------------------------------------------------------------


def extract_youtube_video_id(url: str) -> str:
    """Extract and validate an 11-character YouTube video ID from a YouTube URL.

    Supported URL forms:
    - ``https://www.youtube.com/watch?v=<id>`` (and ``m.youtube.com`` / ``music.youtube.com``)
    - ``https://youtu.be/<id>``
    - ``https://www.youtube.com/live/<id>``
    - ``https://www.youtube.com/shorts/<id>``
    - ``https://www.youtube.com/embed/<id>`` and ``https://www.youtube-nocookie.com/embed/<id>``

    Args:
        url: YouTube video URL string.

    Returns:
        Validated 11-character YouTube video ID.

    Raises:
        ValueError: If ``url`` is not a recognized YouTube video URL or lacks a valid ID.
    """
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("YouTube URL cannot be empty")

    if "://" not in cleaned:
        candidate_prefix = cleaned.split("/", 1)[0].lower()
        if candidate_prefix in _YOUTUBE_HOSTS or candidate_prefix in _YOUTU_BE_HOSTS:
            cleaned = f"https://{cleaned}"
        else:
            raise ValueError(f"Unsupported or invalid YouTube URL: {url!r}")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"YouTube URL must use http or https scheme, got {parsed.scheme!r}")

    host = (parsed.hostname or "").lower()
    path_parts = [part for part in parsed.path.split("/") if part]
    video_id: str | None = None

    if host in _YOUTU_BE_HOSTS:
        if path_parts:
            video_id = path_parts[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path in ("/watch", "/watch/"):
            v_params = parse_qs(parsed.query).get("v")
            if v_params:
                video_id = v_params[0]
        elif len(path_parts) >= 2 and path_parts[0] in ("live", "shorts", "embed", "v"):
            video_id = path_parts[1]
    else:
        raise ValueError(f"URL host {host!r} is not an official YouTube domain")

    if not video_id or not _YOUTUBE_ID_RE.match(video_id):
        raise ValueError(f"Could not extract a valid 11-character YouTube video ID from {url!r}")
    return video_id


def _resolve_video_id(video_id_or_url: str) -> str:
    """Accept either an 11-character YouTube video ID or a full YouTube URL."""
    cleaned = video_id_or_url.strip()
    if _YOUTUBE_ID_RE.match(cleaned):
        return cleaned
    return extract_youtube_video_id(cleaned)


def build_timestamped_youtube_url(video_id_or_url: str, start_seconds: int | float) -> str:
    """Build a canonical timestamped YouTube watch URL (`?v=<id>&t=<sec>s`).

    Uses ``floor`` on fractional seconds (clamped to ``>= 0``) so playback always starts
    at or immediately before the verified spoken quote.
    """
    if isinstance(start_seconds, bool) or math.isnan(start_seconds) or math.isinf(start_seconds):
        raise ValueError(f"Invalid start_seconds: {start_seconds!r}")
    vid = _resolve_video_id(video_id_or_url)
    sec = max(0, int(math.floor(start_seconds)))
    return f"https://www.youtube.com/watch?v={vid}&t={sec}s"


def build_nocookie_embed_url(video_id_or_url: str, start_seconds: int | float) -> str:
    """Build a zero-cookie click-to-load facade URL (`youtube-nocookie.com/embed/<id>?start=<sec>`).

    Compliant with D30 / D37 / Architecture §2.2 privacy-by-design facade requirements.
    """
    if isinstance(start_seconds, bool) or math.isnan(start_seconds) or math.isinf(start_seconds):
        raise ValueError(f"Invalid start_seconds: {start_seconds!r}")
    vid = _resolve_video_id(video_id_or_url)
    sec = max(0, int(math.floor(start_seconds)))
    return f"https://www.youtube-nocookie.com/embed/{vid}?start={sec}"


# ---------------------------------------------------------------------------
# Balanced curated broadcast & interview channel roster (D37)
# ---------------------------------------------------------------------------


def _normalize_channel_key(name: str) -> str:
    """Normalize channel name or handle for accent- and punctuation-insensitive lookup."""
    stripped = name.strip().lstrip("@")
    decomposed = unicodedata.normalize("NFKD", stripped)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = _NON_ALNUM_RE.sub(" ", ascii_folded.lower()).strip()
    return " ".join(cleaned.split())


def canonicalize_curated_channel(
    channel_name: str,
    *,
    extra_channels: Sequence[str] = (),
) -> str | None:
    """Return the canonical curated channel name if ``channel_name`` is in the roster, else None.

    Explicitly rejects known handle-collision traps (e.g. ``@CNEWS``, which belongs to an
    unrelated Taiwanese outlet; French CNEWS is ``@CNEWSofficiel``).
    """
    raw_stripped = channel_name.strip().lower()
    if raw_stripped in _DISALLOWED_HANDLE_TRAPS:
        return None

    key = _normalize_channel_key(channel_name)
    if not key:
        return None

    # Check config canonical roster directly first
    for canonical in YOUTUBE_CURATED_CHANNELS:
        if _normalize_channel_key(canonical) == key:
            return canonical

    if key in _CURATED_CHANNEL_ALIASES:
        return _CURATED_CHANNEL_ALIASES[key]

    for extra in extra_channels:
        if _normalize_channel_key(extra) == key:
            return extra.strip()

    return None


def is_channel_in_curated_roster(
    channel_name: str,
    *,
    extra_channels: Sequence[str] = (),
) -> bool:
    """Return ``True`` if ``channel_name`` belongs to the curated balanced YouTube roster (D37).

    Args:
        channel_name: Channel display name or YouTube handle (e.g. ``"Public Sénat"``,
            ``"@FranceInter"``, ``"HugoDécrypte - Actus du jour"``).
        extra_channels: Optional additional approved channel names for an election cycle.

    Returns:
        ``True`` if matched to the curated roster, otherwise ``False``.
    """
    return canonicalize_curated_channel(channel_name, extra_channels=extra_channels) is not None


# ---------------------------------------------------------------------------
# Gemini native multimodal YouTube extraction prompt & schema (D37)
# ---------------------------------------------------------------------------


def build_gemini_youtube_extraction_prompt(
    video_url: str,
    channel_name: str,
    expected_speakers: Sequence[str],
    video_date: date | str,
) -> dict[str, Any]:
    """Build a structured Gemini native multimodal YouTube extraction specification (D37).

    Generates both the multimodal instructions (audio speech + speaker attribution +
    on-screen chyrons/charts + exact timestamps) and a strict JSON Schema payload for
    structured output that feeds directly into deterministic ``yt-dlp`` verification.

    Args:
        video_url: Full YouTube URL of the debate, broadcast replay, or interview.
        channel_name: Broadcast or interview channel name.
        expected_speakers: Expected candidate/journalist names appearing in the video.
        video_date: Broadcast or publication date (``datetime.date`` or ISO ``YYYY-MM-DD``).

    Returns:
        Dictionary containing ``video_id``, ``video_url``, ``channel_name``,
        ``is_curated_channel``, ``video_date``, ``expected_speakers``,
        ``system_instruction``, ``user_prompt``, and ``response_json_schema``.

    Raises:
        ValueError: If ``video_url`` or ``video_date`` is invalid or ``channel_name`` is blank.
    """
    video_id = extract_youtube_video_id(video_url)
    cleaned_channel = channel_name.strip()
    if not cleaned_channel:
        raise ValueError("channel_name must be non-empty")

    if isinstance(video_date, date):
        iso_date = video_date.isoformat()
    else:
        iso_date = date.fromisoformat(video_date.strip()).isoformat()

    speakers = [s.strip() for s in expected_speakers if s.strip()]
    canonical_channel = canonicalize_curated_channel(cleaned_channel) or cleaned_channel
    curated = is_channel_in_curated_roster(cleaned_channel)

    speakers_block = ", ".join(speakers) if speakers else "Non spécifiés (identifier à l'écran)"
    claim_type_values = [ct.value for ct in ClaimType]

    system_instruction = format_french_typography(
        "Tu es un analyste factuel multimodal pour le projet scientifique indépendant "
        "«\u202fFrance 2027 — Bas les masques\u202f». "
        "Analyse la vidéo YouTube fournie (piste audio française ET éléments visuels à l'écran : "
        "bandeaux, graphiques, chiffres incrustés, cartons d'identification des intervenants). "
        "Extrais uniquement les déclarations vérifiables ou structurantes formulées mot pour mot "
        "en français, avec horodatage exact en secondes. "
        "Ne paraphrase jamais une citation : chaque verbatim_quote_fr sera vérifié de façon "
        "déterministe contre les sous-titres yt-dlp (tolérance de dérive ≤ 10 s). "
        "Respecte strictement le schéma JSON fourni et reste rigoureusement neutre.",
        convert_straight_quotes=False,
    )

    user_prompt = format_french_typography(
        f"Analyse la vidéo YouTube suivante selon le protocole D37 :\n"
        f"- URL : https://www.youtube.com/watch?v={video_id}\n"
        f"- Chaîne : {canonical_channel} "
        f"({'roster équilibré validé' if curated else 'hors roster principal — à vérifier'})\n"
        f"- Date de diffusion : {iso_date}\n"
        f"- Intervenants attendus : {speakers_block}\n\n"
        "Instructions d'extraction :\n"
        "1. Attribue chaque déclaration au bon intervenant en croisant voix et bandeau à l'écran.\n"
        "2. Copie la citation française exacte mot à mot (`verbatim_quote_fr`) sans résumer.\n"
        "3. Indique le début exact (`timestamp_seconds`) et la fin (`end_timestamp_seconds`) "
        "en secondes entières.\n"
        "4. Transcris dans `on_screen_figures` tout chiffre ou graphique affiché à l'écran "
        "pendant la déclaration.\n"
        "5. Classe chaque déclaration dans l'un des 8 domaines de politique publique et l'un "
        "des 4 types épistémiques (`empirical_fact`, `causal_policy`, "
        "`fiscal_legal_feasibility`, `normative_value`).\n"
        "6. Rédige une proposition empirique neutre (`neutral_proposition_fr`) sans mentionner "
        "le nom du candidat ni de son parti.",
        convert_straight_quotes=False,
    )

    response_json_schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["video_id", "channel_name", "video_date", "extracted_claims"],
        "properties": {
            "video_id": {
                "type": "string",
                "pattern": r"^[A-Za-z0-9_-]{11}$",
                "description": "11-character YouTube video identifier.",
            },
            "channel_name": {"type": "string", "minLength": 1},
            "video_date": {
                "type": "string",
                "format": "date",
                "description": "ISO 8601 broadcast date (YYYY-MM-DD).",
            },
            "extracted_claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "speaker_name",
                        "verbatim_quote_fr",
                        "timestamp_seconds",
                        "domain",
                        "claim_type",
                        "neutral_proposition_fr",
                    ],
                    "properties": {
                        "speaker_name": {"type": "string", "minLength": 1},
                        "verbatim_quote_fr": {
                            "type": "string",
                            "minLength": 10,
                            "description": "Exact spoken French quote verified against captions.",
                        },
                        "timestamp_seconds": {
                            "type": "integer",
                            "minimum": 0,
                            "description": "Start second of the quote in the video.",
                        },
                        "end_timestamp_seconds": {
                            "type": "integer",
                            "minimum": 0,
                            "description": "End second of the quote in the video.",
                        },
                        "domain": {
                            "type": "string",
                            "enum": list(CORE_DOMAINS),
                        },
                        "claim_type": {
                            "type": "string",
                            "enum": claim_type_values,
                        },
                        "neutral_proposition_fr": {
                            "type": "string",
                            "minLength": 10,
                            "description": "Candidate-masked neutral empirical proposition in FR.",
                        },
                        "on_screen_figures": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Numbers, charts, or chyrons displayed on screen.",
                        },
                        "visual_context_fr": {
                            "type": "string",
                            "description": "Brief description of on-screen visual cues.",
                        },
                        "speaker_confidence": {
                            "type": "number",
                            "minimum": 0.0,
                            "maximum": 1.0,
                        },
                    },
                },
            },
        },
    }

    return {
        "video_id": video_id,
        "video_url": f"https://www.youtube.com/watch?v={video_id}",
        "channel_name": canonical_channel,
        "is_curated_channel": curated,
        "video_date": iso_date,
        "expected_speakers": speakers,
        "system_instruction": system_instruction,
        "user_prompt": user_prompt,
        "response_json_schema": response_json_schema,
    }


# ---------------------------------------------------------------------------
# VTT & JSON3 subtitle parsers + mockable yt-dlp caption wrapper
# ---------------------------------------------------------------------------


def _parse_vtt_timestamp(raw: str) -> float:
    """Convert a WebVTT timestamp (`HH:MM:SS.mmm` or `MM:SS.mmm`) into seconds."""
    cleaned = raw.strip().replace(",", ".")
    parts = cleaned.split(":")
    if len(parts) == 3:
        hours, minutes, seconds = int(parts[0]), int(parts[1]), float(parts[2])
        return round(hours * 3600 + minutes * 60 + seconds, 3)
    if len(parts) == 2:
        minutes, seconds = int(parts[0]), float(parts[1])
        return round(minutes * 60 + seconds, 3)
    raise ValueError(f"Malformed WebVTT timestamp: {raw!r}")


def _clean_caption_line(line: str) -> str:
    """Strip WebVTT inline timing/style tags and unescape HTML entities."""
    without_tags = _VTT_TAG_RE.sub("", line)
    unescaped = html.unescape(without_tags).replace("\u00a0", " ")
    return " ".join(unescaped.split()).strip()


def parse_vtt_segments(vtt_content: str) -> list[TranscriptSegment]:
    """Parse a WebVTT subtitle string into chronological ``TranscriptSegment`` items.

    Handles ``WEBVTT`` headers, ``NOTE`` / ``STYLE`` metadata blocks, inline YouTube
    karaoke timing tags (``<00:01:02.300><c>``), HTML entities, and YouTube rolling
    auto-caption line overlap deduplication.

    Args:
        vtt_content: Raw UTF-8 WebVTT text.

    Returns:
        List of cleaned ``TranscriptSegment`` entries sorted by start timestamp.
    """
    if not vtt_content or not vtt_content.strip():
        return []

    normalized = vtt_content.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n{2,}", normalized.strip())

    segments: list[TranscriptSegment] = []
    prev_lines: list[str] = []

    for block in blocks:
        raw_lines = [line.strip() for line in block.split("\n") if line.strip()]
        if not raw_lines:
            continue
        header = raw_lines[0].upper()
        if header.startswith(("WEBVTT", "NOTE", "STYLE", "REGION", "KIND:", "LANGUAGE:")):
            continue

        ts_idx: int | None = None
        ts_match: re.Match[str] | None = None
        for idx, line in enumerate(raw_lines):
            match = _VTT_TIMESTAMP_LINE_RE.match(line)
            if match:
                ts_idx = idx
                ts_match = match
                break

        if ts_idx is None or ts_match is None:
            continue

        start_sec = _parse_vtt_timestamp(ts_match.group("start"))
        end_sec = _parse_vtt_timestamp(ts_match.group("end"))
        payload_lines = [_clean_caption_line(line) for line in raw_lines[ts_idx + 1 :]]
        payload_lines = [line for line in payload_lines if line]
        if not payload_lines:
            continue

        # Deduplicate YouTube rolling 2-line auto-caption cues where line 1 repeats
        # the previous cue's trailing line or a 10ms transition repeats the whole cue.
        deduped_lines = list(payload_lines)
        if prev_lines:
            if deduped_lines == prev_lines or " ".join(deduped_lines) == " ".join(prev_lines):
                continue
            if len(deduped_lines) >= 2 and deduped_lines[0] == prev_lines[-1]:
                deduped_lines = deduped_lines[1:]

        text = " ".join(deduped_lines).strip()
        if not text:
            continue

        segments.append(TranscriptSegment(start_sec=start_sec, end_sec=end_sec, text=text))
        prev_lines = payload_lines

    segments.sort(key=lambda seg: (seg.start_sec, seg.end_sec))
    return segments


def parse_json3_segments(json3_payload: str | Mapping[str, Any]) -> list[TranscriptSegment]:
    """Parse YouTube's ``json3`` timed-text format into ``TranscriptSegment`` items.

    Args:
        json3_payload: Raw JSON string or decoded dictionary with an ``events`` array.

    Returns:
        List of cleaned ``TranscriptSegment`` entries sorted by start timestamp.

    Raises:
        ValueError: If ``json3_payload`` is not valid JSON or lacks a valid object root.
    """
    if isinstance(json3_payload, str):
        if not json3_payload.strip():
            return []
        try:
            data = json.loads(json3_payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid json3 subtitle payload: {exc}") from exc
    else:
        data = json3_payload

    if not isinstance(data, Mapping):
        raise ValueError("json3 subtitle payload must be a JSON object")

    events = data.get("events")
    if not isinstance(events, list):
        return []

    raw_parsed: list[tuple[float, float | None, str]] = []
    for event in events:
        if not isinstance(event, Mapping):
            continue
        segs = event.get("segs")
        if not isinstance(segs, list):
            continue
        t_start_ms = event.get("tStartMs")
        if t_start_ms is None:
            continue

        joined = "".join(str(seg.get("utf8", "")) for seg in segs if isinstance(seg, Mapping))
        cleaned = _clean_caption_line(joined.replace("\n", " "))
        if not cleaned:
            continue

        start_sec = round(float(t_start_ms) / 1000.0, 3)
        dur_ms = event.get("dDurationMs")
        end_sec = round((float(t_start_ms) + float(dur_ms)) / 1000.0, 3) if dur_ms else None
        raw_parsed.append((start_sec, end_sec, cleaned))

    segments: list[TranscriptSegment] = []
    for idx, (start_sec, end_sec, text) in enumerate(raw_parsed):
        if end_sec is None:
            if idx + 1 < len(raw_parsed) and raw_parsed[idx + 1][0] > start_sec:
                end_sec = raw_parsed[idx + 1][0]
            else:
                end_sec = round(start_sec + 2.0, 3)
        segments.append(TranscriptSegment(start_sec=start_sec, end_sec=end_sec, text=text))

    segments.sort(key=lambda seg: (seg.start_sec, seg.end_sec))
    return segments


def _select_caption_track(
    tracks_by_lang: Mapping[str, Sequence[Mapping[str, Any]]] | None,
    lang: str,
    preferred_format: Literal["json3", "vtt"],
    *,
    prefer_orig: bool = False,
) -> Mapping[str, Any] | None:
    """Pick the highest-priority caption track matching ``lang`` and ``preferred_format``.

    When ``prefer_orig=True`` (for YouTube ``automatic_captions``), prioritizes
    ``<lang>-orig`` (original-language ASR speech, verified on French TV replays) ahead
    of generic ``<lang>`` and regional variants like ``<lang>-FR``.
    """
    if not tracks_by_lang:
        return None

    target = lang.lower()
    orig_keys: list[str] = []
    exact_keys: list[str] = []
    regional_keys: list[str] = []

    for key in tracks_by_lang:
        lowered = key.lower()
        if lowered == f"{target}-orig":
            orig_keys.append(key)
        elif lowered == target:
            exact_keys.append(key)
        elif lowered.startswith(f"{target}-") or lowered.startswith(f"{target}_"):
            regional_keys.append(key)

    candidate_keys = (
        [*orig_keys, *exact_keys, *regional_keys]
        if prefer_orig
        else [*exact_keys, *regional_keys, *orig_keys]
    )

    format_order = ("json3", "vtt") if preferred_format == "json3" else ("vtt", "json3")
    for key in candidate_keys:
        tracks = tracks_by_lang.get(key) or []
        for ext in format_order:
            for track in tracks:
                if str(track.get("ext", "")).lower() == ext and track.get("url"):
                    return track
    return None


def fetch_ytdlp_captions(
    video_url: str,
    lang: str = "fr",
    *,
    preferred_format: Literal["json3", "vtt"] = "json3",
    allow_auto_captions: bool = True,
    http_client: httpx.Client | None = None,
    ydl_factory: Callable[[dict[str, Any]], Any] | None = None,
) -> list[TranscriptSegment]:
    """Retrieve and parse French (or specified language) YouTube captions via ``yt-dlp``.

    Prefers human-authored ``subtitles`` (e.g. ``fr-FR`` on BFMTV) over
    ``automatic_captions`` (preferring ``fr-orig`` original-language ASR tracks).
    Channels that disable YouTube captions (such as ``@FranceInter``) raise
    ``CaptionNotFoundError`` so callers can trigger Gemini audio / Whisper ASR fallback.
    Both ``ydl_factory`` (defaulting to ``yt_dlp.YoutubeDL``) and ``http_client``
    (defaulting to ``httpx.Client``) are injectable for 100% offline mocking.

    Args:
        video_url: Full YouTube video URL.
        lang: ISO 639-1 language code (default ``"fr"``).
        preferred_format: Preferred subtitle wire format (``"json3"`` or ``"vtt"``).
        allow_auto_captions: Whether to fall back to YouTube automatic captions.
        http_client: Optional injected ``httpx.Client`` (mockable via ``respx``).
        ydl_factory: Optional callable returning a context-manager compatible with
            ``yt_dlp.YoutubeDL``.

    Returns:
        Chronological list of ``TranscriptSegment`` entries.

    Raises:
        ValueError: If ``video_url`` is not a valid YouTube URL.
        CaptionNotFoundError: If no usable caption track exists for ``lang``.
    """
    extract_youtube_video_id(video_url)

    ydl_opts: dict[str, Any] = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": allow_auto_captions,
        "subtitleslangs": [lang],
        "quiet": True,
        "no_warnings": True,
    }
    factory = ydl_factory or yt_dlp.YoutubeDL
    with factory(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=False) or {}

    track = _select_caption_track(
        info.get("subtitles"), lang, preferred_format, prefer_orig=False
    )
    if track is None and allow_auto_captions:
        track = _select_caption_track(
            info.get("automatic_captions"), lang, preferred_format, prefer_orig=True
        )

    if track is None:
        raise CaptionNotFoundError(
            f"No {lang!r} caption track (json3/vtt) found for YouTube URL: {video_url}"
        )

    track_url = str(track["url"])
    track_ext = str(track.get("ext", preferred_format)).lower()

    owns_client = http_client is None
    client = http_client or httpx.Client(
        timeout=DEFAULT_CAPTION_TIMEOUT_SEC,
        follow_redirects=True,
    )
    try:
        response = client.get(track_url)
        response.raise_for_status()
        raw_body = response.text
    finally:
        if owns_client:
            client.close()

    if track_ext == "json3":
        return parse_json3_segments(raw_body)
    return parse_vtt_segments(raw_body)


# ---------------------------------------------------------------------------
# Deterministic French transcript fuzzy matching & timestamp verification (D37)
# ---------------------------------------------------------------------------


def normalize_french_for_matching(text: str) -> str:
    """Normalize French text for accent-, punctuation-, and spacing-tolerant matching.

    Handles French ligatures (``œ`` -> ``oe``, ``æ`` -> ``ae``), percent variants
    (``%`` / ``pour cent`` -> ``pourcent``), typographic apostrophes, guillemets,
    narrow no-break spaces, and diacritics.
    """
    if not text:
        return ""
    folded = text.replace("œ", "oe").replace("Œ", "oe").replace("æ", "ae").replace("Æ", "ae")
    folded = folded.replace("%", " pourcent ")
    decomposed = unicodedata.normalize("NFKD", folded)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = ascii_only.lower()
    lowered = re.sub(r"\bpour\s+cent\b", "pourcent", lowered)
    cleaned = _NON_ALNUM_RE.sub(" ", lowered)
    return " ".join(cleaned.split())


def _score_window_against_quote(
    norm_quote: str,
    quote_tokens: list[str],
    win_tokens: list[str],
) -> tuple[float, float]:
    """Compute ``(combined_similarity, token_overlap)`` between quote and candidate window.

    When a single caption cue is much longer than the target quote, evaluates the best
    contiguous sub-span of tokens inside the window so verbatim excerpts nested inside
    longer cues are not unfairly penalized.
    """
    if not quote_tokens or not win_tokens:
        return 0.0, 0.0

    q_len = len(quote_tokens)
    if len(win_tokens) <= q_len + 3:
        best_span = win_tokens
    else:
        quote_set = set(quote_tokens)
        best_span = win_tokens[:q_len]
        best_span_score = -1.0
        span_len = min(len(win_tokens), q_len + 2)
        for start in range(0, len(win_tokens) - q_len + 1):
            candidate = win_tokens[start : min(len(win_tokens), start + span_len)]
            overlap = sum(1 for tok in candidate if tok in quote_set)
            if overlap == 0:
                continue
            cand_str = " ".join(candidate)
            ratio = difflib.SequenceMatcher(None, norm_quote, cand_str).ratio()
            if ratio > best_span_score:
                best_span_score = ratio
                best_span = candidate

    span_str = " ".join(best_span)
    char_ratio = difflib.SequenceMatcher(None, norm_quote, span_str).ratio()

    # Multiset-aware token overlap F1 (handles repeated French articles/prepositions fairly).
    q_counts: dict[str, int] = {}
    for tok in quote_tokens:
        q_counts[tok] = q_counts.get(tok, 0) + 1
    w_counts: dict[str, int] = {}
    for tok in best_span:
        w_counts[tok] = w_counts.get(tok, 0) + 1

    shared = sum(min(count, w_counts.get(tok, 0)) for tok, count in q_counts.items())
    recall = shared / len(quote_tokens)
    precision = shared / len(best_span)
    denom = recall + precision
    token_f1 = (2.0 * recall * precision / denom) if denom > 0 else 0.0

    combined = 0.6 * char_ratio + 0.4 * token_f1
    return round(combined, 4), round(token_f1, 4)


def verify_quote_against_transcript(
    quote_fr: str,
    claimed_timestamp_sec: float,
    segments: Sequence[TranscriptSegment],
    max_drift_sec: float = DEFAULT_MAX_DRIFT_SEC,
    *,
    video_id: str | None = None,
    video_url: str | None = None,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
) -> TranscriptVerificationResult:
    """Verify a claimed French YouTube quote & timestamp against parsed captions (D37).

    Scans contiguous subtitle windows using normalized French fuzzy matching
    (``difflib.SequenceMatcher`` + multiset token overlap F1), determines the exact
    verified start timestamp, measures timestamp drift against ``claimed_timestamp_sec``,
    and formats both the canonical watch URL (``?t=<sec>s``) and zero-cookie facade URL
    (``youtube-nocookie.com/embed/<id>?start=<sec>``).

    Args:
        quote_fr: Claimed verbatim French quote to verify.
        claimed_timestamp_sec: Timestamp (in seconds) proposed by multimodal extraction.
        segments: Chronological list of ``TranscriptSegment`` cues from VTT/JSON3.
        max_drift_sec: Maximum allowed timestamp drift in seconds (default ``10.0``).
        video_id: Optional 11-character YouTube video ID for URL generation.
        video_url: Optional YouTube URL (used to extract ``video_id`` if omitted).
        min_similarity: Minimum combined similarity threshold in ``[0, 1]`` (default ``0.72``).

    Returns:
        ``TranscriptVerificationResult`` detailing verification status, drift, matched
        verbatim window, and formatted YouTube / nocookie URLs.

    Raises:
        ValueError: If ``max_drift_sec < 0``, ``claimed_timestamp_sec < 0``, or an
            invalid ``video_id`` / ``video_url`` is supplied.
    """
    if isinstance(claimed_timestamp_sec, bool) or not isinstance(
        claimed_timestamp_sec, (int, float)
    ):
        raise TypeError(
            "claimed_timestamp_sec must be a finite non-negative number, "
            f"got {type(claimed_timestamp_sec).__name__}"
        )
    if not math.isfinite(claimed_timestamp_sec) or claimed_timestamp_sec < 0:
        raise ValueError(
            f"claimed_timestamp_sec must be finite and >= 0, got {claimed_timestamp_sec!r}"
        )

    if isinstance(max_drift_sec, bool) or not isinstance(max_drift_sec, (int, float)):
        raise TypeError(
            "max_drift_sec must be a finite non-negative number, "
            f"got {type(max_drift_sec).__name__}"
        )
    if not math.isfinite(max_drift_sec) or max_drift_sec < 0:
        raise ValueError(f"max_drift_sec must be finite and >= 0, got {max_drift_sec!r}")

    if isinstance(min_similarity, bool) or not isinstance(min_similarity, (int, float)):
        raise TypeError(
            "min_similarity must be a finite number in [0, 1], "
            f"got {type(min_similarity).__name__}"
        )
    if not math.isfinite(min_similarity) or not (0.0 <= min_similarity <= 1.0):
        raise ValueError(f"min_similarity must be finite and within [0, 1], got {min_similarity!r}")

    resolved_vid: str | None = None
    if video_url is not None:
        resolved_vid = extract_youtube_video_id(video_url)
    elif video_id is not None:
        resolved_vid = _resolve_video_id(video_id)

    norm_quote = normalize_french_for_matching(quote_fr)
    quote_tokens = norm_quote.split()

    if not quote_tokens:
        return TranscriptVerificationResult(
            verified=False,
            quote_matched=False,
            within_drift_tolerance=False,
            claimed_timestamp_sec=float(claimed_timestamp_sec),
            verified_timestamp_sec=None,
            verified_end_sec=None,
            drift_sec=None,
            signed_drift_sec=None,
            max_drift_sec=float(max_drift_sec),
            similarity_score=0.0,
            token_overlap_score=0.0,
            matched_text_fr="",
            matched_segment_indices=None,
            video_id=resolved_vid,
            failure_reason="empty_quote",
        )

    if not segments:
        return TranscriptVerificationResult(
            verified=False,
            quote_matched=False,
            within_drift_tolerance=False,
            claimed_timestamp_sec=float(claimed_timestamp_sec),
            verified_timestamp_sec=None,
            verified_end_sec=None,
            drift_sec=None,
            signed_drift_sec=None,
            max_drift_sec=float(max_drift_sec),
            similarity_score=0.0,
            token_overlap_score=0.0,
            matched_text_fr="",
            matched_segment_indices=None,
            video_id=resolved_vid,
            failure_reason="empty_transcript",
        )

    seg_tokens_list = [normalize_french_for_matching(seg.text).split() for seg in segments]
    content_tokens = {tok for tok in quote_tokens if len(tok) >= 3} or set(quote_tokens)

    candidate_starts = [
        idx
        for idx, toks in enumerate(seg_tokens_list)
        if content_tokens.intersection(toks)
    ]
    if not candidate_starts:
        candidate_starts = list(range(len(segments)))

    max_window_tokens = max(12, int(len(quote_tokens) * 2.5) + 6)
    max_window_segs = min(len(segments), max(8, len(quote_tokens)))

    best_similarity = -1.0
    best_overlap = 0.0
    best_rank_key: tuple[float, float] = (-1.0, float("-inf"))
    best_bounds: tuple[int, int] | None = None

    for start_idx in candidate_starts:
        accum_tokens: list[str] = []
        end_limit = min(len(segments), start_idx + max_window_segs)
        for end_idx in range(start_idx, end_limit):
            accum_tokens.extend(seg_tokens_list[end_idx])
            if not accum_tokens:
                continue

            sim, overlap = _score_window_against_quote(norm_quote, quote_tokens, accum_tokens)
            # Penalize extraneous words/segments so tight verbatim windows always beat
            # bloated windows that merely wrap the same quote with surrounding filler.
            excess_segs = max(0, (end_idx - start_idx))
            excess_tokens = max(0, len(accum_tokens) - len(quote_tokens))
            adjusted = sim - 0.006 * excess_tokens - 0.002 * excess_segs
            drift = abs(segments[start_idx].start_sec - claimed_timestamp_sec)

            # Near-tie resolution (within 0.005) favors the occurrence closest to claimed timestamp.
            is_better = (
                best_bounds is None
                or adjusted > best_rank_key[0] + 0.005
                or (abs(adjusted - best_rank_key[0]) <= 0.005 and -drift > best_rank_key[1])
            )

            if is_better:
                best_similarity = sim
                best_overlap = overlap
                best_rank_key = (adjusted, -drift)
                best_bounds = (start_idx, end_idx)

            if len(accum_tokens) >= max_window_tokens:
                break

    if best_bounds is None or best_similarity < min_similarity:
        matched_excerpt = (
            " ".join(segments[k].text for k in range(best_bounds[0], best_bounds[1] + 1))
            if best_bounds is not None
            else ""
        )
        return TranscriptVerificationResult(
            verified=False,
            quote_matched=False,
            within_drift_tolerance=False,
            claimed_timestamp_sec=float(claimed_timestamp_sec),
            verified_timestamp_sec=None,
            verified_end_sec=None,
            drift_sec=None,
            signed_drift_sec=None,
            max_drift_sec=float(max_drift_sec),
            similarity_score=max(0.0, best_similarity),
            token_overlap_score=best_overlap,
            matched_text_fr=matched_excerpt,
            matched_segment_indices=None,
            video_id=resolved_vid,
            failure_reason="quote_not_found",
        )

    start_idx, end_idx = best_bounds
    verified_start = round(float(segments[start_idx].start_sec), 3)
    verified_end = round(float(segments[end_idx].end_sec), 3)
    signed_drift = round(verified_start - float(claimed_timestamp_sec), 3)
    abs_drift = round(abs(signed_drift), 3)
    within_drift = abs_drift <= max_drift_sec
    verified = within_drift

    matched_text = " ".join(segments[k].text for k in range(start_idx, end_idx + 1)).strip()
    timestamped_url = (
        build_timestamped_youtube_url(resolved_vid, verified_start) if resolved_vid else None
    )
    nocookie_url = (
        build_nocookie_embed_url(resolved_vid, verified_start) if resolved_vid else None
    )

    return TranscriptVerificationResult(
        verified=verified,
        quote_matched=True,
        within_drift_tolerance=within_drift,
        claimed_timestamp_sec=float(claimed_timestamp_sec),
        verified_timestamp_sec=verified_start,
        verified_end_sec=verified_end,
        drift_sec=abs_drift,
        signed_drift_sec=signed_drift,
        max_drift_sec=float(max_drift_sec),
        similarity_score=best_similarity,
        token_overlap_score=best_overlap,
        matched_text_fr=matched_text,
        matched_segment_indices=(start_idx, end_idx),
        video_id=resolved_vid,
        timestamped_url=timestamped_url,
        nocookie_embed_url=nocookie_url,
        failure_reason=None if verified else "timestamp_drift_exceeded",
    )


__all__ = [
    "CaptionNotFoundError",
    "DEFAULT_CAPTION_TIMEOUT_SEC",
    "DEFAULT_MAX_DRIFT_SEC",
    "DEFAULT_MIN_SIMILARITY",
    "TranscriptSegment",
    "TranscriptVerificationResult",
    "build_gemini_youtube_extraction_prompt",
    "build_nocookie_embed_url",
    "build_timestamped_youtube_url",
    "canonicalize_curated_channel",
    "extract_youtube_video_id",
    "fetch_ytdlp_captions",
    "is_channel_in_curated_roster",
    "normalize_french_for_matching",
    "parse_json3_segments",
    "parse_vtt_segments",
    "verify_quote_against_transcript",
]
