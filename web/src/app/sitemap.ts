import type { MetadataRoute } from "next";
import { routing } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildLanguageAlternates, buildLocalizedUrl } from "@/lib/seo";

interface SitemapRouteSpec {
  path: string;
  changeFrequency: NonNullable<
    MetadataRoute.Sitemap[number]["changeFrequency"]
  >;
  priority: number;
}

/**
 * Static `/sitemap.xml` metadata route (Contract D).
 * Enumerates every bilingual static route for both `fr` and `en` — including
 * all topic briefs (`/themes/[slug]`), all tracked candidate dossiers
 * (`/candidats/[slug]`), `/comparer`, `/quiz`, `/methode`, and
 * `/mentions-legales` — with full `alternates.languages` hreflang links.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const corpus = getCorpusData();
  const parsedDate = new Date(`${corpus.summary.asOfDate}T00:00:00Z`);
  const lastModified = Number.isNaN(parsedDate.getTime())
    ? new Date()
    : parsedDate;

  const routeSpecs: SitemapRouteSpec[] = [
    { path: "", changeFrequency: "daily", priority: 1.0 },
    { path: "/themes", changeFrequency: "weekly", priority: 0.9 },
    ...corpus.topicBriefs.map((brief) => ({
      path: `/themes/${brief.slug}`,
      changeFrequency: "weekly" as const,
      priority: 0.85,
    })),
    ...corpus.candidates.map((candidate) => ({
      path: `/candidats/${candidate.id}`,
      changeFrequency:
        candidate.status === "active"
          ? ("daily" as const)
          : ("weekly" as const),
      priority: candidate.status === "active" ? 0.85 : 0.6,
    })),
    { path: "/comparer", changeFrequency: "weekly", priority: 0.8 },
    { path: "/quiz", changeFrequency: "weekly", priority: 0.9 },
    { path: "/methode", changeFrequency: "weekly", priority: 0.8 },
    { path: "/mentions-legales", changeFrequency: "monthly", priority: 0.4 },
  ];

  return routeSpecs.flatMap((route) => {
    const languages = buildLanguageAlternates(route.path);
    return routing.locales.map((locale) => ({
      url: buildLocalizedUrl(locale, route.path),
      lastModified,
      changeFrequency: route.changeFrequency,
      priority: route.priority,
      alternates: {
        languages,
      },
    }));
  });
}
