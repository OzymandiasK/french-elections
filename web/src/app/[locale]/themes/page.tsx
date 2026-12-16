import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { TopicsIndexView } from "@/components/themes/TopicsIndexView";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const resolvedLocale: AppLocale = hasLocale(routing.locales, locale)
    ? locale
    : routing.defaultLocale;
  const t = await getTranslations({ locale: resolvedLocale, namespace: "meta" });
  return buildPageMetadata({
    locale: resolvedLocale,
    routePath: "/themes",
    title: t("themesTitle"),
    description: t("themesDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function ThemesPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const corpus = getCorpusData();

  // Compute unique documented contender stances mapped to each brief via linked quiz items
  const stanceCountsByBriefId: Record<string, number> = {};
  for (const brief of corpus.topicBriefs) {
    const codedCandidateIds = new Set<string>();
    for (const item of corpus.quizItems) {
      if (item.linkedTopicBriefId !== brief.id) continue;
      for (const pos of item.candidate_positions) {
        if (pos.stance !== null) {
          codedCandidateIds.add(pos.candidate_id);
        }
      }
    }
    stanceCountsByBriefId[brief.id] = codedCandidateIds.size;
  }

  return (
    <TopicsIndexView
      briefs={corpus.topicBriefs}
      totalCitations={corpus.summary.totalTopicCitations}
      stanceCountsByBriefId={stanceCountsByBriefId}
    />
  );
}
