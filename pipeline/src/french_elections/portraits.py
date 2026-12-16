"""Parameterized editorial portrait-processing engine for France 2027 — Bas les masques.

Implements the prestige-press monochrome portraiture pipeline specified in
``docs/design-taste-research.md`` (§5, §7) and ``docs/decisions.md`` (``D19``,
``D39``):

* Deterministic square eye-line framing and luminance-based chiaroscuro
  normalization for strict visual parity across all candidates.
* Three selectable printmaking screen algorithms: 45° copperplate engraving
  crosshatch (``"copperplate"``), ordered stipple halftone dithering
  (``"stipple"``), and fine-grain stone lithograph (``"lithograph"``).
* Calibrated duotone ink-on-paper RGB mapping across all three Phase 0 v2
  editorial palettes (``enquete``, ``revue``, ``instrument``), plus full
  parameter overrides.
* Pure-SVG **Engraved Archival Guilloché Seals** for *Mode Masqué* (``D39``)
  and zero-photo fallback — guaranteeing zero synthetic cartoon faces and zero
  candidate identity leakage.
* Polite, cache-backed Wikimedia Commons ``imageinfo`` portrait fetching
  (testable offline via injectable HTTP transport) and credit manifest
  generation.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import urllib.parse
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol, TypedDict
from xml.sax.saxutils import escape as xml_escape

import numpy as np
from PIL import Image, ImageOps

__all__ = [
    "DEFAULT_WIKIMEDIA_USER_AGENT",
    "EngravingMode",
    "HttpTransport",
    "PortraitCreditEntry",
    "PortraitStylePreset",
    "RenderResult",
    "STYLE_PRESETS",
    "WikimediaFetchResult",
    "build_credit_manifest",
    "build_wikimedia_imageinfo_url",
    "extract_imageinfo_asset_url",
    "fetch_wikimedia_portrait",
    "get_style_preset",
    "hex_to_rgb",
    "parse_wikimedia_commons_file",
    "process_portrait_image",
    "render_guilloche_seal_for_preset",
    "render_guilloche_seal_svg",
    "render_portrait_file",
    "svg_to_data_uri",
]

EngravingMode = Literal["copperplate", "stipple", "lithograph"]

DEFAULT_WIKIMEDIA_USER_AGENT = (
    "FrenchElections2027Bot/0.1 "
    "(https://github.com/french-elections; editorial portrait pipeline; Python/urllib)"
)

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_VALID_ENGRAVING_MODES: frozenset[str] = frozenset(
    {"copperplate", "stipple", "lithograph"}
)
_SUPPORTED_FORMATS: frozenset[str] = frozenset({"WEBP", "PNG", "JPEG"})
_WIKIMEDIA_API_ENDPOINT = "https://commons.wikimedia.org/w/api.php"
_ALLOWED_WIKIMEDIA_SUFFIXES = (".wikimedia.org", ".wikipedia.org")
_FILE_NAMESPACE_PREFIXES = ("file:", "fichier:", "image:")

_MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/tiff": ".tif",
}

# Standard normalized 8x8 Bayer ordered-dither threshold matrix in [0, 1).
_BAYER_8X8: np.ndarray = (
    np.array(
        [
            [0, 32, 8, 40, 2, 34, 10, 42],
            [48, 16, 56, 24, 50, 18, 58, 26],
            [12, 44, 4, 36, 14, 46, 6, 38],
            [60, 28, 52, 20, 62, 30, 54, 22],
            [3, 35, 11, 43, 1, 33, 9, 41],
            [51, 19, 59, 27, 49, 17, 57, 25],
            [15, 47, 7, 39, 13, 45, 5, 37],
            [63, 31, 55, 23, 61, 29, 53, 21],
        ],
        dtype=np.float64,
    )
    + 0.5
) / 64.0


class HttpTransport(Protocol):
    """Protocol for an injectable HTTP GET transport callable.

    Used by :func:`fetch_wikimedia_portrait` so production runs can use the
    default ``urllib`` transport while unit tests inject deterministic offline
    mocks.
    """

    def __call__(
        self,
        url: str,
        headers: Mapping[str, str],
        timeout: float,
    ) -> bytes:
        """Fetch raw response bytes for ``url``.

        Args:
            url: Fully qualified HTTP(S) URL to request.
            headers: Request headers (always includes a polite ``User-Agent``).
            timeout: Request timeout in seconds.

        Returns:
            Raw response body bytes.
        """


class RenderResult(TypedDict):
    """Structured metadata returned by :func:`render_portrait_file`."""

    input_path: str
    output_path: str
    preset: str
    engraving_mode: EngravingMode
    format: str
    width: int
    height: int
    bytes_size: int
    sha256: str


class WikimediaFetchResult(TypedDict):
    """Structured metadata returned by :func:`fetch_wikimedia_portrait`."""

    source_url: str
    file_title: str | None
    imageinfo_api_url: str | None
    resolved_image_url: str | None
    cache_key: str
    cached_path: str | None
    content_sha256: str | None
    bytes_size: int | None
    mime: str | None
    user_agent: str
    cache_hit: bool
    dry_run: bool


def _validate_hex_color(value: str, field_name: str) -> str:
    """Validate that ``value`` is a 6-digit ``#RRGGBB`` hex color string."""
    if not isinstance(value, str) or not _HEX_COLOR_RE.match(value):
        raise ValueError(
            f"{field_name} must be a 6-digit hex color (#RRGGBB), got {value!r}."
        )
    return value


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert a ``#RRGGBB`` hex color string to an ``(R, G, B)`` tuple.

    Args:
        hex_color: Six-digit hex color string prefixed with ``#``.

    Returns:
        Tuple of integers ``(r, g, b)`` each in ``0..255``.

    Raises:
        ValueError: If ``hex_color`` is not formatted as ``#RRGGBB``.
    """
    _validate_hex_color(hex_color, "hex_color")
    return (
        int(hex_color[1:3], 16),
        int(hex_color[3:5], 16),
        int(hex_color[5:7], 16),
    )


def _mix_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    """Blend two ``#RRGGBB`` colors linearly (``weight_b`` in ``[0, 1]``)."""
    ra, ga, ba = hex_to_rgb(hex_a)
    rb, gb, bb = hex_to_rgb(hex_b)
    w = min(max(weight_b, 0.0), 1.0)
    r = round(ra * (1.0 - w) + rb * w)
    g = round(ga * (1.0 - w) + gb * w)
    b = round(ba * (1.0 - w) + bb * w)
    return f"#{r:02X}{g:02X}{b:02X}"


@dataclass(frozen=True)
class PortraitStylePreset:
    """Parameterized style preset for editorial printmaking portrait plates.

    Attributes:
        name: Canonical preset identifier (e.g. ``"enquete"``, ``"revue"``,
            ``"instrument"``).
        paper_hex: Primary archival paper ground hex color (``#RRGGBB``).
        ink_hex: Primary dark print ink hex color (``#RRGGBB``).
        accent_hex: Single editorial accent hex color for archival seals
            (``#RRGGBB``).
        vellum_hex: Optional secondary paper/vellum ground hex color used in
            *Mode Masqué* (e.g. ``#EFEAE0`` for *La Revue*). Defaults to
            ``None``, falling back to ``paper_hex``.
        size_px: Square output dimension in pixels (default ``220``).
        eye_line_ratio: Target vertical ratio of the subject's eye line in the
            cropped square plate (default ``0.36`` from top edge).
        engraving_mode: Printmaking screen algorithm: ``"copperplate"``,
            ``"stipple"``, or ``"lithograph"``.
        contrast: Chiaroscuro S-curve contrast strength (default ``1.28``).
        line_angle_deg: Primary engraving/halftone screen angle in degrees
            (default ``45.0``).
        line_pitch_px: Screen line or stipple dot period in pixels
            (default ``3.5``).
        hatch_strength: Screen modulation amplitude in ``[0.0, 1.0]``
            (default ``0.18``).
        paper_grain: Deterministic limestone grain amplitude for lithograph
            plates in ``[0.0, 0.5]`` (default ``0.035``).
        crosshatch: Whether copperplate mode adds subtle orthogonal secondary
            hatching in deep shadows (default ``True``).
        gamma: Optional post-S-curve tonal gamma adjustment (default ``1.0``).
        seed: Deterministic PRNG seed used by lithograph grain generation
            (default ``2027``).
    """

    name: str
    paper_hex: str
    ink_hex: str
    accent_hex: str
    vellum_hex: str | None = None
    size_px: int = 220
    eye_line_ratio: float = 0.36
    engraving_mode: EngravingMode = "copperplate"
    contrast: float = 1.28
    line_angle_deg: float = 45.0
    line_pitch_px: float = 3.5
    hatch_strength: float = 0.18
    paper_grain: float = 0.035
    crosshatch: bool = True
    gamma: float = 1.0
    seed: int = 2027

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Preset name must be non-empty.")
        _validate_hex_color(self.paper_hex, "paper_hex")
        _validate_hex_color(self.ink_hex, "ink_hex")
        _validate_hex_color(self.accent_hex, "accent_hex")
        if self.vellum_hex is not None:
            _validate_hex_color(self.vellum_hex, "vellum_hex")
        if self.size_px < 16:
            raise ValueError(f"size_px must be >= 16, got {self.size_px}.")
        if not (0.1 <= self.eye_line_ratio <= 0.9):
            raise ValueError(
                f"eye_line_ratio must be in [0.1, 0.9], got {self.eye_line_ratio}."
            )
        if self.engraving_mode not in _VALID_ENGRAVING_MODES:
            raise ValueError(
                f"engraving_mode must be one of {sorted(_VALID_ENGRAVING_MODES)}, "
                f"got {self.engraving_mode!r}."
            )
        if not (0.1 <= self.contrast <= 5.0):
            raise ValueError(
                f"contrast must be in [0.1, 5.0], got {self.contrast}."
            )
        if self.line_pitch_px <= 0.0:
            raise ValueError(
                f"line_pitch_px must be > 0, got {self.line_pitch_px}."
            )
        if not (0.0 <= self.hatch_strength <= 1.0):
            raise ValueError(
                f"hatch_strength must be in [0.0, 1.0], got {self.hatch_strength}."
            )
        if not (0.0 <= self.paper_grain <= 0.5):
            raise ValueError(
                f"paper_grain must be in [0.0, 0.5], got {self.paper_grain}."
            )
        if self.gamma <= 0.0:
            raise ValueError(f"gamma must be > 0, got {self.gamma}.")

    @property
    def masked_paper_hex(self) -> str:
        """Return the paper ground used for *Mode Masqué* guilloché seals."""
        return self.vellum_hex or self.paper_hex

    def with_overrides(self, **overrides: Any) -> PortraitStylePreset:
        """Return a new validated preset with selected fields overridden.

        Args:
            **overrides: Field keyword overrides accepted by
                :class:`PortraitStylePreset`.

        Returns:
            A new immutable :class:`PortraitStylePreset` instance.
        """
        return replace(self, **overrides)


@dataclass(frozen=True)
class PortraitCreditEntry:
    """Structured attribution record for a cleared candidate portrait.

    Attributes:
        candidate_id: Canonical candidate slug (e.g. ``"melenchon"``).
        name: Candidate full display name.
        author: Photographer or institutional copyright holder credit.
        license: SPDX or Wikimedia editorial license label (e.g.
            ``"CC BY-SA 4.0"``).
        source_url: Verifiable Wikimedia Commons or official source page URL.
        asset_path: Optional repository-relative rendered asset path.
        sha256: Optional SHA-256 checksum of the rendered asset file.
        preset: Optional preset name used to render the plate.
        engraving_mode: Optional engraving algorithm used to render the plate.
        width: Optional rendered pixel width.
        height: Optional rendered pixel height.
        license_url: Optional URL pointing to the full license text.
    """

    candidate_id: str
    name: str
    author: str
    license: str
    source_url: str
    asset_path: str | None = None
    sha256: str | None = None
    preset: str | None = None
    engraving_mode: EngravingMode | None = None
    width: int | None = None
    height: int | None = None
    license_url: str | None = None

    def to_manifest_dict(self) -> dict[str, Any]:
        """Serialize the credit record into a clean JSON-ready dictionary."""
        record: dict[str, Any] = {
            "candidate_id": self.candidate_id,
            "name": self.name,
            "author": self.author,
            "license": self.license,
            "source_url": self.source_url,
        }
        optional_fields: tuple[tuple[str, Any], ...] = (
            ("asset_path", self.asset_path),
            ("sha256", self.sha256),
            ("preset", self.preset),
            ("engraving_mode", self.engraving_mode),
            ("width", self.width),
            ("height", self.height),
            ("license_url", self.license_url),
        )
        for key, value in optional_fields:
            if value is not None:
                record[key] = value
        return record


STYLE_PRESETS: dict[str, PortraitStylePreset] = {
    # L'Enquête (v0.2.2): unified cool archival mist ground (#F8F9FA) across
    # both normal and Mode Masqué views for zero background tint shift.
    "enquete": PortraitStylePreset(
        name="enquete",
        paper_hex="#F8F9FA",
        vellum_hex="#F8F9FA",
        ink_hex="#161D24",
        accent_hex="#025E8A",
        size_px=220,
        eye_line_ratio=0.36,
        engraving_mode="copperplate",
        contrast=1.30,
        line_angle_deg=45.0,
        line_pitch_px=3.5,
        hatch_strength=0.18,
        paper_grain=0.03,
        crosshatch=True,
    ),
    "revue": PortraitStylePreset(
        name="revue",
        paper_hex="#F7F3EA",
        vellum_hex="#EFEAE0",
        ink_hex="#1A1815",
        accent_hex="#9B2226",
        size_px=220,
        eye_line_ratio=0.36,
        engraving_mode="copperplate",
        contrast=1.22,
        line_angle_deg=42.0,
        line_pitch_px=3.8,
        hatch_strength=0.16,
        paper_grain=0.04,
        crosshatch=True,
    ),
    "instrument": PortraitStylePreset(
        name="instrument",
        paper_hex="#FAFAF8",
        vellum_hex="#F1F0EC",
        ink_hex="#141413",
        accent_hex="#1D4A8A",
        size_px=220,
        eye_line_ratio=0.36,
        engraving_mode="copperplate",
        contrast=1.26,
        line_angle_deg=45.0,
        line_pitch_px=3.2,
        hatch_strength=0.15,
        paper_grain=0.025,
        crosshatch=True,
    ),
}


def get_style_preset(name: str, **overrides: Any) -> PortraitStylePreset:
    """Look up a built-in Phase 0 v2 preset by name with optional overrides.

    Args:
        name: Preset key (``"enquete"``, ``"revue"``, or ``"instrument"``).
        **overrides: Optional parameter overrides applied via
            :meth:`PortraitStylePreset.with_overrides`.

    Returns:
        The matching :class:`PortraitStylePreset` (with overrides applied if
        provided).

    Raises:
        KeyError: If ``name`` is not found in :data:`STYLE_PRESETS`.
    """
    key = name.strip().lower()
    if key not in STYLE_PRESETS:
        available = ", ".join(sorted(STYLE_PRESETS))
        raise KeyError(
            f"Unknown portrait preset {name!r}. Available presets: {available}."
        )
    preset = STYLE_PRESETS[key]
    return preset.with_overrides(**overrides) if overrides else preset


def _prepare_rgb_image(image: Image.Image, paper_rgb: tuple[int, int, int]) -> Image.Image:
    """Orient EXIF metadata and flatten alpha transparency onto paper ground."""
    oriented = ImageOps.exif_transpose(image)
    has_alpha = (
        oriented.mode in ("RGBA", "LA")
        or (oriented.mode == "P" and "transparency" in oriented.info)
    )
    if has_alpha:
        rgba = oriented.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (*paper_rgb, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return oriented.convert("RGB")


def _crop_eye_line_square(
    image: Image.Image,
    eye_line_ratio: float,
    focus_y: float,
    focus_x: float,
) -> Image.Image:
    """Crop the largest square centered horizontally on ``focus_x`` and aligned vertically.

    Places source coordinate ``focus_y * height`` as close as possible to
    ``eye_line_ratio * side`` in the resulting square crop without padding
    outside image boundaries.
    """
    width, height = image.size
    side = min(width, height)

    raw_left = round(focus_x * width - 0.5 * side)
    left = max(0, min(raw_left, width - side))

    raw_top = round(focus_y * height - eye_line_ratio * side)
    top = max(0, min(raw_top, height - side))

    return image.crop((left, top, left + side, top + side))


def _normalize_chiaroscuro(
    luminance: np.ndarray,
    contrast: float,
    gamma: float,
) -> np.ndarray:
    """Normalize dynamic range and apply a bounded chiaroscuro S-curve."""
    lum = np.clip(luminance, 0.0, 1.0)

    p_low, p_high = np.percentile(lum, (2.0, 98.0))
    span = float(p_high - p_low)
    if span >= 1e-4:
        stretched = np.clip((lum - p_low) / span, 0.0, 1.0)
        stretched = 0.03 + 0.94 * stretched
        lum = 0.85 * stretched + 0.15 * lum

    steepness = 3.2 * contrast
    s_min = 1.0 / (1.0 + math.exp(0.5 * steepness))
    s_max = 1.0 / (1.0 + math.exp(-0.5 * steepness))
    raw_sigmoid = 1.0 / (1.0 + np.exp(-steepness * (lum - 0.5)))
    curved = (raw_sigmoid - s_min) / (s_max - s_min)

    if gamma != 1.0:
        curved = np.power(np.clip(curved, 0.0, 1.0), gamma)

    return np.clip(curved, 0.0, 1.0)


def _box_blur_3x3(array: np.ndarray) -> np.ndarray:
    """Apply a deterministic 3x3 edge-padded mean filter using pure NumPy."""
    padded = np.pad(array, pad_width=1, mode="edge")
    return (
        padded[:-2, :-2]
        + padded[:-2, 1:-1]
        + padded[:-2, 2:]
        + padded[1:-1, :-2]
        + padded[1:-1, 1:-1]
        + padded[1:-1, 2:]
        + padded[2:, :-2]
        + padded[2:, 1:-1]
        + padded[2:, 2:]
    ) / 9.0


def _apply_copperplate_screen(
    lum: np.ndarray,
    preset: PortraitStylePreset,
) -> np.ndarray:
    """Modulate luminance with 45° copperplate burin lines and shadow crosshatch."""
    height, width = lum.shape
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)

    theta = math.radians(preset.line_angle_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)

    u = xx * cos_t + yy * sin_t
    v = -xx * sin_t + yy * cos_t

    # Subtle luminance-coupled phase bend mimics burin lines following facial contour.
    phase_warp = 0.35 * lum
    primary_wave = 0.5 + 0.5 * np.sin(
        (2.0 * math.pi / preset.line_pitch_px) * u + phase_warp
    )

    midtone_env = 4.0 * lum * (1.0 - lum)
    hatch_mod = (primary_wave - 0.5) * (0.35 + 0.65 * midtone_env)

    if preset.crosshatch:
        secondary_pitch = preset.line_pitch_px * 1.15
        secondary_wave = 0.5 + 0.5 * np.sin((2.0 * math.pi / secondary_pitch) * v)
        shadow_mask = np.power(np.clip((0.52 - lum) / 0.52, 0.0, 1.0), 1.4)
        hatch_mod = hatch_mod - 0.35 * shadow_mask * (1.0 - secondary_wave)

    amplitude = preset.hatch_strength * 1.45
    return np.clip(lum + amplitude * hatch_mod, 0.0, 1.0)


def _apply_stipple_screen(
    lum: np.ndarray,
    preset: PortraitStylePreset,
) -> np.ndarray:
    """Apply ordered stipple / hedcut halftone screen dithering."""
    height, width = lum.shape
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)

    theta = math.radians(preset.line_angle_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)

    u = xx * cos_t + yy * sin_t
    v = -xx * sin_t + yy * cos_t

    freq = 2.0 * math.pi / preset.line_pitch_px
    dot_screen = 0.5 + 0.25 * (np.cos(freq * u) + np.cos(freq * v))

    tiles_y = (height + 7) // 8
    tiles_x = (width + 7) // 8
    bayer = np.tile(_BAYER_8X8, (tiles_y, tiles_x))[:height, :width]

    threshold = 0.62 * dot_screen + 0.38 * bayer
    # Anti-aliased stipple step preserves facial clarity at circular compass scales.
    sharpness = 8.0 + 16.0 * preset.hatch_strength
    stipple = 1.0 / (1.0 + np.exp(-sharpness * (lum - threshold)))

    blend_weight = 0.62 + 0.30 * min(preset.hatch_strength * 2.5, 1.0)
    return np.clip(blend_weight * stipple + (1.0 - blend_weight) * lum, 0.0, 1.0)


def _apply_lithograph_screen(
    lum: np.ndarray,
    preset: PortraitStylePreset,
) -> np.ndarray:
    """Apply deterministic fine-grain limestone lithograph texture & crayon edge crispness."""
    height, width = lum.shape
    rng = np.random.default_rng(preset.seed)
    raw_noise = rng.standard_normal((height, width))
    # Correlate adjacent pixels gently so grain reads as stone tooth, not digital static.
    tooth = 0.55 * raw_noise + 0.45 * _box_blur_3x3(raw_noise)
    tooth_std = float(np.std(tooth))
    if tooth_std > 1e-8:
        tooth = tooth / tooth_std

    detail = lum - _box_blur_3x3(lum)
    midtone_env = 0.35 + 0.65 * (4.0 * lum * (1.0 - lum))
    grain_scale = preset.paper_grain * (1.0 + 1.6 * preset.hatch_strength)

    tone = lum + 0.22 * detail + grain_scale * midtone_env * tooth
    return np.clip(tone, 0.0, 1.0)


def process_portrait_image(
    image: Image.Image,
    preset: PortraitStylePreset,
    focus_y: float = 0.36,
    *,
    focus_x: float = 0.5,
) -> Image.Image:
    """Transform a raw portrait into a uniform monochrome printmaking plate.

    Pipeline stages:
        1. EXIF orientation normalization & alpha compositing onto ``paper_hex``.
        2. Deterministic square crop aligning ``focus_y`` to
           ``preset.eye_line_ratio``, resized with Lanczos filtering to
           ``preset.size_px × preset.size_px``.
        3. Rec. 709 luminance grayscale conversion.
        4. Robust dynamic-range parity normalization & chiaroscuro S-curve.
        5. Selectable printmaking screen modulation (``copperplate``,
           ``stipple``, or ``lithograph``).
        6. Strictly bounded duotone ink-on-paper RGB mapping.

    Args:
        image: Source Pillow image in any Pillow mode.
        preset: Style configuration governing dimensions, printmaking screen,
            and ink/paper palette.
        focus_y: Normalized vertical coordinate of the subject's eye line in
            the source image, in ``[0.0, 1.0]`` (default ``0.36``).
        focus_x: Optional normalized horizontal focal anchor in ``[0.0, 1.0]``
            (default ``0.5``).

    Returns:
        Processed square ``RGB`` Pillow image of size
        ``(preset.size_px, preset.size_px)`` with every pixel strictly bounded
        between ``preset.ink_hex`` and ``preset.paper_hex``.

    Raises:
        ValueError: If ``focus_y`` or ``focus_x`` falls outside ``[0.0, 1.0]``,
            or if ``image`` has zero width or height.
    """
    if not (0.0 <= focus_y <= 1.0):
        raise ValueError(f"focus_y must be in [0.0, 1.0], got {focus_y}.")
    if not (0.0 <= focus_x <= 1.0):
        raise ValueError(f"focus_x must be in [0.0, 1.0], got {focus_x}.")
    if image.width <= 0 or image.height <= 0:
        raise ValueError("Source image must have positive dimensions.")

    paper_rgb = hex_to_rgb(preset.paper_hex)
    ink_rgb = hex_to_rgb(preset.ink_hex)

    rgb_source = _prepare_rgb_image(image, paper_rgb)
    cropped = _crop_eye_line_square(
        rgb_source,
        eye_line_ratio=preset.eye_line_ratio,
        focus_y=focus_y,
        focus_x=focus_x,
    )
    resized = cropped.resize(
        (preset.size_px, preset.size_px),
        resample=Image.Resampling.LANCZOS,
    )

    arr = np.asarray(resized, dtype=np.float64) / 255.0
    lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    curved = _normalize_chiaroscuro(
        lum,
        contrast=preset.contrast,
        gamma=preset.gamma,
    )

    if preset.engraving_mode == "copperplate":
        tone = _apply_copperplate_screen(curved, preset)
    elif preset.engraving_mode == "stipple":
        tone = _apply_stipple_screen(curved, preset)
    else:
        tone = _apply_lithograph_screen(curved, preset)

    ink_vec = np.array(ink_rgb, dtype=np.float64)
    paper_vec = np.array(paper_rgb, dtype=np.float64)
    duotone = np.rint(ink_vec + tone[..., None] * (paper_vec - ink_vec))

    low_bound = np.minimum(ink_vec, paper_vec)
    high_bound = np.maximum(ink_vec, paper_vec)
    bounded = np.clip(duotone, low_bound, high_bound).astype(np.uint8)

    return Image.fromarray(bounded, mode="RGB")


def render_portrait_file(
    input_path: str | Path,
    output_path: str | Path,
    preset: PortraitStylePreset,
    fmt: str = "WEBP",
    quality: int = 88,
    *,
    focus_y: float = 0.36,
    focus_x: float = 0.5,
) -> RenderResult:
    """Process an image file on disk, write the rendered plate, and checksum it.

    Args:
        input_path: Path to the source portrait image.
        output_path: Destination path for the rendered portrait plate. Parent
            directories are created automatically.
        preset: Style configuration for rendering.
        fmt: Output image format (``"WEBP"``, ``"PNG"``, or ``"JPEG"``;
            default ``"WEBP"``).
        quality: Compression quality ``1..100`` for lossy formats (default
            ``88``).
        focus_y: Normalized vertical eye-line focal coordinate in ``[0.0, 1.0]``.
        focus_x: Normalized horizontal focal coordinate in ``[0.0, 1.0]``.

    Returns:
        Dictionary containing SHA-256 hex digest, dimensions, byte size,
        format, preset name, and resolved paths.

    Raises:
        ValueError: If ``fmt`` is unsupported or ``quality`` is outside
            ``1..100``.
        FileNotFoundError: If ``input_path`` does not exist.
    """
    normalized_fmt = fmt.strip().upper()
    if normalized_fmt == "JPG":
        normalized_fmt = "JPEG"
    if normalized_fmt not in _SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported output format {fmt!r}. Supported: {sorted(_SUPPORTED_FORMATS)}."
        )
    if not (1 <= quality <= 100):
        raise ValueError(f"quality must be in 1..100, got {quality}.")

    src = Path(input_path)
    dst = Path(output_path)

    with Image.open(src) as source_img:
        rendered = process_portrait_image(
            source_img,
            preset=preset,
            focus_y=focus_y,
            focus_x=focus_x,
        )

    buffer = io.BytesIO()
    save_kwargs: dict[str, Any]
    if normalized_fmt == "WEBP":
        save_kwargs = {"format": "WEBP", "quality": quality, "method": 6}
    elif normalized_fmt == "PNG":
        save_kwargs = {"format": "PNG", "optimize": True}
    else:
        save_kwargs = {"format": "JPEG", "quality": quality, "optimize": True}

    rendered.save(buffer, **save_kwargs)
    raw_bytes = buffer.getvalue()
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw_bytes)

    return RenderResult(
        input_path=str(src),
        output_path=str(dst),
        preset=preset.name,
        engraving_mode=preset.engraving_mode,
        format=normalized_fmt,
        width=rendered.width,
        height=rendered.height,
        bytes_size=len(raw_bytes),
        sha256=sha256_hex,
    )


def _build_guilloche_path(
    cx: float,
    cy: float,
    base_radius: float,
    amplitude: float,
    lobes: int,
    *,
    phase_rad: float = 0.0,
    steps: int = 192,
) -> str:
    """Compute a closed SVG path string for a sinusoidal guilloché rosette."""
    commands: list[str] = []
    for idx in range(steps + 1):
        angle = (idx / steps) * (2.0 * math.pi)
        radius = base_radius + math.sin(angle * lobes + phase_rad) * amplitude
        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius
        prefix = "M" if idx == 0 else "L"
        commands.append(f"{prefix}{x:.2f},{y:.2f}")
    return " ".join(commands) + " Z"


def render_guilloche_seal_svg(
    label: str,
    paper_hex: str,
    ink_hex: str,
    accent_hex: str,
    size: int = 120,
) -> str:
    """Render an Engraved Archival Guilloché Seal SVG for Mode Masqué or fallback.

    Designed for ``D39`` (*Mode Masqué*) and zero-photo fallback: produces
    concentric archival hairline rings, a 24-lobe sinusoidal copperplate
    guilloché rosette, subtle 45° diagonal etching patterns, and a centered
    high-contrast serif blind letter (``A``–``L``) or short monogram.

    To guarantee zero candidate identity leakage, ``label`` is restricted to
    1–3 non-whitespace characters and no candidate names, parties, or synthetic
    facial shapes are ever emitted.

    Args:
        label: Blind letter (e.g. ``"A"``–``"L"``) or 1–3 character monogram.
        paper_hex: Paper background hex color (``#RRGGBB``).
        ink_hex: Primary engraving ink hex color (``#RRGGBB``).
        accent_hex: Editorial accent hex color for cardinal registration marks
            (``#RRGGBB``).
        size: Rendered SVG width and height in pixels (default ``120``).

    Returns:
        Well-formed standalone UTF-8 SVG XML string.

    Raises:
        ValueError: If ``label`` is empty or longer than 3 characters, if any
            hex color is invalid, or if ``size < 16``.
    """
    clean_label = label.strip()
    if not clean_label or len(clean_label) > 3:
        raise ValueError(
            "Guilloché seal label must be 1 to 3 non-whitespace characters "
            f"(to prevent candidate identity leakage), got {label!r}."
        )
    _validate_hex_color(paper_hex, "paper_hex")
    _validate_hex_color(ink_hex, "ink_hex")
    _validate_hex_color(accent_hex, "accent_hex")
    if size < 16:
        raise ValueError(f"size must be >= 16, got {size}.")

    escaped_label = xml_escape(clean_label, {'"': "&quot;", "'": "&#39;"})
    edge_hex = _mix_hex(paper_hex, ink_hex, 0.08)
    rule_hex = _mix_hex(paper_hex, ink_hex, 0.68)
    hatch_hex = _mix_hex(paper_hex, ink_hex, 0.88)

    sig = hashlib.sha256(
        f"{clean_label}|{paper_hex}|{ink_hex}|{accent_hex}".encode()
    ).hexdigest()[:8]
    uid = f"seal_{sig}"

    font_size = 46 if len(clean_label) == 1 else 35 if len(clean_label) == 2 else 28
    rosette_primary = _build_guilloche_path(60.0, 60.0, 47.4, 1.4, 24)
    rosette_secondary = _build_guilloche_path(
        60.0, 60.0, 47.4, 1.05, 24, phase_rad=math.pi / 2.0
    )

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" '
            f'width="{size}" height="{size}" role="img" '
            f'aria-label="Sceau {escaped_label}">'
        ),
        "  <defs>",
        f'    <radialGradient id="{uid}_bg" cx="44%" cy="38%" r="64%">',
        f'      <stop offset="0%" stop-color="{paper_hex}"/>',
        f'      <stop offset="100%" stop-color="{edge_hex}"/>',
        "    </radialGradient>",
        (
            f'    <pattern id="{uid}_h1" width="5" height="5" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        ),
        (
            f'      <line x1="0" y1="0" x2="0" y2="5" stroke="{hatch_hex}" '
            f'stroke-width="0.65" stroke-opacity="0.13"/>'
        ),
        "    </pattern>",
        (
            f'    <pattern id="{uid}_h2" width="7" height="7" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">'
        ),
        (
            f'      <line x1="0" y1="0" x2="0" y2="7" stroke="{hatch_hex}" '
            f'stroke-width="0.50" stroke-opacity="0.075"/>'
        ),
        "    </pattern>",
        "  </defs>",
        f'  <rect width="120" height="120" fill="url(#{uid}_bg)"/>',
        f'  <circle cx="60" cy="60" r="52" fill="url(#{uid}_h1)"/>',
        f'  <circle cx="60" cy="60" r="43" fill="url(#{uid}_h2)"/>',
        (
            f'  <circle cx="60" cy="60" r="54.2" fill="none" stroke="{rule_hex}" '
            f'stroke-width="0.80" stroke-opacity="0.46"/>'
        ),
        (
            f'  <path d="{rosette_primary}" fill="none" stroke="{rule_hex}" '
            f'stroke-width="0.78" stroke-opacity="0.44"/>'
        ),
        (
            f'  <path d="{rosette_secondary}" fill="none" stroke="{rule_hex}" '
            f'stroke-width="0.52" stroke-opacity="0.28"/>'
        ),
        (
            f'  <circle cx="60" cy="60" r="43.2" fill="none" stroke="{rule_hex}" '
            f'stroke-width="0.72" stroke-opacity="0.34" stroke-dasharray="1.4 2.2"/>'
        ),
        (
            f'  <circle cx="60" cy="60" r="39.5" fill="none" stroke="{rule_hex}" '
            f'stroke-width="0.55" stroke-opacity="0.24"/>'
        ),
        (
            f'  <g stroke="{accent_hex}" stroke-width="1" '
            f'stroke-opacity="0.68" stroke-linecap="round">'
        ),
        '    <line x1="60" y1="7.5" x2="60" y2="12.5"/>',
        '    <line x1="60" y1="107.5" x2="60" y2="112.5"/>',
        '    <line x1="7.5" y1="60" x2="12.5" y2="60"/>',
        '    <line x1="107.5" y1="60" x2="112.5" y2="60"/>',
        "  </g>",
        f'  <g fill="{accent_hex}" fill-opacity="0.44">',
        '    <circle cx="24.6" cy="24.6" r="1.15"/>',
        '    <circle cx="95.4" cy="24.6" r="1.15"/>',
        '    <circle cx="24.6" cy="95.4" r="1.15"/>',
        '    <circle cx="95.4" cy="95.4" r="1.15"/>',
        "  </g>",
        (
            f'  <line x1="46" y1="86.5" x2="74" y2="86.5" stroke="{rule_hex}" '
            f'stroke-width="0.60" stroke-opacity="0.28"/>'
        ),
        (
            f'  <text x="60" y="61.5" text-anchor="middle" '
            f'dominant-baseline="central" '
            f"font-family=\"Spectral, Newsreader, 'Cormorant Garamond', Georgia, serif\" "
            f'font-size="{font_size}" font-weight="500" letter-spacing="0.02em" '
            f'fill="{ink_hex}">{escaped_label}</text>'
        ),
        "</svg>",
    ]
    return "\n".join(parts)


def render_guilloche_seal_for_preset(
    label: str,
    preset: PortraitStylePreset,
    *,
    masked: bool = True,
    size: int = 120,
) -> str:
    """Render a guilloché seal using a :class:`PortraitStylePreset` palette.

    Args:
        label: Blind letter or 1–3 character monogram.
        preset: Editorial preset supplying paper/vellum, ink, and accent colors.
        masked: When ``True`` (default), uses ``preset.masked_paper_hex``
            (e.g. warm vellum ``#EFEAE0`` for *La Revue*). When ``False``, uses
            ``preset.paper_hex``.
        size: Output SVG width/height in pixels.

    Returns:
        Well-formed standalone SVG XML string.
    """
    paper = preset.masked_paper_hex if masked else preset.paper_hex
    return render_guilloche_seal_svg(
        label=label,
        paper_hex=paper,
        ink_hex=preset.ink_hex,
        accent_hex=preset.accent_hex,
        size=size,
    )


def svg_to_data_uri(svg: str) -> str:
    """Encode an SVG XML string as a UTF-8 ``data:image/svg+xml`` URI.

    Args:
        svg: Standalone SVG document string.

    Returns:
        Percent-encoded data URI safe for ``<img>`` tags and CSS URLs.
    """
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(svg, safe="")


def _is_wikimedia_host(hostname: str | None) -> bool:
    """Return True if ``hostname`` is a Wikimedia or Wikipedia domain."""
    if not hostname:
        return False
    host = hostname.lower()
    return host in ("wikimedia.org", "wikipedia.org") or host.endswith(
        _ALLOWED_WIKIMEDIA_SUFFIXES
    )


def parse_wikimedia_commons_file(source_url: str) -> str:
    """Extract a canonical MediaWiki ``File:<name>`` title from a Commons URL.

    Supports standard ``/wiki/File:...``, French ``/wiki/Fichier:...``, and
    ``/w/index.php?title=File:...`` Wikimedia/Wikipedia URLs with arbitrary
    percent-encoded UTF-8 characters.

    Args:
        source_url: Wikimedia Commons or Wikipedia file description page URL.

    Returns:
        Normalized MediaWiki file title prefixed with ``"File:"``.

    Raises:
        ValueError: If ``source_url`` is not a valid Wikimedia file page URL.
    """
    parsed = urllib.parse.urlparse(source_url.strip())
    if parsed.scheme not in ("http", "https") or not _is_wikimedia_host(parsed.hostname):
        raise ValueError(
            f"Expected a Wikimedia/Wikipedia HTTP(S) URL, got {source_url!r}."
        )

    raw_title: str | None = None
    if parsed.path.startswith("/wiki/"):
        raw_title = urllib.parse.unquote(parsed.path[len("/wiki/") :])
    elif parsed.path.endswith("/index.php"):
        query = urllib.parse.parse_qs(parsed.query)
        titles = query.get("title")
        if titles:
            raw_title = urllib.parse.unquote(titles[0])

    if not raw_title:
        raise ValueError(
            f"Could not extract a Wikimedia File: title from URL {source_url!r}."
        )

    lowered = raw_title.lower()
    for prefix in _FILE_NAMESPACE_PREFIXES:
        if lowered.startswith(prefix):
            filename = raw_title[len(prefix) :].strip()
            if not filename:
                break
            normalized_name = filename.replace(" ", "_")
            return f"File:{normalized_name}"

    raise ValueError(
        f"URL does not reference a Wikimedia File:/Fichier: namespace: {source_url!r}."
    )


def build_wikimedia_imageinfo_url(
    file_title: str,
    *,
    thumb_width: int | None = None,
) -> str:
    """Construct a MediaWiki ``imageinfo`` API query URL for a Commons file.

    Args:
        file_title: Canonical MediaWiki file title (e.g.
            ``"File:Example.jpg"``).
        thumb_width: Optional thumbnail width in pixels (``iiurlwidth``) to
            request a resized master rather than a multi-megabyte raw original.

    Returns:
        Fully encoded Wikimedia Commons ``api.php`` query URL.

    Raises:
        ValueError: If ``file_title`` does not begin with ``"File:"`` or if
            ``thumb_width`` is non-positive.
    """
    clean_title = file_title.strip()
    if not clean_title.lower().startswith("file:") or len(clean_title) <= 5:
        raise ValueError(f"Expected a 'File:<name>' title, got {file_title!r}.")
    if thumb_width is not None and thumb_width <= 0:
        raise ValueError(f"thumb_width must be positive, got {thumb_width}.")

    params: dict[str, str] = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "titles": clean_title,
    }
    if thumb_width is not None:
        params["iiurlwidth"] = str(thumb_width)

    return f"{_WIKIMEDIA_API_ENDPOINT}?{urllib.parse.urlencode(params)}"


def extract_imageinfo_asset_url(api_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Extract resolved image asset URL and metadata from a MediaWiki API payload.

    Compatible with both ``formatversion=2`` (list of pages) and classic
    ``formatversion=1`` (dict keyed by page ID).

    Args:
        api_payload: Parsed JSON dictionary returned by Wikimedia's
            ``action=query&prop=imageinfo`` endpoint.

    Returns:
        Dictionary with keys ``image_url`` (preferring ``thumburl`` when
        present), ``canonical_url``, ``mime``, ``width``, and ``height``.

    Raises:
        ValueError: If the payload indicates a missing page or lacks
            ``imageinfo`` URL data.
    """
    query = api_payload.get("query")
    if not isinstance(query, Mapping):
        raise ValueError("MediaWiki imageinfo payload is missing 'query' object.")

    pages_raw = query.get("pages")
    if isinstance(pages_raw, list):
        pages = pages_raw
    elif isinstance(pages_raw, Mapping):
        pages = list(pages_raw.values())
    else:
        raise ValueError("MediaWiki imageinfo payload is missing 'pages'.")

    if not pages:
        raise ValueError("MediaWiki imageinfo payload returned zero pages.")

    page = pages[0]
    if not isinstance(page, Mapping) or page.get("missing"):
        raise ValueError("Wikimedia Commons file does not exist ('missing' page).")

    imageinfo = page.get("imageinfo")
    if not isinstance(imageinfo, list) or not imageinfo:
        raise ValueError("Wikimedia Commons page returned no 'imageinfo' records.")

    info = imageinfo[0]
    if not isinstance(info, Mapping):
        raise ValueError("Invalid 'imageinfo' record in MediaWiki response.")

    canonical_url = info.get("url")
    thumb_url = info.get("thumburl")
    image_url = thumb_url or canonical_url
    if not isinstance(image_url, str) or not image_url.startswith(("http://", "https://")):
        raise ValueError("MediaWiki 'imageinfo' response contains no valid image URL.")

    return {
        "image_url": image_url,
        "canonical_url": canonical_url if isinstance(canonical_url, str) else image_url,
        "mime": info.get("mime") if isinstance(info.get("mime"), str) else None,
        "width": info.get("thumbwidth") or info.get("width"),
        "height": info.get("thumbheight") or info.get("height"),
    }


def _default_http_transport(
    url: str,
    headers: Mapping[str, str],
    timeout: float,
) -> bytes:
    """Fetch bytes via Python stdlib ``urllib.request`` with explicit headers."""
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return bytes(response.read())


def _infer_extension(mime: str | None, url: str) -> str:
    """Infer a safe local cache file extension from MIME type or URL path."""
    if mime and mime.lower() in _MIME_TO_EXT:
        return _MIME_TO_EXT[mime.lower()]
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"):
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".bin"


def fetch_wikimedia_portrait(
    source_url: str,
    cache_dir: Path | str,
    user_agent: str = DEFAULT_WIKIMEDIA_USER_AGENT,
    *,
    dry_run: bool = False,
    transport: HttpTransport | None = None,
    timeout: float = 20.0,
    thumb_width: int | None = 800,
    force_refresh: bool = False,
) -> WikimediaFetchResult:
    """Resolve and cache a Wikimedia Commons portrait image politely.

    Accepts either a Wikimedia Commons ``File:`` / ``Fichier:`` description
    page URL (resolved via MediaWiki's ``imageinfo`` API) or a direct
    ``upload.wikimedia.org`` asset URL. Downloaded binaries are cached under
    ``cache_dir`` keyed by the SHA-256 digest of ``source_url`` alongside a
    JSON metadata sidecar so repeated runs make zero network requests.

    Args:
        source_url: Wikimedia Commons ``File:`` page URL or direct
            ``upload.wikimedia.org`` image URL.
        cache_dir: Local directory where downloaded portraits and sidecar
            metadata are stored.
        user_agent: Descriptive Wikimedia-compliant ``User-Agent`` header
            identifying the project.
        dry_run: If ``True``, resolve URLs and cache keys without executing
            any HTTP requests or writing to disk.
        transport: Optional injectable HTTP transport callable for offline
            testing or custom clients. Defaults to stdlib ``urllib.request``.
        timeout: HTTP timeout in seconds (default ``20.0``).
        thumb_width: Optional MediaWiki ``iiurlwidth`` thumbnail resolution
            hint (default ``800``; pass ``None`` for full original).
        force_refresh: If ``True``, bypass an existing local cache hit and
            re-fetch from upstream.

    Returns:
        :class:`WikimediaFetchResult` dictionary describing resolved URLs,
        cache path, content SHA-256 digest, and cache-hit / dry-run flags.

    Raises:
        ValueError: If ``user_agent`` is empty or ``source_url`` is not a
            recognized Wikimedia file or upload URL.
    """
    clean_ua = user_agent.strip()
    if not clean_ua:
        raise ValueError(
            "A descriptive, non-empty Wikimedia User-Agent string is required."
        )

    clean_url = source_url.strip()
    parsed = urllib.parse.urlparse(clean_url)
    if parsed.scheme not in ("http", "https") or not _is_wikimedia_host(parsed.hostname):
        raise ValueError(
            f"Expected a Wikimedia/Wikipedia HTTP(S) URL, got {source_url!r}."
        )

    is_direct_upload = (parsed.hostname or "").lower() == "upload.wikimedia.org"
    file_title: str | None = None
    imageinfo_api_url: str | None = None
    if not is_direct_upload:
        file_title = parse_wikimedia_commons_file(clean_url)
        imageinfo_api_url = build_wikimedia_imageinfo_url(
            file_title,
            thumb_width=thumb_width,
        )

    cache_root = Path(cache_dir)
    cache_key = hashlib.sha256(clean_url.encode("utf-8")).hexdigest()
    meta_path = cache_root / f"{cache_key}.meta.json"

    if not force_refresh and meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        cached_file = Path(meta["cached_path"])
        if cached_file.is_file():
            return WikimediaFetchResult(
                source_url=clean_url,
                file_title=meta.get("file_title", file_title),
                imageinfo_api_url=meta.get("imageinfo_api_url", imageinfo_api_url),
                resolved_image_url=meta.get("resolved_image_url"),
                cache_key=cache_key,
                cached_path=str(cached_file),
                content_sha256=meta.get("content_sha256"),
                bytes_size=meta.get("bytes_size"),
                mime=meta.get("mime"),
                user_agent=clean_ua,
                cache_hit=True,
                dry_run=dry_run,
            )

    if dry_run:
        return WikimediaFetchResult(
            source_url=clean_url,
            file_title=file_title,
            imageinfo_api_url=imageinfo_api_url,
            resolved_image_url=clean_url if is_direct_upload else None,
            cache_key=cache_key,
            cached_path=None,
            content_sha256=None,
            bytes_size=None,
            mime=None,
            user_agent=clean_ua,
            cache_hit=False,
            dry_run=True,
        )

    http_get = transport or _default_http_transport

    mime: str | None = None
    if is_direct_upload:
        resolved_image_url = clean_url
    else:
        assert imageinfo_api_url is not None
        api_bytes = http_get(
            imageinfo_api_url,
            {"User-Agent": clean_ua, "Accept": "application/json"},
            timeout,
        )
        payload = json.loads(api_bytes.decode("utf-8"))
        extracted = extract_imageinfo_asset_url(payload)
        resolved_image_url = extracted["image_url"]
        mime = extracted["mime"]

    image_bytes = http_get(
        resolved_image_url,
        {"User-Agent": clean_ua, "Accept": "image/*"},
        timeout,
    )
    content_sha256 = hashlib.sha256(image_bytes).hexdigest()
    ext = _infer_extension(mime, resolved_image_url)

    cache_root.mkdir(parents=True, exist_ok=True)
    binary_path = cache_root / f"{cache_key}{ext}"
    binary_path.write_bytes(image_bytes)

    result = WikimediaFetchResult(
        source_url=clean_url,
        file_title=file_title,
        imageinfo_api_url=imageinfo_api_url,
        resolved_image_url=resolved_image_url,
        cache_key=cache_key,
        cached_path=str(binary_path),
        content_sha256=content_sha256,
        bytes_size=len(image_bytes),
        mime=mime,
        user_agent=clean_ua,
        cache_hit=False,
        dry_run=False,
    )
    meta_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return result


def _coerce_credit_entry(
    entry: PortraitCreditEntry | Mapping[str, Any],
) -> PortraitCreditEntry:
    """Normalize a :class:`PortraitCreditEntry` or dict (snake_case or v2 camelCase)."""
    if isinstance(entry, PortraitCreditEntry):
        candidate_id = entry.candidate_id
        name = entry.name
        author = entry.author
        license_name = entry.license
        source_url = entry.source_url
        normalized = entry
    elif isinstance(entry, Mapping):
        candidate_id = str(
            entry.get("candidate_id") or entry.get("candidateId") or ""
        ).strip()
        name = str(
            entry.get("name") or entry.get("candidate_name") or ""
        ).strip()
        author = str(entry.get("author") or "").strip()
        license_name = str(entry.get("license") or "").strip()
        source_url = str(
            entry.get("source_url") or entry.get("sourceUrl") or ""
        ).strip()
        normalized = PortraitCreditEntry(
            candidate_id=candidate_id,
            name=name,
            author=author,
            license=license_name,
            source_url=source_url,
            asset_path=entry.get("asset_path"),
            sha256=entry.get("sha256"),
            preset=entry.get("preset"),
            engraving_mode=entry.get("engraving_mode"),
            width=entry.get("width"),
            height=entry.get("height"),
            license_url=entry.get("license_url") or entry.get("licenseUrl"),
        )
    else:
        raise TypeError(
            "Credit entry must be a PortraitCreditEntry or mapping, "
            f"got {type(entry).__name__}."
        )

    missing = [
        field_name
        for field_name, val in (
            ("candidate_id", candidate_id.strip()),
            ("name", name.strip()),
            ("author", author.strip()),
            ("license", license_name.strip()),
            ("source_url", source_url.strip()),
        )
        if not val
    ]
    if missing:
        raise ValueError(
            f"Portrait credit entry is missing required fields: {', '.join(missing)}."
        )
    return normalized


def build_credit_manifest(
    entries: Sequence[PortraitCreditEntry | Mapping[str, Any]],
    output_path: str | Path,
) -> dict[str, Any]:
    """Validate and write a deterministic portrait attribution manifest JSON.

    Accepts both :class:`PortraitCreditEntry` instances and plain dictionaries
    using either snake_case keys (``candidate_id``, ``source_url``) or Phase 0
    v2 camelCase keys (``candidateId``, ``sourceUrl``). Entries are sorted by
    ``candidate_id`` so repeated builds produce identical diffs.

    Args:
        entries: Sequence of portrait credit entries.
        output_path: Destination JSON file path. Parent directories are created
            automatically.

    Returns:
        The serialized manifest dictionary containing ``schema_version``,
        ``portrait_mode``, ``count``, and sorted ``credits``.

    Raises:
        ValueError: If any entry is missing required attribution fields or if
            duplicate ``candidate_id`` values are detected.
    """
    normalized_entries: list[PortraitCreditEntry] = []
    seen_ids: set[str] = set()

    for raw_entry in entries:
        coerced = _coerce_credit_entry(raw_entry)
        if coerced.candidate_id in seen_ids:
            raise ValueError(
                f"Duplicate candidate_id in credit manifest: {coerced.candidate_id!r}."
            )
        seen_ids.add(coerced.candidate_id)
        normalized_entries.append(coerced)

    normalized_entries.sort(key=lambda item: item.candidate_id)

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "portrait_mode": "engraved-photo",
        "count": len(normalized_entries),
        "credits": [item.to_manifest_dict() for item in normalized_entries],
    }

    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest
