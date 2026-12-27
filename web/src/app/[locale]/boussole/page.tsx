import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { CompassStage } from "@/components/compass/CompassStage";
import {
  ARCHIVED_COMPASS_IDS,
  buildCampaignTimelineSnapshots,
} from "@/components/compass/timeline";

// The map of positions on two axes. It was the home page before the site put
// the checks of the statements first.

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
    routePath: "/boussole",
    title: t("boussoleTitle"),
    description: t("boussoleDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function BoussolePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);

  const corpus = getCorpusData();
  const activeCompassIds = new Set(corpus.compassCandidates.map((c) => c.id));

  // Withdrawn and actively-polled below-threshold contenders revealed via the inline archived lens
  const archivedCompassCandidates = corpus.candidates.filter(
    (c) =>
      !activeCompassIds.has(c.id) &&
      (c.status === "withdrawn" ||
        c.status === "below_threshold" ||
        ARCHIVED_COMPASS_IDS.has(c.id)),
  );
  const archivedIds = new Set(archivedCompassCandidates.map((c) => c.id));

  const otherCandidates = corpus.candidates.filter(
    (c) => !activeCompassIds.has(c.id) && !archivedIds.has(c.id),
  );

  // Compute exact recency-weighted multi-wave campaign timeline snapshots from real polls.json
  const trackedIds = [
    ...corpus.compassCandidates.map((c) => c.id),
    ...archivedCompassCandidates.map((c) => c.id),
  ];
  const timelineSnapshots = buildCampaignTimelineSnapshots(
    corpus.polls,
    trackedIds,
    corpus.summary.asOfDate,
    corpus.summary.windowDays,
    corpus.summary.halfLifeDays,
  );

  return (
    <CompassStage
      compassCandidates={corpus.compassCandidates}
      archivedCompassCandidates={archivedCompassCandidates}
      otherCandidates={otherCandidates}
      timelineSnapshots={timelineSnapshots}
      summary={corpus.summary}
    />
  );
}
