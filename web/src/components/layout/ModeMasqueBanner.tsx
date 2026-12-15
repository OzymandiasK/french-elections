"use client";

import { useTranslations } from "next-intl";
import { useModeMasque } from "./ModeMasqueContext";

export function ModeMasqueBanner() {
  const t = useTranslations("mask");
  const { masked, setMasked } = useModeMasque();

  if (!masked) {
    return null;
  }

  return (
    <div
      className="masked-ribbon"
      role="status"
      aria-live="polite"
    >
      <div className="mx-auto flex w-full max-w-[var(--page-max)] flex-wrap items-baseline justify-between gap-4 px-[var(--gutter)]">
        <span className="masked-ribbon-text">{t("activeBanner")}</span>
        <button
          type="button"
          onClick={() => setMasked(false)}
          className="masked-ribbon-cta"
        >
          {t("unmaskCta")}
        </button>
      </div>
    </div>
  );
}
