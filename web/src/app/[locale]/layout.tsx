import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import {
  Barlow_Condensed,
  Libre_Franklin,
  Spectral,
} from "next/font/google";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { EditorialColophon } from "@/components/layout/EditorialColophon";
import { MastheadNav } from "@/components/layout/MastheadNav";
import { ModeMasqueBanner } from "@/components/layout/ModeMasqueBanner";
import { ModeMasqueProvider } from "@/components/layout/ModeMasqueContext";
import { ThemeProvider } from "@/components/layout/ThemeContext";

const spectral = Spectral({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  style: ["normal", "italic"],
  variable: "--font-spectral",
  display: "swap",
});

const libreFranklin = Libre_Franklin({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-libre-franklin",
  display: "swap",
});

const barlowCondensed = Barlow_Condensed({
  subsets: ["latin"],
  weight: ["500", "600"],
  variable: "--font-barlow-condensed",
  display: "swap",
});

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
    routePath: "",
    title: t("siteTitle"),
    description: t("siteSubtitle"),
    siteName: t("siteTitle"),
  });
}

export default async function LocaleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) {
    notFound();
  }

  setRequestLocale(locale);
  const messages = await getMessages();
  const corpus = getCorpusData();

  return (
    <html
      lang={locale}
      className={`${spectral.variable} ${libreFranklin.variable} ${barlowCondensed.variable}`}
    >
      <body data-masked="false">
        <NextIntlClientProvider locale={locale} messages={messages}>
          <ThemeProvider>
            <ModeMasqueProvider>
              <MastheadNav />
              <ModeMasqueBanner />
              <main id="main-content" className="enquete-sheet">
                {children}
              </main>
              <EditorialColophon
                credits={corpus.portraitCredits}
                totalCredits={corpus.summary.totalPortraitCredits}
              />
            </ModeMasqueProvider>
          </ThemeProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
