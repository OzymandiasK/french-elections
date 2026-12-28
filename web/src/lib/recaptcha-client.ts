import { DEFAULT_RECAPTCHA_EXPECTED_ACTION } from "@/lib/quiz-protection";

/**
 * Lazy Opt-In reCAPTCHA Enterprise Client Helper.
 *
 * ## Strict Zero-Tracker Invariants
 * - **Disabled by default:** Reads `process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY`.
 *   When unset or empty (the default deployment posture), `getRecaptchaEnterpriseToken`
 *   is a pure no-op returning `Promise.resolve(undefined)` immediately:
 *   - ZERO `<script>` tags injected into the DOM
 *   - ZERO network requests or DNS prefetches
 *   - ZERO third-party Google calls or third-party cookies
 * - **Strictly on-demand when opted in:** Even when `NEXT_PUBLIC_RECAPTCHA_SITE_KEY`
 *   is explicitly configured by operators alongside `RECAPTCHA_ENTERPRISE_ENABLED=true`,
 *   this module NEVER loads reCAPTCHA on initial page load or during the Core-15
 *   questionnaire. It lazily injects
 *   `https://www.google.com/recaptcha/enterprise.js?render=<encodedKey>` ONLY at
 *   submission time (`core_completion` or `deepen_delta`), waits for
 *   `grecaptcha.enterprise.ready(...)`, executes with the exact expected action
 *   (`DEFAULT_RECAPTCHA_EXPECTED_ACTION = "quiz_stats_submit"`), and gracefully
 *   resolves to `undefined` on any load error or timeout so quiz results are
 *   never disrupted.
 * - **Data to Google when opted in:** the browser loads a Google script, so Google receives
 *   the IP address and browser data of the reader. Correct `privacyThirdPartyBody` in
 *   `messages/fr.json` and `messages/en.json` before you configure the key.
 */

export const RECAPTCHA_ENTERPRISE_SCRIPT_ORIGIN =
  "https://www.google.com/recaptcha/enterprise.js";

export const DEFAULT_RECAPTCHA_CLIENT_TIMEOUT_MS = 5_000;

export interface GrecaptchaEnterpriseApi {
  ready(callback: () => void): void;
  execute(siteKey: string, options: { action: string }): Promise<string>;
}

export interface GrecaptchaGlobal {
  enterprise?: GrecaptchaEnterpriseApi;
}

export interface RecaptchaWindowLike {
  grecaptcha?: GrecaptchaGlobal;
}

export interface RecaptchaScriptElementLike {
  src: string;
  async: boolean;
  defer: boolean;
  setAttribute?: (name: string, value: string) => void;
  addEventListener: (
    type: "load" | "error",
    listener: () => void,
    options?: { once?: boolean },
  ) => void;
  removeEventListener?: (
    type: "load" | "error",
    listener: () => void,
  ) => void;
}

export interface RecaptchaDocumentLike {
  head: {
    appendChild(node: RecaptchaScriptElementLike): unknown;
  } | null;
  createElement(tagName: "script"): RecaptchaScriptElementLike;
  querySelector?: (selector: string) => unknown;
}

export interface RecaptchaClientOptions {
  /**
   * Optional site key override (intended for deterministic unit tests).
   * When omitted (`undefined`), falls back to
   * `process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY`.
   * Pass `""` or `null` to explicitly simulate disabled zero-tracker mode.
   */
  siteKey?: string | null;
  /**
   * Action name passed to `grecaptcha.enterprise.execute(...)`.
   * Must match `quiz-protection.ts` (`DEFAULT_RECAPTCHA_EXPECTED_ACTION`).
   */
  action?: string;
  /**
   * Maximum duration (ms) to wait for lazy script load + `ready()` + `execute()`.
   * Defaults to `5000`.
   */
  timeoutMs?: number;
  /**
   * Optional document injection hook for deterministic Node.js unit tests.
   */
  doc?: Document | RecaptchaDocumentLike | null;
  /**
   * Optional window injection hook for deterministic Node.js unit tests.
   */
  win?: RecaptchaWindowLike | null;
}

let scriptLoadCache = new WeakMap<object, Map<string, Promise<boolean>>>();

/**
 * Resolve the configured public reCAPTCHA Enterprise site key.
 *
 * Uses static `process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY` access so Next.js
 * inlines the public build-time variable into client bundles cleanly.
 */
export function resolveRecaptchaSiteKey(
  siteKeyOverride?: string | null,
): string | null {
  const raw =
    siteKeyOverride !== undefined
      ? siteKeyOverride
      : process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY;
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  return trimmed.length > 0 ? trimmed : null;
}

/**
 * Returns `true` ONLY when an opt-in public reCAPTCHA site key is configured.
 */
export function isRecaptchaClientEnabled(
  siteKeyOverride?: string | null,
): boolean {
  return resolveRecaptchaSiteKey(siteKeyOverride) !== null;
}

/**
 * Build the official reCAPTCHA Enterprise lazy script URL with URL-encoded site key.
 */
export function buildRecaptchaEnterpriseScriptUrl(siteKey: string): string {
  return `${RECAPTCHA_ENTERPRISE_SCRIPT_ORIGIN}?render=${encodeURIComponent(siteKey)}`;
}

/**
 * Reset in-memory lazy script load tracking (for isolated unit tests).
 */
export function resetRecaptchaClientForTests(): void {
  scriptLoadCache = new WeakMap<object, Map<string, Promise<boolean>>>();
}

function getDocLoadMap(doc: object): Map<string, Promise<boolean>> {
  let map = scriptLoadCache.get(doc);
  if (!map) {
    map = new Map<string, Promise<boolean>>();
    scriptLoadCache.set(doc, map);
  }
  return map;
}

function isNativeDomDocument(
  doc: Document | RecaptchaDocumentLike,
): doc is Document {
  return typeof Document !== "undefined" && doc instanceof Document;
}

function loadRecaptchaEnterpriseScript(
  siteKey: string,
  doc: Document | RecaptchaDocumentLike,
  timeoutMs: number,
): Promise<boolean> {
  const scriptUrl = buildRecaptchaEnterpriseScriptUrl(siteKey);
  const byUrl = getDocLoadMap(doc);
  const existing = byUrl.get(scriptUrl);
  if (existing) {
    return existing;
  }

  if (!doc.head) {
    return Promise.resolve(false);
  }

  let settledResult: boolean | null = null;

  const loadPromise = new Promise<boolean>((resolve) => {
    let timer: ReturnType<typeof setTimeout> | undefined;

    const evictIfCurrent = () => {
      if (byUrl.get(scriptUrl) === loadPromise) {
        byUrl.delete(scriptUrl);
      }
    };

    const attachAndAppend = (
      createAndAppend: (
        onLoad: () => void,
        onError: () => void,
      ) => () => void,
    ) => {
      let detach: (() => void) | null = null;

      const finish = (ok: boolean) => {
        if (settledResult !== null) return;
        settledResult = ok;
        if (timer !== undefined) {
          clearTimeout(timer);
          timer = undefined;
        }
        detach?.();
        if (!ok) {
          evictIfCurrent();
        }
        resolve(ok);
      };

      timer = setTimeout(() => finish(false), timeoutMs);

      try {
        detach = createAndAppend(
          () => finish(true),
          () => finish(false),
        );
      } catch {
        finish(false);
      }
    };

    if (isNativeDomDocument(doc)) {
      const head = doc.head;
      if (!head) {
        settledResult = false;
        resolve(false);
        return;
      }
      attachAndAppend((onLoad, onError) => {
        const script = doc.createElement("script");
        script.src = scriptUrl;
        script.async = true;
        script.defer = true;
        script.setAttribute("data-recaptcha-enterprise", "true");
        script.addEventListener("load", onLoad, { once: true });
        script.addEventListener("error", onError, { once: true });
        head.appendChild(script);
        return () => {
          script.removeEventListener("load", onLoad);
          script.removeEventListener("error", onError);
        };
      });
    } else {
      const head = doc.head;
      if (!head) {
        settledResult = false;
        resolve(false);
        return;
      }
      attachAndAppend((onLoad, onError) => {
        const script = doc.createElement("script");
        script.src = scriptUrl;
        script.async = true;
        script.defer = true;
        script.setAttribute?.("data-recaptcha-enterprise", "true");
        script.addEventListener("load", onLoad, { once: true });
        script.addEventListener("error", onError, { once: true });
        head.appendChild(script);
        return () => {
          script.removeEventListener?.("load", onLoad);
          script.removeEventListener?.("error", onError);
        };
      });
    }
  });

  if (settledResult !== false) {
    byUrl.set(scriptUrl, loadPromise);
  }

  return loadPromise;
}

function executeWithTimeout(
  enterprise: GrecaptchaEnterpriseApi,
  siteKey: string,
  action: string,
  timeoutMs: number,
): Promise<string | undefined> {
  return new Promise<string | undefined>((resolve) => {
    let settled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const finish = (token: string | undefined) => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) {
        clearTimeout(timer);
        timer = undefined;
      }
      resolve(token);
    };

    timer = setTimeout(() => finish(undefined), timeoutMs);

    try {
      enterprise.ready(() => {
        if (settled) return;
        try {
          Promise.resolve(enterprise.execute(siteKey, { action }))
            .then((rawToken) => {
              const trimmed =
                typeof rawToken === "string" ? rawToken.trim() : "";
              finish(trimmed.length > 0 ? trimmed : undefined);
            })
            .catch(() => finish(undefined));
        } catch {
          finish(undefined);
        }
      });
    } catch {
      finish(undefined);
    }
  });
}

/**
 * Lazily obtain an invisible reCAPTCHA Enterprise token for `/api/quiz/stats`.
 *
 * - Returns `undefined` immediately (pure no-op: zero DOM mutations, zero
 *   network requests) whenever `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is unset/empty.
 * - When configured, lazily injects `enterprise.js?render=<encodedKey>` on
 *   first demand, waits for `grecaptcha.enterprise.ready(...)`, executes with
 *   `DEFAULT_RECAPTCHA_EXPECTED_ACTION` (`"quiz_stats_submit"`), and returns
 *   the token — or `undefined` gracefully on any failure or timeout.
 */
export async function getRecaptchaEnterpriseToken(
  options: RecaptchaClientOptions = {},
): Promise<string | undefined> {
  const siteKey = resolveRecaptchaSiteKey(options.siteKey);
  if (!siteKey) {
    return undefined;
  }

  const win: RecaptchaWindowLike | null =
    options.win !== undefined
      ? options.win
      : typeof window !== "undefined"
        ? (window as Window & RecaptchaWindowLike)
        : null;

  if (!win) {
    return undefined;
  }

  const action = options.action?.trim() || DEFAULT_RECAPTCHA_EXPECTED_ACTION;
  const timeoutMs =
    typeof options.timeoutMs === "number" &&
    Number.isFinite(options.timeoutMs) &&
    options.timeoutMs > 0
      ? options.timeoutMs
      : DEFAULT_RECAPTCHA_CLIENT_TIMEOUT_MS;

  if (!win.grecaptcha?.enterprise) {
    const doc: Document | RecaptchaDocumentLike | null =
      options.doc !== undefined
        ? options.doc
        : typeof document !== "undefined"
          ? document
          : null;

    if (!doc) {
      return undefined;
    }

    const loaded = await loadRecaptchaEnterpriseScript(siteKey, doc, timeoutMs);
    if (!loaded) {
      return undefined;
    }
  }

  const enterprise = win.grecaptcha?.enterprise;
  if (
    !enterprise ||
    typeof enterprise.ready !== "function" ||
    typeof enterprise.execute !== "function"
  ) {
    return undefined;
  }

  return executeWithTimeout(enterprise, siteKey, action, timeoutMs);
}
