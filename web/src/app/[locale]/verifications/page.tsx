import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { getStatements, type StatementView } from "@/lib/statements";
import { buildPageMetadata } from "@/lib/seo";
import { LIST_COPY } from "@/components/verifications/copy";
import { parseFilters } from "@/components/verifications/filters";
import { VerificationsView } from "@/components/verifications/VerificationsView";
import styles from "@/components/verifications/verifications.module.css";

// All checked statements, newest first. No ranking and no average for each candidate.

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
    routePath: "/verifications",
    title: t("verificationsTitle"),
    description: t("verificationsDescription"),
    siteName: t("siteTitle"),
  });
}

/** The last name for the order: "Dominique de Villepin" gives "Villepin". */
function lastNameKey(fullName: string): string {
  const rest = fullName.trim().split(/\s+/).slice(1).join(" ");
  return (rest || fullName).replace(/^(de|d’|d')\s*/i, "");
}

/**
 * A row shows the neutral proposition, never the quote. So the browser gets no quote,
 * no source address, no outlet and no claim id: masked mode cannot leak them from the list.
 */
function forRow(s: StatementView): StatementView {
  return {
    ...s,
    // Some claim ids hold a name. The row needs only the slug.
    id: s.slug,
    sourceUrl: "",
    sourceOutlet: null,
    quote: { fr: "", en: "" },
    focus: { fr: null, en: null },
    note: null,
  };
}

export default async function VerificationsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale: rawLocale } = await params;
  setRequestLocale(rawLocale);
  const locale = resolveLocale(rawLocale);
  const copy = LIST_COPY[locale];

  const statements = getStatements();
  const speakerIds = new Set(statements.map((s) => s.speaker.id));
  const candidates = getCorpusData()
    .candidates.filter((c) => speakerIds.has(c.id))
    .sort((a, b) =>
      lastNameKey(a.name).localeCompare(lastNameKey(b.name), "fr", { sensitivity: "base" }),
    )
    .map((c) => ({ id: c.id, name: c.name }));
  const initial = parseFilters(await searchParams, speakerIds);

  return (
    <div>
      <header className={styles.head}>
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{copy.rubrique}</span>
          </div>
        </div>
        <h1 className={`enquete-h1 ${styles.title}`}>{copy.title}</h1>
        <p className="enquete-chapo">{copy.chapo(statements.length)}</p>
      </header>
      <VerificationsView
        locale={locale}
        statements={statements.map(forRow)}
        candidates={candidates}
        initial={initial}
      />
    </div>
  );
}
