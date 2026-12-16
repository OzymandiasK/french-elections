"""Offline unit tests for ``french_elections.portraits``.

All tests use synthetic Pillow images and in-memory mocked HTTP transports,
requiring zero live network access.
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw

from french_elections.portraits import (
    DEFAULT_WIKIMEDIA_USER_AGENT,
    STYLE_PRESETS,
    EngravingMode,
    PortraitCreditEntry,
    PortraitStylePreset,
    build_credit_manifest,
    build_wikimedia_imageinfo_url,
    extract_imageinfo_asset_url,
    fetch_wikimedia_portrait,
    get_style_preset,
    hex_to_rgb,
    parse_wikimedia_commons_file,
    process_portrait_image,
    render_guilloche_seal_for_preset,
    render_guilloche_seal_svg,
    render_portrait_file,
    svg_to_data_uri,
)

SVG_NS = "{http://www.w3.org/2000/svg}"


def _make_synthetic_portrait(width: int = 320, height: int = 400) -> Image.Image:
    """Create a deterministic synthetic chiaroscuro portrait with facial contrast."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    nx = (xx - width * 0.5) / (width * 0.35)
    ny = (yy - height * 0.42) / (height * 0.34)

    # Smooth paper-like studio backdrop with directional lighting gradient.
    backdrop = 0.72 + 0.16 * (xx / width) - 0.12 * (yy / height)
    oval_dist = np.sqrt(nx**2 + ny**2)
    face_mask = np.clip((1.05 - oval_dist) / 0.25, 0.0, 1.0)
    # Directional lighting across the face + darker shoulders below.
    face_shading = np.clip(0.68 + 0.26 * (-nx * 0.6) - 0.20 * (oval_dist**2), 0.15, 0.96)
    base = backdrop * (1.0 - face_mask) + face_shading * face_mask

    # Dark jacket/shoulders at bottom for full tonal range.
    shoulder_mask = (yy > height * 0.72) & (np.abs(xx - width * 0.5) < width * 0.42)
    base = np.where(shoulder_mask, 0.12, base)

    # Distinct colorful RGB tint so grayscale luminance conversion is exercised.
    r = np.clip(base * 255.0 * 1.04, 0, 255).astype(np.uint8)
    g = np.clip(base * 255.0 * 0.96, 0, 255).astype(np.uint8)
    b = np.clip(base * 255.0 * 0.88, 0, 255).astype(np.uint8)
    img = Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB")

    # Add crisp darker eyes near y = 0.36 * height to exercise eye-line detail.
    draw = ImageDraw.Draw(img)
    eye_y = int(round(height * 0.36))
    for cx in (int(width * 0.41), int(width * 0.59)):
        draw.ellipse((cx - 10, eye_y - 6, cx + 10, eye_y + 6), fill=(28, 24, 22))
    return img


def _make_png_bytes(width: int = 160, height: int = 200) -> bytes:
    """Encode a deterministic synthetic portrait into PNG bytes."""
    buf = io.BytesIO()
    _make_synthetic_portrait(width, height).save(buf, format="PNG")
    return buf.getvalue()


class TestStylePresets:
    """Validate built-in Phase 0 v2 presets and custom override validation."""

    def test_builtin_presets_match_phase0_v2_palettes(self) -> None:
        assert set(STYLE_PRESETS) == {"enquete", "revue", "instrument"}

        # L'Enquête uses unified cool archival mist (#F8F9FA) for both normal
        # portrait plates and Mode Masqué seals (zero background tint shift).
        enquete = STYLE_PRESETS["enquete"]
        assert enquete.paper_hex == "#F8F9FA"
        assert enquete.vellum_hex == "#F8F9FA"
        assert enquete.masked_paper_hex == "#F8F9FA"
        assert enquete.paper_hex == enquete.masked_paper_hex
        assert enquete.ink_hex == "#161D24"
        assert enquete.accent_hex == "#025E8A"

        revue = STYLE_PRESETS["revue"]
        assert revue.paper_hex == "#F7F3EA"
        assert revue.vellum_hex == "#EFEAE0"
        assert revue.ink_hex == "#1A1815"
        assert revue.accent_hex == "#9B2226"
        assert revue.masked_paper_hex == "#EFEAE0"

        instrument = STYLE_PRESETS["instrument"]
        assert instrument.paper_hex == "#FAFAF8"
        assert instrument.ink_hex == "#141413"
        assert instrument.accent_hex == "#1D4A8A"

    def test_get_style_preset_and_overrides(self) -> None:
        custom = get_style_preset(
            "REVUE",
            size_px=320,
            eye_line_ratio=0.40,
            engraving_mode="stipple",
            contrast=1.55,
            line_angle_deg=35.0,
            line_pitch_px=4.2,
        )
        assert custom.name == "revue"
        assert custom.size_px == 320
        assert custom.eye_line_ratio == 0.40
        assert custom.engraving_mode == "stipple"
        assert custom.contrast == 1.55
        assert custom.line_angle_deg == 35.0
        assert custom.line_pitch_px == 4.2
        # Original built-in preset remains untouched (frozen dataclass).
        assert STYLE_PRESETS["revue"].size_px == 220
        assert STYLE_PRESETS["revue"].engraving_mode == "copperplate"

    def test_invalid_preset_parameters_rejected(self) -> None:
        with pytest.raises(KeyError):
            get_style_preset("nonexistent")

        with pytest.raises(ValueError, match="hex color"):
            PortraitStylePreset(
                name="bad",
                paper_hex="FBF9F5",
                ink_hex="#161D24",
                accent_hex="#025E8A",
            )

        with pytest.raises(ValueError, match="engraving_mode"):
            STYLE_PRESETS["enquete"].with_overrides(engraving_mode="woodcut")

        with pytest.raises(ValueError, match="size_px"):
            STYLE_PRESETS["enquete"].with_overrides(size_px=8)

        with pytest.raises(ValueError, match="eye_line_ratio"):
            STYLE_PRESETS["enquete"].with_overrides(eye_line_ratio=0.95)

        with pytest.raises(ValueError, match="contrast"):
            STYLE_PRESETS["enquete"].with_overrides(contrast=0.0)

        with pytest.raises(ValueError, match="line_pitch_px"):
            STYLE_PRESETS["enquete"].with_overrides(line_pitch_px=-1.0)


class TestProcessPortraitImage:
    """Test deterministic cropping, screen modulation, and duotone bounds."""

    @pytest.mark.parametrize("preset_key", ["enquete", "revue", "instrument"])
    @pytest.mark.parametrize("mode", ["copperplate", "stipple", "lithograph"])
    def test_all_presets_and_engraving_modes_respect_size_and_color_bounds(
        self,
        preset_key: str,
        mode: EngravingMode,
    ) -> None:
        source = _make_synthetic_portrait(320, 400)
        preset = get_style_preset(preset_key, engraving_mode=mode)

        result = process_portrait_image(source, preset, focus_y=0.36)

        assert result.mode == "RGB"
        assert result.size == (preset.size_px, preset.size_px)

        arr = np.asarray(result, dtype=np.float64)
        ink = np.array(hex_to_rgb(preset.ink_hex), dtype=np.float64)
        paper = np.array(hex_to_rgb(preset.paper_hex), dtype=np.float64)

        low = np.minimum(ink, paper)
        high = np.maximum(ink, paper)
        assert np.all(arr >= low), f"Pixel below ink bound for {preset_key}/{mode}"
        assert np.all(arr <= high), f"Pixel above paper bound for {preset_key}/{mode}"

        # Verify every pixel lies strictly on the monochrome ink->paper RGB axis
        # (no stray color casts or peach tones, only 8-bit integer rounding).
        direction = paper - ink
        unit_dir = direction / np.linalg.norm(direction)
        rel = arr.reshape(-1, 3) - ink
        proj = (rel @ unit_dir)[:, None] * unit_dir[None, :]
        perp_dist = np.linalg.norm(rel - proj, axis=1)
        assert float(perp_dist.max()) <= 1.6

        # Ensure real tonal dynamic range was preserved on the synthetic portrait.
        assert float(arr.max() - arr.min()) > 120.0

    def test_three_engraving_modes_produce_distinct_plates(self) -> None:
        source = _make_synthetic_portrait(240, 300)
        outputs: dict[str, np.ndarray] = {}
        for mode in ("copperplate", "stipple", "lithograph"):
            preset = get_style_preset("enquete", engraving_mode=mode, size_px=128)
            img = process_portrait_image(source, preset)
            outputs[mode] = np.asarray(img, dtype=np.float64)

        assert float(np.mean(np.abs(outputs["copperplate"] - outputs["stipple"]))) > 4.0
        assert float(np.mean(np.abs(outputs["copperplate"] - outputs["lithograph"]))) > 2.0
        assert float(np.mean(np.abs(outputs["stipple"] - outputs["lithograph"]))) > 4.0

    def test_eye_line_crop_alignment_on_tall_portrait(self) -> None:
        # Build a tall white canvas with a sharp dark eye band at y = 0.45 * 400 = 180.
        width, height = 200, 400
        canvas = Image.new("RGB", (width, height), color=(245, 245, 245))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 174, width - 1, 186), fill=(15, 15, 15))

        preset = get_style_preset(
            "instrument",
            size_px=200,
            eye_line_ratio=0.35,
            engraving_mode="lithograph",
            paper_grain=0.0,
        )
        rendered = process_portrait_image(canvas, preset, focus_y=0.45)
        row_means = np.asarray(rendered, dtype=np.float64).mean(axis=(1, 2))
        midpoint = 0.5 * (float(row_means.min()) + float(row_means.max()))
        dark_rows = np.where(row_means < midpoint)[0]
        band_center = float(np.mean(dark_rows))

        expected_row = preset.eye_line_ratio * preset.size_px
        assert abs(band_center - expected_row) <= 1.0

    def test_rgba_landscape_grayscale_and_uniform_images(self) -> None:
        preset = get_style_preset("revue", size_px=96)

        # Transparent RGBA cutout should composite seamlessly onto paper_hex.
        rgba = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(rgba)
        draw.ellipse((40, 30, 160, 170), fill=(70, 65, 60, 255))
        out_rgba = process_portrait_image(rgba, preset)
        assert out_rgba.size == (96, 96)
        corner_rgb = out_rgba.getpixel((0, 0))
        paper_rgb = hex_to_rgb(preset.paper_hex)
        assert all(abs(c - p) <= 25 for c, p in zip(corner_rgb, paper_rgb, strict=True))

        # Landscape image crops horizontally to square cleanly.
        landscape = _make_synthetic_portrait(420, 240)
        assert process_portrait_image(landscape, preset).size == (96, 96)

        # Grayscale "L" mode works cleanly.
        gray = _make_synthetic_portrait(200, 200).convert("L")
        assert process_portrait_image(gray, preset).size == (96, 96)

        # Uniform solid image should never trigger divide-by-zero / NaN.
        flat = Image.new("RGB", (120, 120), (128, 128, 128))
        out_flat = process_portrait_image(flat, preset)
        assert out_flat.size == (96, 96)

    def test_invalid_focus_coordinates_raise(self) -> None:
        img = _make_synthetic_portrait(100, 100)
        preset = STYLE_PRESETS["enquete"]
        with pytest.raises(ValueError, match="focus_y"):
            process_portrait_image(img, preset, focus_y=1.2)
        with pytest.raises(ValueError, match="focus_x"):
            process_portrait_image(img, preset, focus_x=-0.1)


class TestRenderPortraitFile:
    """Test disk rendering, formats, checksums, and strict byte determinism."""

    @pytest.mark.parametrize("mode", ["copperplate", "stipple", "lithograph"])
    @pytest.mark.parametrize("fmt", ["WEBP", "PNG", "JPEG"])
    def test_render_file_is_deterministic_and_matches_sha256(
        self,
        tmp_path: Path,
        mode: EngravingMode,
        fmt: str,
    ) -> None:
        src = tmp_path / "source.png"
        _make_synthetic_portrait(280, 340).save(src, format="PNG")

        preset = get_style_preset("enquete", engraving_mode=mode, size_px=160)
        ext = fmt.lower()
        out_a = tmp_path / "run_a" / f"plate.{ext}"
        out_b = tmp_path / "run_b" / f"plate.{ext}"

        res_a = render_portrait_file(src, out_a, preset, fmt=fmt, quality=88)
        res_b = render_portrait_file(src, out_b, preset, fmt=fmt, quality=88)

        bytes_a = out_a.read_bytes()
        bytes_b = out_b.read_bytes()

        assert bytes_a == bytes_b
        assert res_a["sha256"] == res_b["sha256"]
        assert res_a["sha256"] == hashlib.sha256(bytes_a).hexdigest()
        assert res_a["width"] == 160
        assert res_a["height"] == 160
        assert res_a["bytes_size"] == len(bytes_a)
        assert res_a["preset"] == "enquete"
        assert res_a["engraving_mode"] == mode
        assert res_a["format"] == fmt

        with Image.open(out_a) as reopened:
            assert reopened.size == (160, 160)

    def test_invalid_format_or_quality_rejected(self, tmp_path: Path) -> None:
        src = tmp_path / "source.png"
        _make_synthetic_portrait(120, 120).save(src, format="PNG")
        preset = STYLE_PRESETS["instrument"]

        with pytest.raises(ValueError, match="Unsupported output format"):
            render_portrait_file(src, tmp_path / "out.gif", preset, fmt="GIF")

        with pytest.raises(ValueError, match="quality"):
            render_portrait_file(src, tmp_path / "out.webp", preset, quality=0)


class TestGuillocheSealSvg:
    """Test Mode Masqué & fallback Engraved Archival Guilloché Seals."""

    @pytest.mark.parametrize("label", ["A", "B", "L", "JL", "?", "&", '"'])
    def test_svg_is_well_formed_xml_with_exact_label(self, label: str) -> None:
        preset = STYLE_PRESETS["revue"]
        svg = render_guilloche_seal_svg(
            label=label,
            paper_hex=preset.masked_paper_hex,
            ink_hex=preset.ink_hex,
            accent_hex=preset.accent_hex,
            size=140,
        )

        root = ET.fromstring(svg)
        assert root.tag == f"{SVG_NS}svg"
        assert root.attrib["width"] == "140"
        assert root.attrib["height"] == "140"
        assert root.attrib["viewBox"] == "0 0 120 120"

        texts = root.findall(f".//{SVG_NS}text")
        assert len(texts) == 1
        assert texts[0].text == label
        assert texts[0].attrib["fill"] == preset.ink_hex

        # Concentric rings + 2 guilloché rosette paths + 45-degree etching patterns.
        paths = root.findall(f".//{SVG_NS}path")
        assert len(paths) >= 2
        patterns = root.findall(f".//{SVG_NS}pattern")
        assert any("rotate(45)" in p.attrib.get("patternTransform", "") for p in patterns)

        # Deterministic output on repeated calls.
        assert svg == render_guilloche_seal_svg(
            label=label,
            paper_hex=preset.masked_paper_hex,
            ink_hex=preset.ink_hex,
            accent_hex=preset.accent_hex,
            size=140,
        )

    def test_zero_candidate_identity_or_cartoon_leakage(self) -> None:
        forbidden_tokens = (
            "melenchon",
            "mélenchon",
            "le pen",
            "bardella",
            "philippe",
            "attal",
            "glucksmann",
            "zemmour",
            "retailleau",
            "tondelier",
            "lfi",
            "rassemblement",
            "horizons",
            "renaissance",
            "ecc7ad",  # banned v1 peach clip-art skin hex
        )
        for preset in STYLE_PRESETS.values():
            for letter in "ABCDEFGHIJKL":
                svg = render_guilloche_seal_for_preset(letter, preset, masked=True)
                lowered = svg.lower()
                for token in forbidden_tokens:
                    assert token not in lowered, f"Leaked {token!r} in seal {letter}"
                # Never emit cartoon face ellipses.
                root = ET.fromstring(svg)
                assert root.findall(f".//{SVG_NS}ellipse") == []

        # Full candidate names or empty strings are rejected at API boundary.
        with pytest.raises(ValueError, match="identity leakage"):
            render_guilloche_seal_svg("Le Pen", "#F7F3EA", "#1A1815", "#9B2226")
        with pytest.raises(ValueError, match="identity leakage"):
            render_guilloche_seal_svg("   ", "#F7F3EA", "#1A1815", "#9B2226")

    def test_preset_seal_vellum_switch_and_data_uri(self) -> None:
        # L'Enquête unifies normal and Mode Masqué grounds on cool mist #F8F9FA.
        enquete = STYLE_PRESETS["enquete"]
        enquete_masked = render_guilloche_seal_for_preset("A", enquete, masked=True)
        enquete_fallback = render_guilloche_seal_for_preset("A", enquete, masked=False)
        assert "#F8F9FA" in enquete_masked
        assert "#F8F9FA" in enquete_fallback
        assert enquete_masked == enquete_fallback

        revue = STYLE_PRESETS["revue"]
        masked_svg = render_guilloche_seal_for_preset("C", revue, masked=True)
        fallback_svg = render_guilloche_seal_for_preset("C", revue, masked=False)

        assert "#EFEAE0" in masked_svg
        assert "#F7F3EA" in fallback_svg

        uri = svg_to_data_uri(masked_svg)
        assert uri.startswith("data:image/svg+xml;charset=utf-8,")
        decoded = urllib.parse.unquote(uri.split(",", 1)[1])
        assert ET.fromstring(decoded).tag == f"{SVG_NS}svg"


class TestWikimediaAndCredits:
    """Test Commons URL parsing, offline cached fetch, and credit manifest."""

    @pytest.mark.parametrize(
        ("url", "expected_title"),
        [
            (
                "https://commons.wikimedia.org/wiki/File:Jean_Luc_M%C3%A9lenchon_en_mai_2026-_55261894422_(cropped).jpg",
                "File:Jean_Luc_Mélenchon_en_mai_2026-_55261894422_(cropped).jpg",
            ),
            (
                "https://commons.wikimedia.org/wiki/File:Portrait_d%27%C3%89ric_Zemmour,_avril_2022.jpg#filehistory",
                "File:Portrait_d'Éric_Zemmour,_avril_2022.jpg",
            ),
            (
                "https://fr.wikipedia.org/wiki/Fichier:Fran%C3%A7ois_Ruffin_(cropped).jpg",
                "File:François_Ruffin_(cropped).jpg",
            ),
            (
                "https://commons.wikimedia.org/w/index.php?title=File:Edouard+Philippe+3x4.jpg&action=view",
                "File:Edouard_Philippe_3x4.jpg",
            ),
        ],
    )
    def test_parse_wikimedia_commons_file(self, url: str, expected_title: str) -> None:
        assert parse_wikimedia_commons_file(url) == expected_title

    @pytest.mark.parametrize(
        "bad_url",
        [
            "https://example.com/wiki/File:Candidate.jpg",
            "https://commons.wikimedia.org/wiki/Category:Politicians_of_France",
            "https://commons.wikimedia.org/wiki/File:",
            "ftp://commons.wikimedia.org/wiki/File:Candidate.jpg",
        ],
    )
    def test_parse_wikimedia_commons_file_rejects_invalid_urls(
        self,
        bad_url: str,
    ) -> None:
        with pytest.raises(ValueError):
            parse_wikimedia_commons_file(bad_url)

    def test_build_and_extract_imageinfo_v1_and_v2(self) -> None:
        api_url = build_wikimedia_imageinfo_url(
            "File:Bruno_Retailleau.png",
            thumb_width=640,
        )
        parsed = urllib.parse.urlparse(api_url)
        qs = urllib.parse.parse_qs(parsed.query)
        assert parsed.netloc == "commons.wikimedia.org"
        assert qs["action"] == ["query"]
        assert qs["prop"] == ["imageinfo"]
        assert qs["titles"] == ["File:Bruno_Retailleau.png"]
        assert qs["iiurlwidth"] == ["640"]

        payload_v2: dict[str, Any] = {
            "query": {
                "pages": [
                    {
                        "pageid": 999,
                        "title": "File:Bruno_Retailleau.png",
                        "imageinfo": [
                            {
                                "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Bruno_Retailleau.png",
                                "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Bruno_Retailleau.png/640px-Bruno_Retailleau.png",
                                "mime": "image/png",
                                "width": 2000,
                                "height": 2600,
                                "thumbwidth": 640,
                                "thumbheight": 832,
                            }
                        ],
                    }
                ]
            }
        }
        extracted_v2 = extract_imageinfo_asset_url(payload_v2)
        assert extracted_v2["image_url"].endswith("640px-Bruno_Retailleau.png")
        assert extracted_v2["canonical_url"].endswith("/Bruno_Retailleau.png")
        assert extracted_v2["mime"] == "image/png"

        payload_v1: dict[str, Any] = {
            "query": {
                "pages": {
                    "42": {
                        "imageinfo": [
                            {
                                "url": "https://upload.wikimedia.org/wikipedia/commons/c/cd/Example.jpg",
                                "mime": "image/jpeg",
                            }
                        ]
                    }
                }
            }
        }
        extracted_v1 = extract_imageinfo_asset_url(payload_v1)
        assert extracted_v1["image_url"].endswith("/Example.jpg")

        with pytest.raises(ValueError, match="missing"):
            extract_imageinfo_asset_url({"query": {"pages": [{"missing": True}]}})

    def test_fetch_wikimedia_portrait_dry_run_and_mocked_cache(
        self,
        tmp_path: Path,
    ) -> None:
        source_url = (
            "https://commons.wikimedia.org/wiki/"
            "File:Edouard_Philippe_3x4_crop.jpg"
        )
        cache_dir = tmp_path / "cache"
        calls: list[tuple[str, dict[str, str]]] = []
        fake_png = _make_png_bytes(160, 200)
        resolved_asset = (
            "https://upload.wikimedia.org/wikipedia/commons/thumb/"
            "1/12/Edouard_Philippe_3x4_crop.jpg/800px-Edouard_Philippe_3x4_crop.jpg"
        )

        def mock_transport(
            url: str,
            headers: Any,
            timeout: float,
        ) -> bytes:
            calls.append((url, dict(headers)))
            assert timeout > 0
            if "api.php" in url:
                return json.dumps(
                    {
                        "query": {
                            "pages": [
                                {
                                    "title": "File:Edouard_Philippe_3x4_crop.jpg",
                                    "imageinfo": [
                                        {
                                            "url": "https://upload.wikimedia.org/wikipedia/commons/1/12/Edouard_Philippe_3x4_crop.jpg",
                                            "thumburl": resolved_asset,
                                            "mime": "image/png",
                                        }
                                    ],
                                }
                            ]
                        }
                    }
                ).encode("utf-8")
            if url == resolved_asset:
                return fake_png
            raise AssertionError(f"Unexpected URL requested: {url}")

        # 1. Dry run executes zero network requests and writes nothing.
        dry = fetch_wikimedia_portrait(
            source_url,
            cache_dir,
            DEFAULT_WIKIMEDIA_USER_AGENT,
            dry_run=True,
            transport=mock_transport,
        )
        assert dry["dry_run"] is True
        assert dry["cache_hit"] is False
        assert dry["file_title"] == "File:Edouard_Philippe_3x4_crop.jpg"
        assert dry["imageinfo_api_url"] is not None
        assert calls == []
        assert not cache_dir.exists()

        # 2. Live fetch (mocked transport) resolves API, sends polite UA, and caches.
        custom_ua = "FrenchElections2027Test/1.0 (contact@example.org)"
        fetched = fetch_wikimedia_portrait(
            source_url,
            cache_dir,
            custom_ua,
            transport=mock_transport,
        )
        assert fetched["cache_hit"] is False
        assert fetched["dry_run"] is False
        assert fetched["resolved_image_url"] == resolved_asset
        assert fetched["content_sha256"] == hashlib.sha256(fake_png).hexdigest()
        assert fetched["cached_path"] is not None
        assert Path(fetched["cached_path"]).read_bytes() == fake_png
        assert len(calls) == 2
        assert all(hdrs["User-Agent"] == custom_ua for _, hdrs in calls)

        # 3. Second invocation hits SHA-256 local cache with zero transport calls.
        cached = fetch_wikimedia_portrait(
            source_url,
            cache_dir,
            custom_ua,
            transport=mock_transport,
        )
        assert cached["cache_hit"] is True
        assert cached["cached_path"] == fetched["cached_path"]
        assert cached["content_sha256"] == fetched["content_sha256"]
        assert len(calls) == 2

        # 4. force_refresh bypasses local cache and re-fetches upstream.
        refreshed = fetch_wikimedia_portrait(
            source_url,
            cache_dir,
            custom_ua,
            transport=mock_transport,
            force_refresh=True,
        )
        assert refreshed["cache_hit"] is False
        assert len(calls) == 4

        # 5. Direct upload.wikimedia.org URL skips imageinfo API resolution.
        direct = fetch_wikimedia_portrait(
            resolved_asset,
            cache_dir,
            custom_ua,
            transport=mock_transport,
        )
        assert direct["file_title"] is None
        assert direct["imageinfo_api_url"] is None
        assert direct["resolved_image_url"] == resolved_asset
        assert direct["content_sha256"] == hashlib.sha256(fake_png).hexdigest()
        assert len(calls) == 5

        # 6. Empty User-Agent is rejected.
        with pytest.raises(ValueError, match="User-Agent"):
            fetch_wikimedia_portrait(source_url, cache_dir, "   ")

    def test_build_credit_manifest_sorting_compatibility_and_validation(
        self,
        tmp_path: Path,
    ) -> None:
        manifest_path = tmp_path / "credits" / "portrait_credits.json"
        entries = [
            # Phase 0 v2 camelCase format
            {
                "candidateId": "philippe",
                "name": "Édouard Philippe",
                "author": "Wasasaq8",
                "license": "CC0",
                "sourceUrl": "https://commons.wikimedia.org/wiki/File:Edouard_Philippe_3x4_crop.jpg",
            },
            # Dataclass format
            PortraitCreditEntry(
                candidate_id="melenchon",
                name="Jean-Luc Mélenchon",
                author="jlm2017.fr",
                license="CC BY 4.0",
                source_url="https://commons.wikimedia.org/wiki/File:Jean_Luc_M%C3%A9lenchon_en_mai_2026-_55261894422_(cropped).jpg",
                preset="enquete",
                engraving_mode="copperplate",
                width=220,
                height=220,
            ),
        ]

        manifest = build_credit_manifest(entries, manifest_path)
        assert manifest_path.is_file()
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))

        assert loaded == manifest
        assert loaded["count"] == 2
        assert loaded["portrait_mode"] == "engraved-photo"
        # Sorted deterministically by candidate_id ("melenchon" before "philippe").
        assert [c["candidate_id"] for c in loaded["credits"]] == [
            "melenchon",
            "philippe",
        ]
        assert loaded["credits"][0]["name"] == "Jean-Luc Mélenchon"
        assert loaded["credits"][0]["preset"] == "enquete"
        assert loaded["credits"][1]["name"] == "Édouard Philippe"

        # Duplicate candidate_id rejected.
        with pytest.raises(ValueError, match="Duplicate candidate_id"):
            build_credit_manifest([entries[0], entries[0]], manifest_path)

        # Missing required attribution field rejected.
        with pytest.raises(ValueError, match="missing required fields"):
            build_credit_manifest(
                [
                    {
                        "candidate_id": "x",
                        "name": "Test",
                        "author": "",
                        "license": "CC0",
                        "source_url": "https://commons.wikimedia.org/wiki/File:X.jpg",
                    }
                ],
                manifest_path,
            )
