import { useTranslations } from "next-intl";

/**
 * Quiet text label for a position that has no published quote.
 * It shows the same text in light mode, dark mode and Mode Masqué.
 * It names no candidate, so it does not reveal an identity.
 * The caller must test `isEvidenceUnderReview(position)` from `@/lib/evidence`.
 */
export function EvidenceUnderReviewLabel({
  className = "",
}: {
  className?: string;
}) {
  const t = useTranslations("evidence");
  const label = t("underReview");
  const note = t("underReviewNote");

  return (
    <span
      role="note"
      aria-label={`${label}. ${note}`}
      title={note}
      className={`evidence-review ${className}`.trim()}
    >
      {label}
    </span>
  );
}
