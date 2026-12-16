import type { MetadataRoute } from "next";
import { getSiteUrl } from "@/lib/seo";

/**
 * Static `/robots.txt` metadata route (Contract D).
 * Permits crawling of all public bilingual editorial routes while disallowing
 * internal `/api/` endpoints, and advertises the bilingual XML sitemap.
 */
export default function robots(): MetadataRoute.Robots {
  const siteUrl = getSiteUrl();

  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/api/"],
    },
    sitemap: `${siteUrl}/sitemap.xml`,
  };
}
