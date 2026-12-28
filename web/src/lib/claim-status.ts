import type { AppLocale } from "@/i18n/routing";

/**
 * Text for a claim of type `normative_value` (P1-2, "should" claims). Such a claim states a
 * value choice. A value choice has no truth value, so the claim has no evaluation and stays
 * out of the veracity score. It is not waiting for a score.
 */
export interface NormativeClaimText {
  badge: string;
  body: string;
}

const TEXT: Record<AppLocale, NormativeClaimText> = {
  fr: {
    badge: "Valeur normative, non notée",
    body: "Cette proposition exprime un choix de valeur (« il faut », « doit »). Un choix de valeur n’est ni vrai ni faux. La proposition n’entre donc pas dans le score de véracité.",
  },
  en: {
    badge: "Normative value, not scored",
    body: "This proposition states a value choice (“should”, “must”). A value choice is neither true nor false, so the proposition does not count in the veracity score.",
  },
};

export function normativeClaimText(locale: AppLocale): NormativeClaimText {
  return TEXT[locale];
}

export function isUnscoredNormative(claim: {
  claimType: string;
  evaluation: unknown;
}): boolean {
  return claim.claimType === "normative_value" && claim.evaluation == null;
}
