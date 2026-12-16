import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales: ["fr", "en"],
  defaultLocale: "fr",
  localePrefix: "always",
  // CNIL / GDPR Art. 9 strict zero-cookie posture (D30):
  // Locale is always explicit in the URL prefix (`/fr`, `/en`), so disable
  // `next-intl`'s `NEXT_LOCALE` cookie completely.
  localeCookie: false,
});

export type AppLocale = (typeof routing.locales)[number];
