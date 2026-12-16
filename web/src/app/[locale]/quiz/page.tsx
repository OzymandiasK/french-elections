import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { QuizWorkspace } from "@/components/quiz/QuizWorkspace";
import type { QuizTopicBriefLink } from "@/components/quiz/types";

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
    routePath: "/quiz",
    title: t("quizTitle"),
    description: t("quizDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function QuizPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const corpus = getCorpusData();

  const topicBriefs: QuizTopicBriefLink[] = corpus.topicBriefs.map((brief) => ({
    id: brief.id,
    slug: brief.slug,
    domain: brief.domain,
    title: brief.title,
    consensusStrength: brief.empirical_range.consensus_strength,
    citationCount: brief.citations.length,
  }));

  return (
    <QuizWorkspace
      quizItems={corpus.quizItems}
      candidates={corpus.compassCandidates}
      topicBriefs={topicBriefs}
    />
  );
}
