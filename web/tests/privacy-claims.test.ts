import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { getQuizCopy } from "@/components/quiz/copy";
import en from "../messages/en.json";
import fr from "../messages/fr.json";

/**
 * Privacy text guard (correction of 2026-12-27).
 *
 * The browser sends the quiz answers when the results open. The Cloud Run request log keeps
 * the IP address and time of each request for 30 days. The site must not say the opposite.
 * If you change what the app sends or what the log keeps, change the text and this test.
 */

const WEB_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const REPO_ROOT = resolve(WEB_ROOT, "..");

const FORBIDDEN: ReadonlyArray<readonly [string, RegExp]> = [
  // Answers stay on the device
  ["FR answers never leave", /ne quitte(?:nt)? (?:jamais|pas)/i],
  ["FR answers stay on device", /rest(?:e|ent) (?:strictement |uniquement )?(?:sur|dans) (?:le|votre) (?:navigateur|appareil)/i],
  ["FR 100% local", /100 ?% local/i],
  ["EN answers never leave", /(?:never|not) leaves? (?:your|the reader['’]s|the) (?:browser|device)/i],
  ["EN answers stay on device", /(?:stay|remain)s? (?:strictly |only )?(?:on|in) (?:your|the reader['’]s) (?:browser|device)/i],
  ["EN 100% local", /100% (?:locally|client-side)/i],
  // No IP address
  ["FR zero IP", /(?:zéro|aucune|ni) (?:stockage d['’])?adresses? IP (?:stockée|enregistrée|conservée)|zéro (?:stockage d['’])?adresse IP/i],
  ["FR keeps no IP", /ne (?:conserv|stock|enregistr)\w+ (?:aucune|ni|pas d['’]) ?adresse IP/i],
  ["EN zero IP", /zero[- ]IP|no IP (?:logging|storage|addresses,)/i],
  ["EN never stores IP", /(?:never|not) (?:store|log|keep|collect)s? (?:any )?IP/i],
  // No personal data, anonymity
  ["zero personal data", /zéro (?:donnée personnelle|PII)|zero[- ](?:PII|personal data)/i],
  ["strict anonymity", /strict(?:ly|ement) anonym/i],
  ["FR anonymous quiz data", /(?:questionnaire|protocole|lien|carte|agrégats?|compteurs?|participations?|densité|registres agrégés) (?:strictement )?anonymes?/i],
  ["EN anonymous quiz data", /anonymous (?:site-wide |blind questionnaire|respondent |aggregate |density |statistical |quiz |card|link|completions|protocol)/i],
  // Contribution is optional
  ["optional contribution", /(?:demeure|est) strictement facultative|is strictly optional/i],
  // Legal claims that nobody checked
  ["CNIL compliance", /conform\S* (?:à la |au )?(?:CNIL|RGPD)|(?:CNIL|GDPR)(?: Art\. 9)?[- ](?:compli\w+|pledge)|(?:engagement|seuil(?: de confidentialité| statistique)?) CNIL|CNIL (?:privacy |statistical )?(?:threshold|gate)/i],
];

function normalize(text: string): string {
  return text
    .replace(/\\u(?:202f|00a0)/gi, " ")
    .replace(/[\u202f\u00a0]/g, " ")
    .replace(/\$\{NNBSP\}/g, " ")
    .replace(/\s+/g, " ");
}

function findForbidden(text: string): string[] {
  const clean = normalize(text);
  return FORBIDDEN.flatMap(([name, re]) => {
    const match = re.exec(clean);
    return match ? [`${name}: "${match[0]}"`] : [];
  });
}

function listFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return listFiles(path);
    return /\.(?:ts|tsx|json)$/.test(name) ? [path] : [];
  });
}

describe("privacy text agrees with what the app and the log do", () => {
  it("finds each old false sentence (the guard itself works)", () => {
    const oldSentences = [
      "Protocole strictement anonyme\u202F: zéro compte, zéro cookie, zéro adresse IP stockée.",
      "Vos réponses individuelles ne quittent jamais votre navigateur.",
      "Zéro compte, zéro cookie, zéro traceur\u202f: vos réponses restent sur votre appareil.",
      "Les réponses politiques restent strictement dans le navigateur de l’utilisateur",
      "ce site ne conserve aucune adresse IP ni opinion politique individuelle.",
      "les serveurs ne conservent ni adresse IP, ni horodatage individuel",
      "Conformité CNIL et RGPD (art. 9)\u202F: zéro cookie",
      "Calcul 100\u202F% local sur votre appareil",
      "Strictly anonymous protocol: zero accounts, zero cookies, zero IP logging.",
      "Your individual answers never leave your browser.",
      "No account, no cookies, no trackers: your answers remain on your device.",
      "Political quiz responses stay strictly on the reader’s device",
      "requires no accounts, and never stores IP addresses or individual political opinions.",
      "Zero cookies, zero accounts, zero personal data",
      "CNIL & GDPR Art. 9 compliance: zero cookies",
      "Computed 100% locally on your device",
    ];
    for (const sentence of oldSentences) {
      assert.ok(findForbidden(sentence).length > 0, `Not found: ${sentence}`);
    }
  });

  it("has no old promise in the web source, the messages and the current documents", () => {
    const files = [
      ...listFiles(join(WEB_ROOT, "src")),
      ...listFiles(join(WEB_ROOT, "messages")),
      join(WEB_ROOT, "README.md"),
      join(REPO_ROOT, "README.md"),
      join(REPO_ROOT, "infra/README.md"),
      join(REPO_ROOT, "docs/architecture.md"),
      join(REPO_ROOT, "docs/methodology.md"),
    ];
    const problems = files.flatMap((path) =>
      findForbidden(readFileSync(path, "utf8")).map(
        (hit) => `${relative(REPO_ROOT, path)} → ${hit}`,
      ),
    );
    assert.deepEqual(problems, []);
  });

  it("tells the reader in the quiz, before the answers go out, what is sent and logged", () => {
    const frCopy = getQuizCopy("fr");
    const enCopy = getQuizCopy("en");
    for (const text of [frCopy.introBlindPledge, frCopy.checkpointAntiBiasNote]) {
      assert.match(text, /envo(?:ie|yés).*compteurs/);
      assert.match(text, /30 jours l’adresse IP/);
    }
    for (const text of [enCopy.introBlindPledge, enCopy.checkpointAntiBiasNote]) {
      assert.match(text, /sen(?:t|ds).*counters/);
      assert.match(text, /IP address.*30 days/);
    }
  });

  it("keeps the same facts on the legal page and in the footer", () => {
    assert.match(fr.legal.privacyPointIp, /30 jours l’adresse IP/);
    assert.match(en.legal.privacyPointIp, /30 days it keeps the IP address/);
    assert.match(fr.legal.privacyThresholdBody, /envoyés à notre serveur/);
    assert.match(en.legal.privacyThresholdBody, /sent to our server/);
    assert.ok(JSON.stringify(fr).includes("Les réponses au quiz sont envoyées à des compteurs"));
    assert.ok(JSON.stringify(en).includes("Quiz answers are sent to counters"));
  });
});
