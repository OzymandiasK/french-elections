import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { StatementView } from "@/lib/statements";
import { EvidenceField } from "./EvidenceField";
import { HomeCandidates, type HomeCandidateEntry } from "./HomeCandidates";
import { HomeStatement } from "./HomeStatement";
import { HomeSubjects, type HomeSubjectEntry } from "./HomeSubjects";
import { HOME_COPY } from "./home-copy";
import styles from "./home.module.css";

export interface HomeViewProps {
  locale: AppLocale;
  /** Statements with a verdict or an open question. Value choices are not counted. */
  checkedCount: number;
  candidateCount: number;
  /** The statements of the day, one for each candidate in turn. */
  series: StatementView[];
  /** All statements, for the evidence field. */
  statements: StatementView[];
  subjects: HomeSubjectEntry[];
  candidates: HomeCandidateEntry[];
}

/**
 * The home page. First screen: the question of the site and one checked statement.
 * Second screen: all statements on one field. Then the ways in: subjects, candidates, tools.
 */
export function HomeView({
  locale,
  checkedCount,
  candidateCount,
  series,
  statements,
  subjects,
  candidates,
}: HomeViewProps) {
  const copy = HOME_COPY[locale];
  return (
    <div className={styles.home}>
      <header className={styles.head}>
        <h1 className={styles.title}>
          <span className={styles.titleSubject}>{copy.titleSubject}</span>{" "}
          <span className={styles.titleQuestion}>{copy.titleQuestion}</span>
        </h1>
        <p className={styles.lede}>{copy.lede(checkedCount, candidateCount)}</p>
      </header>

      <HomeStatement series={series} />

      <div className={styles.field}>
        <EvidenceField statements={statements} />
      </div>

      <div className={styles.ways}>
        <HomeSubjects subjects={subjects} copy={copy} />
        <HomeCandidates candidates={candidates} />
        <section className={styles.band} aria-labelledby="home-other-title">
          <h2 id="home-other-title" className={styles.bandTitle}>
            {copy.otherWays}
          </h2>
          <div className={styles.closing}>
            <p className={styles.tools}>
              <Link href="/quiz" className="editorial-link">
                {copy.quiz}
              </Link>
              <span className={styles.toolNote}>, {copy.quizNote}.</span>
              <br />
              <Link href="/boussole" className="editorial-link">
                {copy.compass}
              </Link>
              <span className={styles.toolNote}>, {copy.compassNote}.</span>
            </p>
            <p className={styles.method}>
              {copy.method}{" "}
              <Link href="/methode" className="editorial-link">
                {copy.methodLink}
              </Link>
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
