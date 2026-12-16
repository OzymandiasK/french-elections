"use client";

import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { useModeMasque } from "./ModeMasqueContext";

export function MastheadNav() {
  const t = useTranslations("nav");
  const locale = useLocale();
  const pathname = usePathname();
  const { masked, toggleMasked } = useModeMasque();

  const items = [
    { href: "/", label: t("compass"), match: (p: string) => p === "/" },
    {
      href: "/themes",
      label: t("themes"),
      match: (p: string) => p.startsWith("/themes"),
    },
    {
      href: "/comparer",
      label: t("compare"),
      match: (p: string) =>
        p.startsWith("/comparer") || p.startsWith("/candidats"),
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
          <span className="masthead-brand-sub hidden md:inline">
            {t("brandSub")}
          </span>
        </Link>

        <nav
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

          <div
            className="lang-switch"
            role="group"
            aria-label={t("languageLabel")}
          >
            <Link
              href={pathname}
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
              href={pathname}
              locale="en"
              aria-current={locale === "en" ? "true" : undefined}
              className="lang-link"
            >
              EN
            </Link>
          </div>
        </div>
      </div>
    </header>
  );
}
