import type { Metadata } from "next";
import { notFound, permanentRedirect } from "next/navigation";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { getClaimOfStatement, getStatement, getStatements } from "@/lib/statements";
import { buildPageMetadata } from "@/lib/seo";
import { getVerdict } from "@/lib/verdict";
import { buildDossier, shortTitle } from "@/components/verifications/dossier";
import { StatementDossier } from "@/components/verifications/StatementDossier";

// One statement and its demonstration. No ClaimReview markup.

function resolveLocale(locale: string): AppLocale {
  return hasLocale(routing.locales, locale) ? locale : routing.defaultLocale;
}

export function generateStaticParams() {
  const statements = getStatements();
  return routing.locales.flatMap((locale) => statements.map((s) => ({ locale, slug: s.slug })));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale: rawLocale, slug } = await params;
  const locale = resolveLocale(rawLocale);
  const t = await getTranslations({ locale, namespace: "meta" });
  const statement = getStatement(slug);
  if (!statement) {
    return buildPageMetadata({
      locale,
      routePath: "/verifications",
      title: t("verificationsTitle"),
      description: t("verificationsDescription"),
      siteName: t("siteTitle"),
    });
  }
  // The title and the description use the neutral proposition: they name nobody.
  const verdict = getVerdict(
    { claimType: statement.claimType, tier: statement.tier, consensus: statement.consensus },
    locale,
  );
  const description = [
    verdict.question,
    `${verdict.answer}.`,
    verdict.evidence ? `${verdict.evidence}.` : null,
  ]
    .filter(Boolean)
    .join(" ");
  return buildPageMetadata({
    locale,
    routePath: `/verifications/${statement.slug}`,
    title: shortTitle(statement.proposition[locale]),
    description: `${statement.proposition[locale]} ${description}`,
    siteName: t("siteTitle"),
    openGraphType: "article",
  });
}

export default async function StatementPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale: rawLocale, slug } = await params;
  setRequestLocale(rawLocale);
  const locale = resolveLocale(rawLocale);

  const statement = getStatement(slug);
  if (!statement) notFound();
  // An old link with the claim id goes to the address of the statement.
  if (statement.slug !== slug) permanentRedirect(`/${locale}/verifications/${statement.slug}`);
  const claim = getClaimOfStatement(statement);
  if (!claim) notFound();

  const corpus = getCorpusData();
  const dossier = buildDossier({
    statement,
    claim,
    statements: getStatements(),
    people: corpus.candidates.map((c) => ({ id: c.id, name: c.name, party: c.party })),
    briefs: corpus.topicBriefs,
  });

  // Some claim ids hold a name. The browser gets the slug in its place.
  return <StatementDossier locale={locale} statement={{ ...statement, id: statement.slug }} dossier={dossier} />;
}
