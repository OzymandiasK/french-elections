import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCandidateById, getCorpusData } from "@/lib/data";
import { getPositions } from "@/lib/positions";
import { getStatements } from "@/lib/statements";
import { buildPageMetadata } from "@/lib/seo";
import { pickLocaleText } from "@/lib/typography";
import { CandidateDossierView } from "@/components/candidates/CandidateDossierView";
import type { CandidatePollWave } from "@/components/candidates/copy";
import { rowStatement } from "@/components/statement/display";

export function generateStaticParams() {
  const corpus = getCorpusData();
  return routing.locales.flatMap((locale) =>
    corpus.candidates.map((cand) => ({ locale, slug: cand.id })),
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
  const cand = getCandidateById(slug);
  const t = await getTranslations({ locale: resolvedLocale, namespace: "meta" });
  if (!cand) {
    return buildPageMetadata({
      locale: resolvedLocale,
      routePath: "",
      title: t("siteTitle"),
      description: t("siteSubtitle"),
      siteName: t("siteTitle"),
    });
  }
  return buildPageMetadata({
    locale: resolvedLocale,
    routePath: `/candidats/${cand.id}`,
    title: t("candidateTitle", { name: cand.name }),
    description: t("candidateDescription", {
      name: cand.name,
      party: cand.party,
      role: pickLocaleText(cand.currentRole, resolvedLocale),
    }),
    siteName: t("siteTitle"),
    openGraphType: "article",
  });
}

export default async function CandidateDossierPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  setRequestLocale(locale);

  const candidate = getCandidateById(slug);
  if (!candidate) {
    notFound();
  }

  const corpus = getCorpusData();
  const coreItems = corpus.quizItems.filter((q) => q.tier === "core_15");

  // Join candidate's real certified waves from processed/polls.json with full 1977 law metadata
  const candidatePolls: CandidatePollWave[] = [];
  for (const poll of corpus.polls) {
    const match = poll.results.find((r) => r.candidate_id === candidate.id);
    if (!match) continue;
    candidatePolls.push({
      pollId: poll.id,
      pollster: poll.pollster,
      commissioner: poll.commissioner,
      fieldworkStart: poll.fieldwork_start,
      fieldworkEnd: poll.fieldwork_end,
      publicationDate: poll.publication_date ?? null,
      sampleSize: poll.sample_size,
      samplingMethod: poll.sampling_method,
      marginOfError: poll.margin_of_error,
      candidateMarginOfError: match.margin_of_error_pct ?? null,
      hypothesisLabel: poll.hypothesis_label,
      testedHypothesis: match.tested_hypothesis ?? null,
      isPrimaryHypothesis: poll.is_primary_hypothesis,
      certified: poll.commission_des_sondages_certified,
      sourceUrl: poll.source_url,
      archiveUrl: poll.archive_url ?? null,
      votingIntentionPct: match.voting_intention_pct,
    });
  }
  candidatePolls.sort((a, b) => a.fieldworkEnd.localeCompare(b.fieldworkEnd));

  return (
    <CandidateDossierView
      candidate={candidate}
      candidatePolls={candidatePolls}
      pollingMeta={{
        asOfDate: corpus.summary.asOfDate,
        windowDays: corpus.summary.windowDays,
        halfLifeDays: corpus.summary.halfLifeDays,
      }}
      coreItems={coreItems}
      topicBriefs={corpus.topicBriefs}
      positions={getPositions(candidate.id)}
      statements={getStatements()
        .filter((s) => s.speaker.id === candidate.id)
        .map(rowStatement)}
    />
  );
}
