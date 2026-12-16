"use client";

import { useTranslations } from "next-intl";
import { useModeMasque } from "./ModeMasqueContext";

interface CandidatePortraitProps {
  candidateName: string;
  maskedLetter: string;
  portraitPlateUrl: string;
  blindSealUrl: string;
  ringColor: string;
  size?: number;
  dashedRing?: boolean;
  className?: string;
}

/**
 * Renders a monochrome copperplate-lithograph press portrait or — whenever
 * Mode Masqué is active — the matching Engraved Archival Guilloché Blind Seal
 * with zero identity leakage in image src or alt text.
 */
export function CandidatePortrait({
  candidateName,
  maskedLetter,
  portraitPlateUrl,
  blindSealUrl,
  ringColor,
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
  const borderColor = masked ? "var(--masked-ring)" : ringColor;

  return (
    <span
      className={`inline-block shrink-0 overflow-hidden rounded-full bg-[var(--surface-canvas)] ${className}`}
      style={{
        width: size,
        height: size,
        borderWidth: 2,
        borderStyle: dashedRing ? "dashed" : "solid",
        borderColor,
      }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt={alt}
        width={size}
        height={size}
        loading="lazy"
        className="block h-full w-full object-cover"
      />
    </span>
  );
}
