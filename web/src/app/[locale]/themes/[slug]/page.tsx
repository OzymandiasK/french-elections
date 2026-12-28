import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData, getTopicBriefBySlug } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { getStatements } from "@/lib/statements";
import { rowStatement } from "@/components/statement/display";
import { pickLocaleText } from "@/lib/typography";
import { TopicBriefDetailView } from "@/components/themes/TopicBriefDetailView";
import type { BriefCandidateSummary, BriefNavLink } from "@/components/themes/types";

export function generateStaticParams() {
  const corpus = getCorpusData();
  return routing.locales.flatMap((locale) =>
    corpus.topicBriefs.map((brief) => ({ locale, slug: brief.slug })),
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const resolvedLocale: AppLocale = hasLocale(routing.locales, locale)
    ? locale
    : routing.defaultLocale;
  const brief = getTopicBriefBySlug(slug);
  const t = await getTranslations({ locale: resolvedLocale, namespace: "meta" });
  if (!brief) {
    return buildPageMetadata({
      locale: resolvedLocale,
      routePath: "/themes",
      title: t("siteTitle"),
      description: t("themesDescription"),
      siteName: t("siteTitle"),
    });
  }
  return buildPageMetadata({
    locale: resolvedLocale,
    routePath: `/themes/${brief.slug}`,
    title: `${pickLocaleText(brief.title, resolvedLocale)} · France 2027 · Bas les masques`,
    description: pickLocaleText(brief.scientific_question, resolvedLocale),
    siteName: t("siteTitle"),
    openGraphType: "article",
  });
}

export default async function TopicBriefPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);

  const corpus = getCorpusData();
  const briefIdx = corpus.topicBriefs.findIndex((b) => b.slug === slug);
  const brief = briefIdx >= 0 ? corpus.topicBriefs[briefIdx] : undefined;
  if (!brief) {
    notFound();
  }

  // Linked compass quiz propositions (core_15 stances first, then deepen_pool)
  const linkedQuizItems = corpus.quizItems
    .filter((item) => item.linkedTopicBriefId === brief.id)
    .sort((a, b) => {
      if (a.tier === b.tier) return a.id.localeCompare(b.id);
      return a.tier === "core_15" ? -1 : 1;
    });

  // Direct linked claims when curated, otherwise domain-matched real claims from corpus
  const linkedClaimIdSet = new Set(brief.linked_claim_ids);
  const directClaims =
    linkedClaimIdSet.size > 0
      ? corpus.claims.filter((c) => linkedClaimIdSet.has(c.id))
      : [];
  const hasDirectLinkedClaims = directClaims.length > 0;
  const domainClaims = hasDirectLinkedClaims
    ? directClaims
    : corpus.claims.filter((c) => c.domain === brief.domain);

  // Build slim serializable candidate map covering all referenced contenders
  const neededCandidateIds = new Set<string>();
  for (const item of linkedQuizItems) {
    for (const pos of item.candidate_positions) {
      neededCandidateIds.add(pos.candidate_id);
    }
  }

  const candidatesById: Record<string, BriefCandidateSummary> = {};
  for (const cand of corpus.candidates) {
    if (!neededCandidateIds.has(cand.id)) continue;
    candidatesById[cand.id] = {
      id: cand.id,
      name: cand.name,
      shortName: cand.shortName,
      party: cand.party,
      partyShort: cand.partyShort,
      status: cand.status,
      maskedLetter: cand.maskedLetter,
      portraitPlateUrl: cand.portraitPlateUrl,
      blindSealUrl: cand.blindSealUrl,
      ringColor: cand.ringColor,
      pollingPct: cand.polling.weighted_pct,
    };
  }

  // The rows show the neutral sentence and the answer. The full check is on its own page.
  const claimIds = new Set(domainClaims.map((c) => c.id));
  const statements = getStatements()
    .filter((s) => claimIds.has(s.id))
    .map(rowStatement);

  const prevSeed = briefIdx > 0 ? corpus.topicBriefs[briefIdx - 1] : undefined;
  const nextSeed =
    briefIdx < corpus.topicBriefs.length - 1
      ? corpus.topicBriefs[briefIdx + 1]
      : undefined;

  const previousBrief: BriefNavLink | null = prevSeed
    ? {
        id: prevSeed.id,
        slug: prevSeed.slug,
        domain: prevSeed.domain,
        title: prevSeed.title,
      }
    : null;
  const nextBrief: BriefNavLink | null = nextSeed
    ? {
        id: nextSeed.id,
        slug: nextSeed.slug,
        domain: nextSeed.domain,
        title: nextSeed.title,
      }
    : null;

  return (
    <TopicBriefDetailView
      brief={brief}
      linkedQuizItems={linkedQuizItems}
      statements={statements}
      hasDirectLinkedClaims={hasDirectLinkedClaims}
      candidatesById={candidatesById}
      previousBrief={previousBrief}
      nextBrief={nextBrief}
    />
  );
}
