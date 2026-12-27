"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { useModeMasque } from "./ModeMasqueContext";
import { useTheme } from "./ThemeContext";

export function MastheadNav() {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const { masked, toggleMasked } = useModeMasque();
  const { isDark, mounted, toggleTheme } = useTheme();
  const navRef = useRef<HTMLElement>(null);

  // On a narrow phone the row of sections scrolls. Bring the active one into view.
  // This moves only the row, never the page.
  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!nav || !active || nav.scrollWidth <= nav.clientWidth) return;
    const overflowRight = active.offsetLeft + active.offsetWidth - nav.clientWidth;
    nav.scrollLeft = Math.max(0, overflowRight + 24);
  }, [pathname]);
  const themeLabel = mounted
    ? isDark
      ? t("themeToLight")
      : t("themeToDark")
    : t("themeToggleAria");

  // Six sections. "Candidats" also covers the comparison pages.
  const items = [
    {
      href: "/verifications",
      label: t("verifications"),
      match: (p: string) => p.startsWith("/verifications"),
    },
    {
      href: "/candidats",
      label: t("candidates"),
      match: (p: string) =>
        p.startsWith("/candidats") || p.startsWith("/comparer"),
    },
    {
      href: "/themes",
      label: t("themes"),
      match: (p: string) => p.startsWith("/themes"),
    },
    {
      href: "/boussole",
      label: t("compass"),
      match: (p: string) => p.startsWith("/boussole"),
    },
    {
      href: "/quiz",
      label: t("quiz"),
      match: (p: string) => p.startsWith("/quiz"),
    },
    {
      href: "/methode",
      label: t("method"),
      match: (p: string) => p.startsWith("/methode"),
    },
  ];

  return (
    <header className="masthead-bar">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:bg-[var(--paper-elevated)] focus:px-3 focus:py-1 focus:text-sm focus:text-[var(--ink)]"
      >
        {t("skipToContent")}
      </a>
      <div className="masthead-bar-inner">
        <Link href="/" className="masthead-brand">
          <span
            aria-hidden="true"
            className="inline-block h-[2px] w-4 bg-[var(--ochre)] self-center"
          />
          <span className="masthead-brand-title">{t("brand")}</span>
          <span className="masthead-brand-sub">
            {t("brandSub")}
          </span>
        </Link>

        <nav
          ref={navRef}
          aria-label={t("primaryNavLabel")}
          className="masthead-nav-links"
        >
          {items.map((item) => {
            const isActive = item.match(pathname);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className="masthead-nav-link"
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="masthead-utilities">
          <button
            type="button"
            onClick={toggleMasked}
            aria-pressed={masked}
            className="inline-flex items-center gap-1.5 whitespace-nowrap text-[0.74rem] sm:text-[0.78rem] text-[var(--accent)] border-b border-[var(--ochre)] pb-[1px] transition-colors duration-150 hover:text-[var(--accent-hover)]"
          >
            <span>{masked ? t("unmaskShort") : t("maskShort")}</span>
          </button>

          <button
            type="button"
            onClick={toggleTheme}
            className="theme-toggle-btn"
            data-testid="theme-toggle"
            aria-label={themeLabel}
            title={themeLabel}
            aria-pressed={mounted ? isDark : undefined}
          >
            <svg
              className="theme-icon-sun"
              width={16}
              height={16}
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.5}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2.5v2.2M12 19.3v2.2M4.93 4.93l1.56 1.56M17.51 17.51l1.56 1.56M2.5 12h2.2M19.3 12h2.2M4.93 19.07l1.56-1.56M17.51 6.49l1.56-1.56" />
            </svg>
            <svg
              className="theme-icon-moon"
              width={16}
              height={16}
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.5}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M20.2 14.3A8.2 8.2 0 0 1 9.7 3.8a8.5 8.5 0 1 0 10.5 10.5Z" />
            </svg>
          </button>

          <div
            className="lang-switch"
            role="group"
            aria-label={t("languageLabel")}
          >
            <Suspense fallback={<LanguageLinks query="" />}>
              <LanguageLinksWithQuery />
            </Suspense>
          </div>
        </div>
      </div>
    </header>
  );
}

/** The language links keep the address, with its filters. */
function LanguageLinks({ query }: { query: string }) {
  const locale = useLocale();
  const pathname = usePathname();
  const href = query ? `${pathname}?${query}` : pathname;
  return (
    <>
      <Link
        href={href}
        locale="fr"
        aria-current={locale === "fr" ? "true" : undefined}
        className="lang-link"
      >
        FR
      </Link>
      <span aria-hidden="true" className="text-[var(--rule-strong)]">
        /
      </span>
      <Link
        href={href}
        locale="en"
        aria-current={locale === "en" ? "true" : undefined}
        className="lang-link"
      >
        EN
      </Link>
    </>
  );
}

/** Static pages have no query on the server, so this part waits for the browser. */
function LanguageLinksWithQuery() {
  return <LanguageLinks query={useSearchParams().toString()} />;
}
