import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { CORE_DOMAINS } from "@/lib/schemas";
import { getStatements, homeSeries } from "@/lib/statements";
import { rowStatement } from "@/components/statement/display";
import { buildPageMetadata } from "@/lib/seo";
import { HomeView } from "@/components/home/HomeView";
import { homeData } from "@/components/home/home-data";

// The series of the day changes once a day. One hour is enough to follow the date.
export const revalidate = 3600;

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
    routePath: "",
    title: t("homeTitle"),
    description: t("homeDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function HomePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale: rawLocale } = await params;
  setRequestLocale(rawLocale);
  const locale = resolveLocale(rawLocale);
  const tDomains = await getTranslations({ locale, namespace: "domains" });

  // The server picks the day (UTC). Client components never read the clock.
  const day = new Date().toISOString().slice(0, 10);
  const statements = getStatements();
  const data = homeData(statements, getCorpusData().activeCandidates);

  return (
    <HomeView
      locale={locale}
      checkedCount={data.checkedCount}
      candidateCount={data.candidates.length}
      series={homeSeries(day)}
      // The field shows neither the quote nor the note, so they stay on the server.
      statements={statements.map((s) => ({ ...rowStatement(s), note: null }))}
      subjects={CORE_DOMAINS.map((domain) => ({
        domain,
        label: tDomains(domain),
        checked: data.byDomain.get(domain) ?? 0,
      }))}
      candidates={data.candidates}
    />
  );
}
