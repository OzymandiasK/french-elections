import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";

export default createMiddleware(routing);

export const config = {
  matcher: [
    // Match all pathnames except Next.js internals, API routes, metadata routes
    // (`robots.txt`, `sitemap.xml`), and static files so crawlers receive HTTP 200
    // directly with zero locale redirect and zero `Set-Cookie`.
    "/((?!api|_next|_vercel|portraits|robots\\.txt|sitemap\\.xml|.*\\..*).*)",
  ],
};
