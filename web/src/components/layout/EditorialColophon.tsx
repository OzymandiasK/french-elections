"use client";

import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { PortraitManifestCredit } from "@/lib/schemas";
import { useModeMasque } from "./ModeMasqueContext";

interface EditorialColophonProps {
  credits: readonly PortraitManifestCredit[];
  totalCredits: number;
}

export function EditorialColophon({
  credits,
  totalCredits,
}: EditorialColophonProps) {
  const t = useTranslations("colophon");
  const { masked } = useModeMasque();

  const previewCredits = credits.slice(0, 6);

  return (
    <footer className="mx-auto max-w-[var(--page-max)] px-[var(--gutter)] pb-14">
      <div className="colophon">
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-4">
          <h2 className="m-0 font-serif text-[1.25rem] font-normal italic text-[var(--ink)]">
            {t("title")}
          </h2>
          <span className="editorial-kicker">{t("subtitle")}</span>
        </div>

        <div className="grid grid-cols-1 gap-8 text-[0.84rem] leading-[1.58] text-[var(--ink-muted)] md:grid-cols-3 md:gap-10">
          <div>
            <h3 className="editorial-kicker mb-2 text-[var(--ink)]">
              {t("methodHeading")}
            </h3>
            <p className="mb-2.5 mt-0">{t("methodP1")}</p>
            <p className="m-0">{t("methodP2")}</p>
          </div>

          <div>
            <h3 className="editorial-kicker mb-2 text-[var(--ink)]">
              {t("lawHeading")}
            </h3>
            <p className="mb-2.5 mt-0">{t("lawP1")}</p>
            <p className="mb-2.5 mt-0">{t("lawP2")}</p>
            <Link
              href="/mentions-legales"
              className="editorial-link text-[0.8rem]"
            >
              {t("legalLink")}
            </Link>
          </div>

          <div>
            <h3 className="editorial-kicker mb-2 text-[var(--ink)]">
              {t("creditsHeading")}
            </h3>
            <p className="mb-2.5 mt-0">{t("creditsNote")}</p>

            {!masked && previewCredits.length > 0 && (
              <ul className="m-0 mb-2.5 grid list-none gap-1.5 p-0 text-[0.78rem] leading-[1.4] text-[var(--ink-faint)]">
                {previewCredits.map((credit) => (
                  <li key={credit.candidate_id}>
                    <span className="text-[var(--ink-muted)]">
                      {credit.name}
                    </span>
                    {" — "}
                    <a
                      href={credit.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="editorial-link"
                    >
                      {credit.author} ({credit.license})
                    </a>
                  </li>
                ))}
              </ul>
            )}

            <Link
              href="/methode#credits"
              className="editorial-link text-[0.8rem]"
            >
              {t("showAllCredits", { count: totalCredits })}
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
