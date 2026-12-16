import type { Metadata } from "next";
import { routing, type AppLocale } from "@/i18n/routing";

/**
 * Canonical SEO, OpenGraph, Twitter Card, and hreflang metadata helpers for
 * France 2027 — Bas les masques (Contract D).
 *
 * Uses `NEXT_PUBLIC_SITE_URL` when configured and safely falls back to the
 * canonical production domain so SSG builds, `robots.ts`, `sitemap.ts`, and
 * per-route `generateMetadata()` stay strictly synchronized.
 */

export const DEFAULT_SITE_URL = "https://france2027-baslesmasques.fr";
export const DEFAULT_SITE_NAME = "France 2027 — Bas les masques";
export const DEFAULT_CONTACT_EMAIL = "contact@france2027-baslesmasques.fr";

/**
 * Resolve the canonical public site origin without a trailing slash.
 * Invalid or empty environment values fall back cleanly to `DEFAULT_SITE_URL`.
 */
export function getSiteUrl(): string {
  const raw = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  if (!raw) {
    return DEFAULT_SITE_URL;
  }

  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return DEFAULT_SITE_URL;
    }
    const cleanPath = parsed.pathname.replace(/\/+$/, "");
    return `${parsed.origin}${cleanPath}`;
  } catch {
    return DEFAULT_SITE_URL;
  }
}

/**
 * Resolve `metadataBase` as a valid `URL` instance for Next.js Metadata API.
 */
export function getSiteUrlObject(): URL {
  return new URL(`${getSiteUrl()}/`);
}

/**
 * Resolve the public editorial & legal contact address from
 * `NEXT_PUBLIC_CONTACT_EMAIL`, falling back cleanly when unset.
 */
export function getEditorialContactEmail(): string {
  const raw = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim();
  if (raw && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(raw)) {
    return raw;
  }
  return DEFAULT_CONTACT_EMAIL;
}

/**
 * Normalize a locale-agnostic path (`""`, `"/"`, `"/themes"`, `"/themes/..."`)
 * into either `""` (home) or `"/segment/..."` without a trailing slash.
 */
function normalizeRoutePath(routePath: string): string {
  const trimmed = routePath.trim();
  if (!trimmed || trimmed === "/") {
    return "";
  }
  const withLeading = trimmed.startsWith("/") ? trimmed : `/${trimmed}`;
  return withLeading.replace(/\/+$/, "");
}

/**
 * Build the absolute canonical URL for a given locale and locale-agnostic path.
 */
export function buildLocalizedUrl(
  locale: AppLocale,
  routePath: string = "",
): string {
  const suffix = normalizeRoutePath(routePath);
  return `${getSiteUrl()}/${locale}${suffix}`;
}

/**
 * Build bilingual `hreflang` alternates (`fr`, `en`, `x-default`) for a route.
 */
export function buildLanguageAlternates(routePath: string = ""): {
  fr: string;
  en: string;
  "x-default": string;
} {
  return {
    fr: buildLocalizedUrl("fr", routePath),
    en: buildLocalizedUrl("en", routePath),
    "x-default": buildLocalizedUrl(routing.defaultLocale, routePath),
  };
}

export interface BuildPageMetadataOptions {
  locale: AppLocale;
  routePath?: string;
  title: string;
  description: string;
  siteName?: string;
  openGraphType?: "website" | "article";
}

/**
 * Construct complete Next.js `Metadata` including `metadataBase`, canonical
 * URL, bilingual `hreflang` alternates (`fr`, `en`, `x-default`), OpenGraph,
 * and Twitter summary card tags.
 */
export function buildPageMetadata({
  locale,
  routePath = "",
  title,
  description,
  siteName = DEFAULT_SITE_NAME,
  openGraphType = "website",
}: BuildPageMetadataOptions): Metadata {
  const canonicalUrl = buildLocalizedUrl(locale, routePath);
  const ogLocale = locale === "fr" ? "fr_FR" : "en_US";
  const alternateOgLocale = locale === "fr" ? "en_US" : "fr_FR";

  return {
    metadataBase: getSiteUrlObject(),
    title,
    description,
    alternates: {
      canonical: canonicalUrl,
      languages: buildLanguageAlternates(routePath),
    },
    openGraph: {
      type: openGraphType,
      locale: ogLocale,
      alternateLocale: [alternateOgLocale],
      url: canonicalUrl,
      siteName,
      title,
      description,
    },
    twitter: {
      card: "summary",
      title,
      description,
    },
  };
}
