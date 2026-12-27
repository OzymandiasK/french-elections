import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata, getEditorialContactEmail } from "@/lib/seo";
import { formatEditorialDate } from "@/lib/typography";

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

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
    routePath: "/mentions-legales",
    title: t("legalTitle"),
    description: t("legalDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function MentionsLegalesPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const resolvedLocale: AppLocale = hasLocale(routing.locales, locale)
    ? locale
    : routing.defaultLocale;
  setRequestLocale(resolvedLocale);

  const t = await getTranslations({ locale: resolvedLocale, namespace: "legal" });
  const corpus = getCorpusData();
  const contactEmail = getEditorialContactEmail();
  const formattedDate = formatEditorialDate(
    corpus.summary.asOfDate,
    resolvedLocale,
  );

  const tocItems = [
    { id: "mentions-lcen", code: "01", label: t("tocLcen") },
    { id: "confidentialite-cnil", code: "02", label: t("tocPrivacy") },
    { id: "droit-de-reponse", code: "03", label: t("tocReply") },
    { id: "sondages-iconographie", code: "04", label: t("tocPollsCredits") },
  ] as const;

  const mailtoSubject =
    resolvedLocale === "fr"
      ? "France 2027 · Signalement d’erreur / Droit de réponse"
      : "France 2027 · Error Report / Right of Reply";

  return (
    <article>
      {/* Broadsheet Titraille Header */}
      <header className="border-b border-[var(--rule)] pb-5">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          <span className="tabular text-[0.8rem] text-[var(--ink-faint)]">
            {t("updatedLabel", { date: formattedDate })}
          </span>
        </div>
        <h1 className="enquete-h1">{t("headline")}</h1>
        <p className="enquete-chapo">{t("chapo")}</p>

        {/* Whisper-quiet inline broadsheet section index */}
        <nav
          aria-label={t("tocAriaLabel")}
          className="mt-5 flex flex-wrap items-baseline gap-x-6 gap-y-2 border-t border-[var(--rule)] pt-3 text-[0.83rem]"
        >
          {tocItems.map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className="inline-flex items-baseline gap-1.5 text-[var(--ink-muted)] no-underline transition-colors duration-150 hover:text-[var(--accent)]"
            >
              <span className="tabular font-mono text-[0.72rem] text-[var(--ink-faint)]">
                {item.code}
              </span>
              <span className="border-b border-transparent pb-0.5 hover:border-[var(--ochre)]">
                {item.label}
              </span>
            </a>
          ))}
        </nav>
      </header>

      {/* 01 · Mentions légales (Loi LCEN n° 2004-575, art. 6-III) */}
      <section
        id="mentions-lcen"
        aria-labelledby="lcen-heading"
        className="scroll-mt-16 border-b border-[var(--rule)] py-9"
      >
        <div className="editorial-kicker">{t("lcenKicker")}</div>
        <h2 id="lcen-heading" className="enquete-h2 mt-1.5">
          {t("lcenHeading")}
        </h2>

        <dl className="mt-6 grid grid-cols-1 gap-x-12 gap-y-7 md:grid-cols-2">
          <div className="border-t-[2px] border-[var(--ochre)] pt-3">
            <dt className="editorial-kicker text-[var(--ink)]">
              {t("lcenNatureLabel")}
            </dt>
            <dd className="mx-0 mb-0 mt-2 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              {t("lcenNatureBody")}
            </dd>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-3">
            <dt className="editorial-kicker text-[var(--ink)]">
              {t("lcenContactLabel")}
            </dt>
            <dd className="mx-0 mb-0 mt-2 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              <p className="mb-2 mt-0">{t("lcenContactBody")}</p>
              <a
                href={`mailto:${contactEmail}`}
                className="editorial-link font-medium"
              >
                {contactEmail}
              </a>
            </dd>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-3">
            <dt className="editorial-kicker text-[var(--ink)]">
              {t("lcenHostLabel")}
            </dt>
            <dd className="mx-0 mb-0 mt-2 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              <p className="mb-1.5 mt-0 font-serif text-[1rem] font-medium text-[var(--ink)]">
                {t("lcenHostName")}
              </p>
              <p className="m-0">{t("lcenHostBody")}</p>
            </dd>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-3">
            <dt className="editorial-kicker text-[var(--ink)]">
              {t("lcenOpenScienceLabel")}
            </dt>
            <dd className="mx-0 mb-0 mt-2 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              <p className="mb-2.5 mt-0">{t("lcenOpenScienceBody")}</p>
              <Link
                href="/methode#donnees-ouvertes"
                className="editorial-link text-[0.86rem]"
              >
                {t("lcenMethodLink")}
              </Link>
            </dd>
          </div>
        </dl>
      </section>

      {/* 02 · Politique de confidentialité (CNIL / RGPD, art. 9) */}
      <section
        id="confidentialite-cnil"
        aria-labelledby="privacy-heading"
        className="scroll-mt-16 border-b border-[var(--rule)] py-9"
      >
        <div className="editorial-kicker">{t("privacyKicker")}</div>
        <h2 id="privacy-heading" className="enquete-h2 mt-1.5">
          {t("privacyHeading")}
        </h2>
        <p className="mb-0 mt-3 max-w-[68ch] font-serif text-[1rem] leading-[1.55] text-[var(--ink-muted)]">
          {t("privacyLead")}
        </p>

        <div className="mt-7 grid grid-cols-1 gap-x-12 gap-y-8 lg:grid-cols-2">
          <div className="border-t-[2px] border-[var(--ochre)] pt-3.5">
            <h3 className="mb-3 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
              {t("privacyZeroHeading")}
            </h3>
            <ul className="m-0 list-none space-y-3 p-0 text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
              <li className="border-l-2 border-[var(--rule-axis)] pl-3.5">
                {t("privacyPointCookies")}
              </li>
              <li className="border-l-2 border-[var(--rule-axis)] pl-3.5">
                {t("privacyPointAccount")}
              </li>
              <li className="border-l-2 border-[var(--rule-axis)] pl-3.5">
                {t("privacyPointIp")}
              </li>
            </ul>
          </div>

          <div className="space-y-6">
            <div className="border-t border-[var(--rule-axis)] pt-3.5">
              <h3 className="mb-2 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
                {t("privacyThresholdHeading")}
              </h3>
              <p className="mb-3 mt-0 max-w-[62ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
                {t("privacyThresholdBody")}
              </p>
              <p className="m-0 max-w-[62ch] border-l-2 border-[var(--ochre)] pl-3.5 font-serif text-[0.9rem] italic leading-[1.55] text-[var(--ink)]">
                {t("privacySampleDisclaimer")}
              </p>
            </div>

            <div className="border-t border-[var(--rule)] pt-3.5">
              <h3 className="mb-2 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
                {t("privacyThirdPartyHeading")}
              </h3>
              <p className="m-0 max-w-[62ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
                {t("privacyThirdPartyBody")}
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 03 · Droit de réponse et signalement d’erreur (Loi du 29 juillet 1881) */}
      <section
        id="droit-de-reponse"
        aria-labelledby="reply-heading"
        className="scroll-mt-16 border-b border-[var(--rule)] py-9"
      >
        <div className="editorial-kicker">{t("replyKicker")}</div>
        <h2 id="reply-heading" className="enquete-h2 mt-1.5">
          {t("replyHeading")}
        </h2>
        <p className="mb-0 mt-3 max-w-[68ch] font-serif text-[1rem] leading-[1.55] text-[var(--ink-muted)]">
          {t("replyLead")}
        </p>

        <div className="mt-7 grid grid-cols-1 gap-x-12 gap-y-8 lg:grid-cols-2">
          <div className="border-t border-[var(--rule-axis)] pt-3.5">
            <h3 className="mb-3 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
              {t("replyProcedureHeading")}
            </h3>
            <ol className="m-0 list-none space-y-3 p-0 text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
              <li className="grid grid-cols-[26px_minmax(0,1fr)] gap-2">
                <span className="tabular font-mono text-[0.78rem] text-[var(--ink-faint)]">
                  01
                </span>
                <span>{t("replyStep1")}</span>
              </li>
              <li className="grid grid-cols-[26px_minmax(0,1fr)] gap-2">
                <span className="tabular font-mono text-[0.78rem] text-[var(--ink-faint)]">
                  02
                </span>
                <span>{t("replyStep2")}</span>
              </li>
              <li className="grid grid-cols-[26px_minmax(0,1fr)] gap-2">
                <span className="tabular font-mono text-[0.78rem] text-[var(--ink-faint)]">
                  03
                </span>
                <span>{t("replyStep3")}</span>
              </li>
            </ol>
            <div className="mt-4">
              <a
                href={`mailto:${contactEmail}?subject=${encodeURIComponent(mailtoSubject)}`}
                className="editorial-link text-[0.88rem] font-medium"
              >
                {t("replyContactCta")} ({contactEmail})
              </a>
            </div>
          </div>

          <div className="border-t-[2px] border-[var(--ochre)] pt-3.5">
            <h3 className="mb-2.5 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
              {t("replyRevisionHeading")}
            </h3>
            <p className="m-0 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              {t("replyRevisionBody")}
            </p>
          </div>
        </div>
      </section>

      {/* 04 · Loi du 19 juillet 1977 (sondages) & Iconographie */}
      <section
        id="sondages-iconographie"
        aria-labelledby="polls-credits-heading"
        className="scroll-mt-16 py-9"
      >
        <div className="editorial-kicker">{t("pollsCreditsKicker")}</div>
        <h2 id="polls-credits-heading" className="enquete-h2 mt-1.5">
          {t("pollsCreditsHeading")}
        </h2>

        <div className="mt-6 grid grid-cols-1 gap-x-12 gap-y-8 md:grid-cols-2">
          <div className="border-t border-[var(--rule-axis)] pt-3.5">
            <h3 className="mb-2 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
              {t("pollsHeading")}
            </h3>
            <p className="mb-3 mt-0 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              {t("pollsBody", {
                institutes: corpus.summary.certifiedInstitutes.length,
                polls: corpus.summary.totalPolls,
              })}
            </p>
            <Link
              href="/methode#registre-sondages"
              className="editorial-link text-[0.86rem]"
            >
              {t("pollsLink")}
            </Link>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-3.5">
            <h3 className="mb-2 mt-0 font-serif text-[1.15rem] font-normal text-[var(--ink)]">
              {t("creditsHeading")}
            </h3>
            <p className="mb-3 mt-0 max-w-[62ch] text-[0.9rem] leading-[1.6] text-[var(--ink-muted)]">
              {t("creditsBody", {
                count: corpus.summary.totalPortraitCredits,
              })}
            </p>
            <Link
              href="/methode#credits"
              className="editorial-link text-[0.86rem]"
            >
              {t("creditsLink", {
                count: corpus.summary.totalPortraitCredits,
              })}
            </Link>
          </div>
        </div>

        {/* Quiet broadsheet footer links */}
        <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-[var(--rule)] pt-4 text-[0.86rem]">
          <Link href="/boussole" className="editorial-link">
            {t("backToCompass")}
          </Link>
          <Link href="/methode" className="editorial-link">
            {t("openMethod")}
          </Link>
        </div>
      </section>
    </article>
  );
}
