import type { AppLocale } from "@/i18n/routing";
import type { ClaimType, EvidenceTier } from "@/lib/schemas";
import type { AnswerKey } from "./filters";

/**
 * Reader text of the /verifications pages. French typography: \u202F before : ; ! ? and %.
 * No model name: the two readings are "deux lectures indépendantes".
 */

export interface VerificationsCopy {
  rubrique: string;
  title: string;
  chapo: (count: number) => string;
  /** Words around the filter menus. The menus read as one sentence. */
  show: string;
  on: string;
  forWho: string;
  among: string;
  allAnswers: string;
  allSubjects: string;
  allCandidates: string;
  allTypes: string;
  labelAnswer: string;
  labelSubject: string;
  labelCandidate: string;
  labelType: string;
  answerWords: Record<AnswerKey, string>;
  typeWords: Record<ClaimType, string>;
  count: (shown: number, total: number) => string;
  /** Said when the list holds value choices only. */
  countValues: (count: number) => string;
  /** The value choices that the list leaves out, and the way to see them. */
  valuesLeftOut: (count: number) => string;
  valuesShow: string;
  clear: string;
  more: (count: number) => string;
  shownOf: (shown: number, total: number) => string;
  empty: string;
  emptyAction: string;
  listLabel: string;
}

export const LIST_COPY: Record<AppLocale, VerificationsCopy> = {
  fr: {
    rubrique: "Vérifications",
    title: "Tout ce que nous avons vérifié",
    chapo: (count) =>
      `${count} affirmations de candidats, de la plus récente à la plus ancienne. Pour chacune, une réponse et sa raison.`,
    show: "Montrer",
    on: "sur",
    forWho: "pour",
    among: "parmi",
    allAnswers: "toutes les réponses",
    allSubjects: "tous les sujets",
    allCandidates: "tous les candidats",
    allTypes: "tous les types",
    labelAnswer: "Réponse",
    labelSubject: "Sujet",
    labelCandidate: "Candidat",
    labelType: "Type d’affirmation",
    answerWords: {
      non: "les «\u202FNon\u202F»",
      "plutot-non": "les «\u202FPlutôt non\u202F»",
      "en-partie": "les «\u202FEn partie\u202F»",
      "plutot-oui": "les «\u202FPlutôt oui\u202F»",
      oui: "les «\u202FOui\u202F»",
      indecidable: "ce qu’on ne peut pas trancher",
      valeur: "les choix de valeur",
      "en-cours": "les vérifications en cours",
    },
    typeWords: {
      empirical_fact: "les faits",
      causal_policy: "les effets d’une mesure",
      fiscal_legal_feasibility: "la faisabilité",
      normative_value: "les choix de valeur",
    },
    count: (shown, total) =>
      shown === total
        ? `${total} affirmations`
        : `${shown} ${shown > 1 ? "affirmations" : "affirmation"} sur ${total}`,
    countValues: (count) => `${count} choix de valeur, que nous ne notons pas`,
    valuesLeftOut: (count) => `Non notés\u202F: ${count} choix de valeur.`,
    valuesShow: "Les lire",
    clear: "Retirer les filtres",
    more: (count) => `Afficher ${count} de plus`,
    shownOf: (shown, total) => `${shown} sur ${total} affichées`,
    empty: "Aucune affirmation ne répond à tous ces critères.",
    emptyAction: "Retirer les filtres et tout revoir",
    listLabel: "Affirmations vérifiées",
  },
  en: {
    rubrique: "Fact checks",
    title: "Everything we have checked",
    chapo: (count) =>
      `${count} statements by the candidates, newest first. For each one, an answer and its reason.`,
    show: "Show",
    on: "on",
    forWho: "for",
    among: "among",
    allAnswers: "all answers",
    allSubjects: "all subjects",
    allCandidates: "all candidates",
    allTypes: "all types",
    labelAnswer: "Answer",
    labelSubject: "Subject",
    labelCandidate: "Candidate",
    labelType: "Type of statement",
    answerWords: {
      non: "the “No” answers",
      "plutot-non": "the “Mostly no” answers",
      "en-partie": "the “In part” answers",
      "plutot-oui": "the “Mostly yes” answers",
      oui: "the “Yes” answers",
      indecidable: "what the evidence cannot settle",
      valeur: "the value choices",
      "en-cours": "the checks in progress",
    },
    typeWords: {
      empirical_fact: "facts",
      causal_policy: "effects of a measure",
      fiscal_legal_feasibility: "feasibility",
      normative_value: "value choices",
    },
    count: (shown, total) =>
      shown === total
        ? `${total} statements`
        : `${shown} ${shown === 1 ? "statement" : "statements"} of ${total}`,
    countValues: (count) => `${count} value ${count === 1 ? "choice" : "choices"}, which we do not grade`,
    valuesLeftOut: (count) => `Not graded: ${count} value choices.`,
    valuesShow: "Read them",
    clear: "Remove the filters",
    more: (count) => `Show ${count} more`,
    shownOf: (shown, total) => `${shown} of ${total} shown`,
    empty: "No statement matches all of these choices.",
    emptyAction: "Remove the filters and see them all",
    listLabel: "Checked statements",
  },
};

export interface DossierCopy {
  back: string;
  synthesis: string;
  steelman: string;
  counter: string;
  schools: string;
  assumptions: string;
  estimate: string;
  schoolSources: string;
  readings: string;
  readingsTwo: (a: string, b: string) => string;
  readingsOne: (a: string) => string;
  readingsNone: string;
  /** Why a third reading was necessary. One sentence for each real reason. */
  arbiterWhy: Record<ArbiterReason, string>;
  arbiter: (score: string) => string;
  agreed: (score: string) => string;
  openResult: string;
  evidenceStrength: (words: string) => string;
  method: string;
  valueTitle: string;
  valueBody: string;
  pendingTitle: string;
  pendingBody: string;
  sources: string;
  sourcesNone: string;
  stance: Record<"supporting" | "contradicting" | "contextual", string>;
  tier: Record<EvidenceTier, string>;
  doi: string;
  archive: string;
  localCopy: string;
  publishedOn: (date: string) => string;
  quoteLabel: string;
  excerptLabel: string;
  disclosure: string;
  titleMasked: string;
  quotesMasked: string;
  passageMasked: string;
  original: string;
  originalLink: (outlet: string) => string;
  originalMasked: string;
  unmask: string;
  video: string;
  videoNote: string;
  videoLoad: string;
  videoOpen: string;
  videoAt: (time: string) => string;
  revisions: string;
  revisionScore: (from: string, to: string) => string;
  around: string;
  previous: string;
  next: string;
  candidatePage: (name: string) => string;
  subjectPage: (subject: string) => string;
  briefPage: (title: string) => string;
  allChecks: string;
  colon: string;
}

export const DOSSIER_COPY: Record<AppLocale, DossierCopy> = {
  fr: {
    back: "Toutes les vérifications",
    synthesis: "Ce que montrent les preuves",
    steelman: "Le meilleur argument pour",
    counter: "Ce qui va contre",
    schools: "Les écoles de pensée",
    assumptions: "Hypothèse de départ",
    estimate: "Ce qu’elle estime",
    schoolSources: "Sources\u00A0",
    readings: "Comment nous avons tranché",
    readingsTwo: (a, b) =>
      `Deux lectures indépendantes ont noté l’affirmation sans connaître son auteur, de 0 (contredite) à 100 (confirmée)\u202F: ${a} et ${b}.`,
    readingsOne: (a) =>
      `Une seule lecture a donné une note, sans connaître l’auteur de l’affirmation\u202F: ${a} sur 100.`,
    readingsNone: "Aucune des deux lectures n’a pu donner de note.",
    arbiterWhy: {
      scores: "Les deux notes s’écartaient de plus de 15 points.",
      evidence: "Les deux notes sont proches, mais les deux lectures ne jugeaient pas les preuves aussi solides.",
      missing: "L’autre lecture n’a pas donné de note.",
    },
    arbiter: (score) => `Une troisième lecture a repris le dossier et retenu ${score} sur 100.`,
    agreed: (score) => `Les deux lectures concordent. Résultat retenu\u202F: ${score} sur 100.`,
    openResult: "Les preuves disponibles ne suffisent pas pour répondre par oui ou par non.",
    evidenceStrength: (words) => `Force des preuves\u202F: ${words.toLowerCase()}.`,
    method: "La méthode en détail",
    valueTitle: "Pourquoi nous ne notons pas",
    valueBody:
      "Cette phrase dit ce qu’il faudrait faire. C’est un choix de valeur\u202F: il n’est ni vrai ni faux, et les preuves ne peuvent pas le trancher. Nous vérifions des faits. Nous ne notons pas les valeurs.",
    pendingTitle: "Vérification en cours",
    pendingBody:
      "Les deux lectures de cette affirmation ne sont pas terminées. La réponse paraîtra ici dès qu’elles le seront.",
    sources: "Sources",
    sourcesNone: "Aucune source n’est encore liée à cette affirmation.",
    stance: {
      supporting: "Va dans son sens",
      contradicting: "La contredit",
      contextual: "Contexte",
    },
    tier: {
      1: "Synthèse de référence",
      2: "Étude relue par des pairs ou organisme public",
      3: "Document de travail",
      4: "Think tank ou avis d’experts",
    },
    doi: "DOI",
    archive: "Copie archivée",
    localCopy: "Copie conservée par nos soins",
    publishedOn: (date) => `publié le ${date}`,
    quoteLabel: "Citation exacte",
    excerptLabel: "Notre résumé",
    disclosure: "Orientation de la source",
    titleMasked: "Titre masqué\u202F: il nomme une personnalité ou un parti.",
    quotesMasked: "Les extraits sont masqués à l’aveugle.",
    passageMasked: "Ce passage nomme une personnalité. Il est masqué à l’aveugle.",
    original: "L’original",
    originalLink: (outlet) => `Lire la source\u202F: ${outlet}`,
    originalMasked: "À l’aveugle, la source, la vidéo et l’historique sont masqués.",
    unmask: "Afficher les noms",
    video: "L’extrait vidéo",
    videoNote: "La vidéo se charge seulement si vous le demandez. YouTube (Google) reçoit alors votre adresse IP.",
    videoLoad: "Charger la vidéo",
    videoOpen: "Ouvrir sur YouTube",
    videoAt: (time) => `à ${time}`,
    revisions: "Mises à jour",
    revisionScore: (from, to) => `de ${from} à ${to} sur 100`,
    around: "Sur le même sujet",
    previous: "Plus récente",
    next: "Plus ancienne",
    candidatePage: (name) => `Toutes les affirmations de ${name}`,
    subjectPage: (subject) => `Toutes les vérifications\u202F: ${subject}`,
    briefPage: (title) => `Le dossier de fond\u202F: ${title}`,
    allChecks: "Toutes les vérifications",
    colon: "\u202F: ",
  },
  en: {
    back: "All fact checks",
    synthesis: "What the evidence shows",
    steelman: "The best case for it",
    counter: "The case against it",
    schools: "Schools of thought",
    assumptions: "Starting assumption",
    estimate: "What it estimates",
    schoolSources: "Sources\u00A0",
    readings: "How we decided",
    readingsTwo: (a, b) =>
      `Two independent readings scored the statement without knowing who made it, from 0 (contradicted) to 100 (confirmed): ${a} and ${b}.`,
    readingsOne: (a) =>
      `Only one reading gave a score, without knowing who made the statement: ${a} out of 100.`,
    readingsNone: "Neither reading could give a score.",
    arbiterWhy: {
      scores: "The two scores were more than 15 points apart.",
      evidence: "The two scores are close, but the two readings did not judge the evidence equally strong.",
      missing: "The other reading gave no score.",
    },
    arbiter: (score) => `A third reading went through the file again and set ${score} out of 100.`,
    agreed: (score) => `The two readings agree. Result: ${score} out of 100.`,
    openResult: "The evidence available is not enough to answer yes or no.",
    evidenceStrength: (words) => `Strength of the evidence: ${words.toLowerCase()}.`,
    method: "The method in detail",
    valueTitle: "Why we do not grade it",
    valueBody:
      "This sentence says what should be done. It is a value choice: it is neither true nor false, and evidence cannot settle it. We check facts. We do not grade values.",
    pendingTitle: "Check in progress",
    pendingBody:
      "The two readings of this statement are not complete. The answer will show here when they are.",
    sources: "Sources",
    sourcesNone: "No source is linked to this statement yet.",
    stance: {
      supporting: "Supports it",
      contradicting: "Contradicts it",
      contextual: "Context",
    },
    tier: {
      1: "Reference synthesis",
      2: "Peer-reviewed study or public body",
      3: "Working paper",
      4: "Think tank or expert view",
    },
    doi: "DOI",
    archive: "Archived copy",
    localCopy: "Copy kept by us",
    publishedOn: (date) => `published ${date}`,
    quoteLabel: "Exact quote",
    excerptLabel: "Our summary",
    disclosure: "Leaning of the source",
    titleMasked: "Title hidden: it names a public figure or a party.",
    quotesMasked: "Extracts are hidden in blind mode.",
    passageMasked: "This passage names a public figure. It is hidden in blind mode.",
    original: "The original",
    originalLink: (outlet) => `Read the source: ${outlet}`,
    originalMasked: "In blind mode, the source, the video and the history are hidden.",
    unmask: "Show the names",
    video: "The video",
    videoNote: "The video loads only when you ask. YouTube (Google) then receives your IP address.",
    videoLoad: "Load the video",
    videoOpen: "Open on YouTube",
    videoAt: (time) => `at ${time}`,
    revisions: "Updates",
    revisionScore: (from, to) => `from ${from} to ${to} out of 100`,
    around: "On the same subject",
    previous: "Newer",
    next: "Older",
    candidatePage: (name) => `All statements by ${name}`,
    subjectPage: (subject) => `All fact checks: ${subject}`,
    briefPage: (title) => `Background file: ${title}`,
    allChecks: "All fact checks",
    colon: ": ",
  },
};

/** "12,5" in French, "12.5" in English. Whole numbers stay whole. */
export function scoreText(value: number, locale: AppLocale): string {
  const text = Number.isInteger(value) ? String(value) : value.toFixed(1);
  return locale === "fr" ? text.replace(".", ",") : text;
}

/** Month names for the headings of the list. A fixed table, so no date runs in the browser. */
export const MONTHS: Record<AppLocale, readonly string[]> = {
  fr: [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
  ],
  en: [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ],
};

/** Two scores more than this far apart ask for a third reading (config.py of the pipeline). */
export const FAR_APART = 15;

export type ArbiterReason = "scores" | "evidence" | "missing";

/** Why a third reading decided: far scores, another view of the evidence, or one score only. */
export function arbiterReason(readings: readonly number[]): ArbiterReason {
  const [low, high] = readings;
  if (low === undefined || high === undefined) return "missing";
  return Math.abs(high - low) > FAR_APART ? "scores" : "evidence";
}
