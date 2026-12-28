import { Link } from "@/i18n/navigation";
import type { PolicyDomain } from "@/lib/schemas";
import type { HomeCopy } from "./home-copy";
import styles from "./home.module.css";

/** One subject with its name and the count of checked statements. The server builds it. */
export interface HomeSubjectEntry {
  domain: PolicyDomain;
  label: string;
  checked: number;
}

/** The eight subjects as a quiet two-column list. Each row opens the list of checks. */
export function HomeSubjects({
  subjects,
  copy,
}: {
  subjects: readonly HomeSubjectEntry[];
  copy: HomeCopy;
}) {
  return (
    <section className={styles.band} aria-labelledby="home-subjects-title">
      <h2 id="home-subjects-title" className={styles.bandTitle}>
        {copy.subjectsTitle}
      </h2>
      <ul className={styles.subjects}>
        {subjects.map((s) => (
          <li key={s.domain} className={styles.subject}>
            <Link href={`/verifications?sujet=${s.domain}`} className={styles.subjectLink}>
              <span className={styles.subjectName}>{s.label}</span>
              <span className={styles.subjectCount}>{copy.subjectCount(s.checked)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
