"use client";

import type { CSSProperties } from "react";
import { useTranslations } from "next-intl";
import { useModeMasque } from "./ModeMasqueContext";

interface CandidatePortraitProps {
  candidateName: string;
  maskedLetter: string;
  portraitPlateUrl: string;
  blindSealUrl: string;
  ringColor: string;
  ringColorDark?: string;
  size?: number;
  dashedRing?: boolean;
  className?: string;
}

type RingStyle = CSSProperties & {
  "--ring-light"?: string;
  "--ring-dark"?: string;
};

/**
 * Renders a monochrome copperplate-lithograph press portrait or, whenever
 * Mode Masqué is active, the matching Engraved Archival Guilloché Blind Seal
 * with zero identity leakage in image src or alt text.
 *
 * Uses CSS custom properties (`--ring-light` / `--ring-dark`) paired with
 * `.portrait-ring` so light and dark mineral rings switch instantaneously
 * via CSS media queries and `[data-theme]` with zero FOUC. Unmasked human
 * portrait plates apply `.portrait-plate` (subtle luminance calibration only,
 * preserving natural polarity), whereas vector blind seals apply
 * `.portrait-seal` for crisp silver-on-obsidian legibility in Édition Nuit.
 */
export function CandidatePortrait({
  candidateName,
  maskedLetter,
  portraitPlateUrl,
  blindSealUrl,
  ringColor,
  ringColorDark,
  size = 56,
  dashedRing = false,
  className = "",
}: CandidatePortraitProps) {
  const { masked } = useModeMasque();
  const tMask = useTranslations("mask");

  const src = masked ? blindSealUrl : portraitPlateUrl;
  const alt = masked
    ? tMask("candidateCode", { letter: maskedLetter })
    : candidateName;

  const ringStyle: RingStyle = {
    width: size,
    height: size,
    borderWidth: 2,
    borderStyle: dashedRing ? "dashed" : "solid",
  };

  if (masked) {
    ringStyle.borderColor = "var(--masked-ring)";
  } else {
    ringStyle["--ring-light"] = ringColor;
    if (ringColorDark) {
      ringStyle["--ring-dark"] = ringColorDark;
    }
  }

  return (
    <span
      className={`inline-block shrink-0 overflow-hidden rounded-full bg-[var(--surface-canvas)] ${
        masked ? "" : "portrait-ring"
      } ${className}`.trim()}
      style={ringStyle}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt={alt}
        width={size}
        height={size}
        loading="lazy"
        className={`block h-full w-full object-cover ${
          masked ? "portrait-seal" : "portrait-plate"
        }`}
      />
    </span>
  );
}
