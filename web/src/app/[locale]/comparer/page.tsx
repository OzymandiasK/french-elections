import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { ComparatorView } from "@/components/candidates/ComparatorView";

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
    routePath: "/comparer",
    title: t("comparerTitle"),
    description: t("comparerDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function ComparerPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ c?: string; a?: string; b?: string }>;
}) {
  const { locale } = await params;
  const sp = await searchParams;
  setRequestLocale(locale);

  const corpus = getCorpusData();
  const coreItems = corpus.quizItems.filter((q) => q.tier === "core_15");

  const initialIds: string[] = sp.c
    ? sp.c
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
    : [sp.a, sp.b].filter((s): s is string => Boolean(s && s.trim()));

  return (
    <ComparatorView
      candidates={corpus.compassCandidates}
      coreItems={coreItems}
      topicBriefs={corpus.topicBriefs}
      initialIds={initialIds}
    />
  );
}
