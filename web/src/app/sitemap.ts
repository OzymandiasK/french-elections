import type { MetadataRoute } from "next";
import { routing } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { getStatements } from "@/lib/statements";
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
 * It lists each bilingual route for `fr` and `en`, with hreflang links:
 * the checks (`/verifications` and one page for each statement), the
 * candidates (`/candidats` and each dossier), the topics, `/boussole`,
 * `/comparer`, `/quiz`, `/methode` and `/mentions-legales`.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const corpus = getCorpusData();
  const parsedDate = new Date(`${corpus.summary.asOfDate}T00:00:00Z`);
  const lastModified = Number.isNaN(parsedDate.getTime())
    ? new Date()
    : parsedDate;

  const routeSpecs: SitemapRouteSpec[] = [
    { path: "", changeFrequency: "daily", priority: 1.0 },
    { path: "/verifications", changeFrequency: "daily", priority: 0.95 },
    ...getStatements().map((statement) => ({
      path: `/verifications/${statement.slug}`,
      changeFrequency: "weekly" as const,
      priority: 0.7,
    })),
    { path: "/candidats", changeFrequency: "weekly", priority: 0.9 },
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
    { path: "/boussole", changeFrequency: "daily", priority: 0.85 },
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
