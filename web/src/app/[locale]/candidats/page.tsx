import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { getStatements } from "@/lib/statements";
import { buildPageMetadata } from "@/lib/seo";
import type { SupportTier } from "@/lib/schemas";
import {
  CandidatesIndexView,
  type CandidateIndexEntry,
  type OtherCandidateEntry,
} from "@/components/candidates/CandidatesIndexView";
import { TIER_ORDER } from "@/components/candidates/candidates-index-copy";

// Index of the candidates: what each one said and what the checks found.
// No percentage, no ranking, no poll order.

function resolveLocale(locale: string): AppLocale {
  return hasLocale(routing.locales, locale) ? locale : routing.defaultLocale;
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const locale = resolveLocale((await params).locale);
  const t = await getTranslations({ locale, namespace: "meta" });
  return buildPageMetadata({
    locale,
    routePath: "/candidats",
    title: t("candidatesTitle"),
    description: t("candidatesDescription"),
    siteName: t("siteTitle"),
  });
}

/** The last name for the order: "Dominique de Villepin" gives "Villepin". */
function lastNameKey(fullName: string): string {
  const rest = fullName.trim().split(/\s+/).slice(1).join(" ");
  return (rest || fullName).replace(/^(de|d’|d')\s*/i, "");
}

export default async function CandidatesIndexPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale: rawLocale } = await params;
  setRequestLocale(rawLocale);
  const locale = resolveLocale(rawLocale);

  const corpus = getCorpusData();
  const statements = getStatements();

  const candidates: CandidateIndexEntry[] = corpus.activeCandidates.map((c) => {
    const own = statements.filter((s) => s.speaker.id === c.id);
    const tiers = Object.fromEntries(TIER_ORDER.map((t) => [t, 0])) as Record<
      SupportTier,
      number
    >;
    for (const s of own) {
      if (s.kind === "scored" && s.tier !== null) tiers[s.tier] += 1;
    }
    // A quoted position: a coded stance with the exact words of the candidate.
    const quoted = corpus.quizItems.filter((item) =>
      item.candidate_positions.some(
        (p) => p.candidate_id === c.id && p.stance !== null && Boolean(p.verbatim_quote_fr),
      ),
    ).length;
    return {
      id: c.id,
      name: c.name,
      party: c.party,
      letter: c.maskedLetter,
      sortKey: lastNameKey(c.name),
      portraitUrl: c.portraitPlateUrl,
      sealUrl: c.blindSealUrl,
      ringColor: c.ringColor,
      ringColorDark: c.ringColorDark,
      // A value choice has no verdict, so it is not a checked statement.
      checked: own.filter((s) => s.kind === "scored" || s.kind === "open").length,
      answered: TIER_ORDER.reduce((sum, t) => sum + tiers[t], 0),
      tiers,
      quoted,
    };
  });

  const activeIds = new Set(corpus.activeCandidates.map((c) => c.id));
  const others: OtherCandidateEntry[] = corpus.candidates
    .flatMap((c) =>
      c.status === "active" || activeIds.has(c.id)
        ? []
        : [{ id: c.id, name: c.name, sortKey: lastNameKey(c.name), status: c.status }],
    );

  return <CandidatesIndexView locale={locale} candidates={candidates} others={others} />;
}
