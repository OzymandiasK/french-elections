import { useLocale } from "next-intl";
import type { CSSProperties } from "react";
import type { AppLocale } from "@/i18n/routing";
import type { ConsensusStrength } from "@/lib/schemas";
import type { VerdictKind } from "@/lib/verdict";
import { STATEMENT_COPY } from "./copy";
import { scaleLabel } from "./display";
import styles from "./statement.module.css";

interface EvidenceScaleProps {
  score: number | null;
  readings: number[];
  consensus: ConsensusStrength | null;
  kind: VerdictKind;
  size?: "small" | "medium";
}

const TICKS = [20, 40, 60, 80];

const clamp = (value: number) => Math.min(100, Math.max(0, value));
const at = (value: number): CSSProperties => ({ left: `${clamp(value)}%` });

/**
 * A thin line from 0 (contradicted) to 100 (confirmed).
 * The thick segment is the span of the two blind readings. The mark is the result.
 * The shape of the mark tells the strength of the evidence; the text says it too.
 */
export function EvidenceScale({ score, readings, consensus, kind, size = "small" }: EvidenceScaleProps) {
  const locale = useLocale() as AppLocale;
  const copy = STATEMENT_COPY[locale];
  if (kind === "value" || kind === "pending") return null;

  const open = kind === "open" || score === null;
  const low = readings[0];
  const high = readings[readings.length - 1];
  const shape = consensus === "high" ? "full" : consensus === "contested" ? "split" : "ring";

  return (
    <div
      role="img"
      aria-label={scaleLabel(open ? null : score, readings, locale)}
      className={`${styles.scale} ${size === "medium" ? styles.scaleMedium : ""}`}
    >
      <div className={`${styles.scaleTrack} ${open ? styles.scaleOpen : ""}`}>
        {TICKS.map((tick) => (
          <span key={tick} className={styles.scaleTick} style={at(tick)} />
        ))}
        {!open && low !== undefined && high !== undefined && high > low && (
          <span
            className={styles.scaleSpan}
            style={{ left: `${clamp(low)}%`, width: `${clamp(high) - clamp(low)}%` }}
          />
        )}
        {!open && score !== null && (
          <span className={styles.scaleMark} data-shape={shape} style={at(score)}>
            {shape === "split" && (
              <>
                <span className={styles.scaleHalf} data-side="left" />
                <span className={styles.scaleHalf} data-side="right" />
              </>
            )}
          </span>
        )}
      </div>
      {size === "medium" && (
        <div className={styles.scaleEnds} aria-hidden="true">
          <span>{copy.scaleLow}</span>
          <span>{copy.scaleHigh}</span>
        </div>
      )}
    </div>
  );
}
