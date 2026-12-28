"use client";

import { useCallback, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link, useRouter } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { StatementView } from "@/lib/statements";
import { CORE_DOMAINS, type PolicyDomain } from "@/lib/schemas";
import { ANSWERS, EVIDENCE_WORDS, TYPE_WORDS, getVerdict } from "@/lib/verdict";
import { formatEditorialDate } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import {
  NARROW_WIDTH, SIDE_KEYS, WIDE_WIDTH, groupOrder, initialSelection, layoutField, moveSelection,
  nearestMark, summarize, xAt, type FieldLayout, type GroupKey, type Move, type RowKey, type RowLayout,
} from "./evidence-field-layout";
import { FIELD_COPY, curl } from "./field-copy";
import styles from "./field.module.css";

const KEYS: Record<string, Move> = {
  ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down", Home: "first", End: "last",
};
const TIERS = ["contradicted", "mostly_contradicted", "mixed_nuanced", "mostly_supported", "supported"] as const;

interface MarkProps {
  row: RowLayout;
  layout: FieldLayout;
  selected: string | null;
  isActive: (id: string) => boolean;
  label: (id: string) => string;
  /** The DOM carries the slug, never the claim id: some claim ids hold a name. */
  slug: (id: string) => string;
  onPick: (id: string) => void;
  className: string;
}

/** One row of marks for one layout. Each mark is a short line, like a line of text. */
function RowSvg({ row, layout, selected, isActive, label, slug, onPick, className }: MarkProps) {
  const g = layout.geometry;
  const w = g.markW;
  const h = g.markH;
  const pick = (e: PointerEvent<SVGSVGElement>) => {
    // Mouse: hover selects. Touch and pen: a press or a drag selects the nearest mark.
    if (e.pointerType !== "mouse" && e.type === "pointermove" && e.buttons === 0) return;
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const x = ((e.clientX - box.left) * g.width) / box.width;
    const y = ((e.clientY - box.top) * row.height) / box.height;
    const id = nearestMark(row, x, y, isActive);
    if (id) onPick(id);
  };
  return (
    <svg
      className={`${styles.rowSvg} ${className}`}
      viewBox={`0 0 ${g.width} ${row.height}`}
      onPointerMove={pick}
      onPointerDown={pick}
    >
      {[20, 40, 60, 80].map((s) => (
        <line key={s} className={styles.zoneLine} x1={xAt(s, g)} x2={xAt(s, g)} y1={0} y2={row.height} />
      ))}
      {row.marks
        .filter((m) => m.id === selected)
        .map((m) => (
          <line key="guide" className={styles.guide} x1={m.x} x2={m.x} y1={0} y2={row.height} />
        ))}
      {row.marks.map((m) => {
        const on = m.id === selected;
        return (
          <g
            key={m.id}
            data-mark={slug(m.id)}
            className={styles.mark}
            data-active={isActive(m.id)}
            data-selected={on}
            transform={`translate(${m.x} ${m.y})`}
            tabIndex={on ? 0 : -1}
            role="button"
            aria-pressed={on}
            aria-label={label(m.id)}
          >
            <rect className={styles.hit} x={-(w + g.gap) / 2} y={-g.pitch / 2} width={w + g.gap} height={g.pitch} />
            <g className={styles.shape}>
              {row.key === "high" && <rect x={-w / 2} y={-h / 2} width={w} height={h} />}
              {row.key === "moderate" && (
                <rect className={styles.outline} x={-w / 2 + 0.6} y={-h / 2 + 0.6} width={w - 1.2} height={h - 1.2} />
              )}
              {row.key === "contested" && (
                <>
                  <rect x={-w / 2} y={-h / 2} width={w * 0.4} height={h} />
                  <rect x={w * 0.1} y={-h / 2} width={w * 0.4} height={h} />
                </>
              )}
            </g>
            <line className={styles.ochre} x1={-w / 2 - 2} x2={w / 2 + 2} y1={h / 2 + 2.6} y2={h / 2 + 2.6} />
          </g>
        );
      })}
    </svg>
  );
}

/** The sample of a row form, beside its label. */
function Sample({ kind }: { kind: RowKey }) {
  return (
    <svg aria-hidden="true" className={styles.sample} viewBox="0 0 16 4">
      {kind === "high" && <rect width={16} height={4} />}
      {kind === "moderate" && <rect className={styles.outline} x={0.6} y={0.6} width={14.8} height={2.8} />}
      {kind === "contested" && (
        <>
          <rect width={6.4} height={4} />
          <rect x={9.6} width={6.4} height={4} />
        </>
      )}
    </svg>
  );
}

export function EvidenceField({ statements }: { statements: StatementView[] }) {
  const locale = useLocale() as AppLocale;
  const copy = FIELD_COPY[locale];
  const tDomains = useTranslations("domains");
  const { masked } = useModeMasque();
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement>(null);
  const [subject, setSubject] = useState<PolicyDomain | "all">("all");
  const [picked, setPicked] = useState<string | null>(null);

  const wide = useMemo(() => layoutField(statements, WIDE_WIDTH), [statements]);
  const narrow = useMemo(() => layoutField(statements, NARROW_WIDTH), [statements]);
  const order = useMemo(() => groupOrder(wide), [wide]);
  const byId = useMemo(() => new Map(statements.map((s) => [s.id, s])), [statements]);
  const bySlug = useMemo(() => new Map(statements.map((s) => [s.slug, s.id])), [statements]);
  const slugOf = useCallback((id: string) => byId.get(id)?.slug ?? "", [byId]);
  const isActive = useCallback(
    (id: string) => subject === "all" || byId.get(id)?.domain === subject,
    [subject, byId],
  );
  const summary = useMemo(() => summarize(statements.filter((s) => isActive(s.id))), [statements, isActive]);
  const domains = useMemo(
    () => CORE_DOMAINS.filter((d) => statements.some((s) => s.domain === d)),
    [statements],
  );
  const dates = useMemo(() => statements.map((s) => s.date).sort(), [statements]);
  // A pick that the subject hides falls back to the default, so the panel is never empty.
  const selected = picked && isActive(picked) ? picked : initialSelection(wide, isActive);
  const current = selected ? byId.get(selected) : undefined;

  const verdictOf = useCallback(
    (s: StatementView) => getVerdict({ claimType: s.claimType, tier: s.tier, consensus: s.consensus }, locale),
    [locale],
  );
  const label = useCallback(
    (id: string) => {
      const s = byId.get(id);
      if (!s) return "";
      const v = verdictOf(s);
      return copy.markLabel(curl(s.proposition[locale]), v.answer, v.evidence);
    },
    [byId, verdictOf, copy, locale],
  );

  const focusMark = (id: string) => {
    const nodes = rootRef.current?.querySelectorAll<HTMLElement | SVGElement>(`[data-mark="${CSS.escape(slugOf(id))}"]`);
    for (const node of nodes ?? []) {
      if (node.getClientRects().length > 0) {
        node.focus();
        return;
      }
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const id = bySlug.get((e.target as Element).getAttribute?.("data-mark") ?? "");
    if (!id) return;
    const move = KEYS[e.key];
    if (move) {
      e.preventDefault();
      const next = moveSelection(order, id, move, isActive);
      setPicked(next);
      focusMark(next);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      const s = byId.get(id);
      if (e.key === "Enter" && s) router.push(`/verifications/${s.slug}`);
      else setPicked(id);
    }
  };

  const inset = (layout: FieldLayout) =>
    `${((layout.geometry.padX + layout.geometry.markW / 2) / layout.geometry.width) * 100}%`;
  const fieldStyle = { "--inset-wide": inset(wide), "--inset-narrow": inset(narrow) } as CSSProperties;
  const rowLabel = (key: GroupKey) =>
    key === "high" || key === "moderate" || key === "contested" ? EVIDENCE_WORDS[locale][key] : copy.side[key].title;
  const verdict = current ? verdictOf(current) : null;

  return (
    <section className={styles.root} aria-labelledby="evidence-field-title">
      <div className="rubrique-row">
        <span className="rubrique-left">
          <span className="rubrique-mark" aria-hidden="true" />
          <span className="rubrique-text">{copy.kicker}</span>
        </span>
      </div>
      <h2 id="evidence-field-title" className={`enquete-h2 ${styles.title}`}>
        {copy.title(summary.scored, summary.yes, summary.no, subject !== "all")}
      </h2>
      <p className={styles.scope}>
        {copy.scope(formatEditorialDate(dates[0] ?? "", locale), formatEditorialDate(dates.at(-1) ?? "", locale))}
      </p>

      <div className={styles.controls}>
        <label className={styles.lens}>
          <span>{copy.show}</span>
          <span className="sr-only">{copy.subjectLabel}</span>
          <select
            value={subject}
            onChange={(e) => setSubject(e.target.value as PolicyDomain | "all")}
            data-filtered={subject !== "all"}
            className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
          >
            <option value="all" className="bg-[var(--paper-elevated)] text-[var(--ink)]">{copy.allSubjects}</option>
            {domains.map((d) => (
              <option key={d} value={d} className="bg-[var(--paper-elevated)] text-[var(--ink)]">{tDomains(d)}</option>
            ))}
          </select>
        </label>
        <Link href="/verifications" className={`editorial-link ${styles.listLink}`}>{copy.seeList}</Link>
      </div>

      <div ref={rootRef} className={styles.board} onKeyDown={onKeyDown}>
        <div className={styles.field} style={fieldStyle} role="group" aria-label={copy.fieldLabel(summary.scored)}>
          <div className={styles.zones} aria-hidden="true">
            {TIERS.map((tier, i) => (
              <span key={tier} className={styles.zone} data-current={current?.tier === tier && current.kind === "scored"}>
                <span className={styles.zoneWord}>{ANSWERS[locale][tier]}</span>
                <span className={styles.zoneCount}>{copy.zoneCount(summary.zones[i] ?? 0)}</span>
              </span>
            ))}
          </div>
          {wide.rows.map((row, i) => (
            <div key={row.key} className={styles.row}>
              <p className={styles.rowLabel}>
                <Sample kind={row.key} />
                <span>{rowLabel(row.key)}</span>
                <span className={styles.rowCount}>{summary.groups[row.key]}</span>
              </p>
              <div className={styles.plot}>
                {[wide, narrow].map((layout, li) => (
                  <RowSvg
                    key={li}
                    row={layout.rows[i] as RowLayout}
                    layout={layout}
                    selected={selected}
                    isActive={isActive}
                    label={label}
                    slug={slugOf}
                    onPick={setPicked}
                    className={(li === 0 ? styles.wideOnly : styles.narrowOnly) ?? ""}
                  />
                ))}
              </div>
            </div>
          ))}
          <p className={styles.axis} aria-hidden="true">
            <span>← {copy.axisLeft}</span>
            <span>{copy.axisRight} →</span>
          </p>
        </div>

        <div className={styles.side}>
          {SIDE_KEYS.filter((key) => wide.side[key].length > 0).map((key) => (
            <div key={key} className={styles.sideGroup} role="group" aria-label={copy.side[key].title}>
              <p className={styles.sideTitle}>
                <span>{copy.side[key].title}</span>
                <span className={styles.rowCount}>{summary.groups[key]}</span>
              </p>
              <p className={styles.sideNote}>{copy.side[key].note}</p>
              <div className={styles.sideMarks}>
                {wide.side[key].map((id) => (
                  <button
                    key={id}
                    type="button"
                    data-mark={slugOf(id)}
                    data-form={key}
                    data-active={isActive(id)}
                    data-selected={id === selected}
                    tabIndex={id === selected ? 0 : -1}
                    aria-pressed={id === selected}
                    aria-label={label(id)}
                    className={styles.sideMark}
                    onPointerEnter={(e) => e.pointerType === "mouse" && isActive(id) && setPicked(id)}
                    onClick={() => setPicked(id)}
                  >
                    <span className={styles.sideStroke} />
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className={styles.reading}>
          {current && verdict && (
            <div key={current.id} className={styles.readingInner}>
              <p className="editorial-kicker">
                {tDomains(current.domain)} · {TYPE_WORDS[locale][current.claimType]}
              </p>
              <p className={styles.proposition}>{curl(current.proposition[locale])}</p>
              <p className={styles.meta}>
                <span className={styles.answer}>{verdict.answer}</span>
                {verdict.evidence && <span className={styles.evidence}>{verdict.evidence}</span>}
                <span className={styles.speaker}>
                  <CandidatePortrait
                    candidateName={masked ? copy.candidate(current.speaker.letter) : current.speaker.name}
                    maskedLetter={current.speaker.letter}
                    portraitPlateUrl={current.speaker.portraitUrl}
                    blindSealUrl={current.speaker.sealUrl}
                    ringColor="var(--rule-strong)"
                    size={26}
                  />
                  {masked ? copy.candidate(current.speaker.letter) : current.speaker.name}
                </span>
                <Link href={`/verifications/${current.slug}`} className={`editorial-link ${styles.more}`}>
                  {copy.readMore} →
                </Link>
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
