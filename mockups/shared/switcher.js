/* ==========================================================================
 * France 2027 — Bas les masques (french-elections)
 * Phase-0 Unified Top Mockup Switcher & Cross-Page FR/EN Language Sync
 * Attaches globally to window.FE_SWITCHER (works over http:// and file://)
 * ========================================================================== */
(function (global, doc) {
  "use strict";

  var SWITCHER_HEIGHT = "42px";
  var STORAGE_KEY = "fe_lang";
  var currentLang = "fr";
  var mounted = false;
  var syncingFromEvent = false;

  var ITEMS = [
    { id: "index", href: "./index.html", labelFr: "Galerie", labelEn: "Gallery", isHome: true },
    { id: "01", href: "./01-scientific-editorial.html", short: "01", labelFr: "Éditorial", labelEn: "Editorial" },
    { id: "02", href: "./02-modern-datalab.html", short: "02", labelFr: "Data-Lab", labelEn: "Data-Lab" },
    { id: "03", href: "./03-swiss-monograph.html", short: "03", labelFr: "Monographe", labelEn: "Monograph" },
    { id: "04", href: "./04-wildly-creative.html", short: "04", labelFr: "Créatif", labelEn: "Creative" },
    { id: "05", href: "./05-modern-informative.html", short: "05", labelFr: "Informatif", labelEn: "Informative" }
  ];

  // Immediately expose CSS custom property to prevent layout shift
  if (doc && doc.documentElement) {
    doc.documentElement.style.setProperty("--fe-switcher-height", SWITCHER_HEIGHT);
  }

  function detectInitialLang() {
    try {
      var params = new URLSearchParams(global.location ? global.location.search : "");
      var q = params.get("lang");
      if (q === "fr" || q === "en") return q;
    } catch (_) {}
    try {
      var s = global.sessionStorage && global.sessionStorage.getItem(STORAGE_KEY);
      if (s === "fr" || s === "en") return s;
    } catch (_) {}
    return "fr";
  }

  function persistLang(lang) {
    try {
      if (global.sessionStorage) {
        global.sessionStorage.setItem(STORAGE_KEY, lang);
      }
    } catch (_) {}
    try {
      if (global.history && global.history.replaceState && global.location) {
        var url = new URL(global.location.href);
        url.searchParams.set("lang", lang);
        global.history.replaceState(null, "", url.toString());
      }
    } catch (_) {}
  }

  function detectActiveId() {
    if (doc.body && doc.body.getAttribute("data-mockup-id")) {
      return doc.body.getAttribute("data-mockup-id");
    }
    var path = (global.location && global.location.pathname) || "";
    for (var i = 0; i < ITEMS.length; i++) {
      var file = ITEMS[i].href.replace("./", "");
      if (path.indexOf(file) !== -1) return ITEMS[i].id;
    }
    return "index";
  }

  function detectTheme() {
    var attr = doc.body && doc.body.getAttribute("data-switcher-theme");
    return attr === "dark" ? "dark" : "light";
  }

  function injectStyles() {
    if (doc.getElementById("fe-switcher-styles")) return;
    var style = doc.createElement("style");
    style.id = "fe-switcher-styles";
    style.textContent = [
      ":root { --fe-switcher-height: 42px; }",
      "#fe-mockup-switcher {",
      "  position: fixed; top: 0; left: 0; right: 0; z-index: 9999;",
      "  height: 42px; width: 100%; box-sizing: border-box;",
      "  display: flex; align-items: center; justify-content: space-between; gap: 8px;",
      "  padding: 0 12px;",
      "  font-family: Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;",
      "  font-size: 12px; line-height: 1; -webkit-font-smoothing: antialiased;",
      "  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);",
      "  border-bottom: 1px solid var(--fe-sw-border);",
      "  background: var(--fe-sw-bg); color: var(--fe-sw-fg);",
      "}",
      "#fe-mockup-switcher[data-theme='light'] {",
      "  --fe-sw-bg: rgba(250, 249, 246, 0.92);",
      "  --fe-sw-fg: #1E2430;",
      "  --fe-sw-muted: #5A6270;",
      "  --fe-sw-border: rgba(15, 23, 42, 0.11);",
      "  --fe-sw-pill-hover: rgba(15, 23, 42, 0.06);",
      "  --fe-sw-active-bg: #182233;",
      "  --fe-sw-active-fg: #FFFFFF;",
      "  --fe-sw-toggle-bg: rgba(15, 23, 42, 0.06);",
      "}",
      "#fe-mockup-switcher[data-theme='dark'] {",
      "  --fe-sw-bg: rgba(9, 13, 22, 0.9);",
      "  --fe-sw-fg: #E2E8F0;",
      "  --fe-sw-muted: #94A3B8;",
      "  --fe-sw-border: rgba(148, 163, 184, 0.18);",
      "  --fe-sw-pill-hover: rgba(148, 163, 184, 0.14);",
      "  --fe-sw-active-bg: #38BDF8;",
      "  --fe-sw-active-fg: #090D16;",
      "  --fe-sw-toggle-bg: rgba(148, 163, 184, 0.14);",
      "}",
      "#fe-mockup-switcher .fe-sw-left {",
      "  display: flex; align-items: center; gap: 8px; flex-shrink: 0;",
      "}",
      "#fe-mockup-switcher .fe-sw-tag {",
      "  font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase;",
      "  font-size: 10px; color: var(--fe-sw-muted); white-space: nowrap;",
      "}",
      "#fe-mockup-switcher .fe-sw-nav {",
      "  display: flex; align-items: center; gap: 3px;",
      "  overflow-x: auto; scrollbar-width: none; -ms-overflow-style: none;",
      "  max-width: 100%; padding: 2px 0;",
      "}",
      "#fe-mockup-switcher .fe-sw-nav::-webkit-scrollbar { display: none; }",
      "#fe-mockup-switcher a.fe-sw-link {",
      "  display: inline-flex; align-items: center; gap: 4px;",
      "  padding: 5px 9px; border-radius: 999px; text-decoration: none;",
      "  color: var(--fe-sw-muted); font-weight: 500; white-space: nowrap;",
      "  transition: background-color 140ms ease, color 140ms ease;",
      "}",
      "#fe-mockup-switcher a.fe-sw-link:hover {",
      "  background: var(--fe-sw-pill-hover); color: var(--fe-sw-fg);",
      "}",
      "#fe-mockup-switcher a.fe-sw-link.is-active {",
      "  background: var(--fe-sw-active-bg); color: var(--fe-sw-active-fg); font-weight: 600;",
      "}",
      "#fe-mockup-switcher .fe-sw-num {",
      "  font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;",
      "  font-size: 10.5px; opacity: 0.85;",
      "}",
      "#fe-mockup-switcher .fe-sw-lang {",
      "  display: inline-flex; align-items: center; padding: 2px; border-radius: 999px;",
      "  background: var(--fe-sw-toggle-bg); flex-shrink: 0; gap: 2px;",
      "}",
      "#fe-mockup-switcher .fe-sw-lang button {",
      "  appearance: none; border: 0; background: transparent; cursor: pointer;",
      "  padding: 4px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;",
      "  font-family: inherit; color: var(--fe-sw-muted); line-height: 1;",
      "  transition: background-color 140ms ease, color 140ms ease;",
      "}",
      "#fe-mockup-switcher .fe-sw-lang button.is-active {",
      "  background: var(--fe-sw-active-bg); color: var(--fe-sw-active-fg);",
      "}",
      "@media (max-width: 760px) {",
      "  #fe-mockup-switcher { padding: 0 8px; gap: 6px; }",
      "  #fe-mockup-switcher .fe-sw-tag { display: none; }",
      "  #fe-mockup-switcher a.fe-sw-link { padding: 5px 7px; font-size: 11px; }",
      "  #fe-mockup-switcher .fe-sw-label-extra { display: none; }",
      "}"
    ].join("\n");
    (doc.head || doc.documentElement).appendChild(style);
  }

  function updateDomForLang(lang) {
    var bar = doc.getElementById("fe-mockup-switcher");
    if (!bar) return;

    var links = bar.querySelectorAll("a.fe-sw-link");
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      var id = a.getAttribute("data-item-id");
      var item = null;
      for (var j = 0; j < ITEMS.length; j++) {
        if (ITEMS[j].id === id) {
          item = ITEMS[j];
          break;
        }
      }
      if (!item) continue;
      a.setAttribute("href", item.href + "?lang=" + lang);
      var lbl = a.querySelector(".fe-sw-label");
      if (lbl) {
        lbl.textContent = lang === "en" ? item.labelEn : item.labelFr;
      }
    }

    var btns = bar.querySelectorAll(".fe-sw-lang button");
    for (var k = 0; k < btns.length; k++) {
      var b = btns[k];
      var isAct = b.getAttribute("data-lang") === lang;
      b.classList.toggle("is-active", isAct);
      b.setAttribute("aria-pressed", isAct ? "true" : "false");
    }

    var tag = bar.querySelector(".fe-sw-tag");
    if (tag) {
      tag.textContent = lang === "en" ? "Phase 0 · Mockups" : "Phase 0 · Maquettes";
    }
  }

  function setLang(lang, silent) {
    var next = lang === "en" ? "en" : "fr";
    currentLang = next;
    persistLang(next);
    updateDomForLang(next);

    if (!silent && !syncingFromEvent) {
      global.dispatchEvent(new CustomEvent("fe:langchange", { detail: { lang: next } }));
    }
  }

  function mount() {
    if (mounted || !doc.body) return;
    mounted = true;
    injectStyles();

    currentLang = detectInitialLang();
    persistLang(currentLang);

    var activeId = detectActiveId();
    var theme = detectTheme();

    var bar = doc.createElement("nav");
    bar.id = "fe-mockup-switcher";
    bar.setAttribute("data-theme", theme);
    bar.setAttribute("aria-label", "Phase-0 Mockup Switcher");

    var left = doc.createElement("div");
    left.className = "fe-sw-left";
    var tag = doc.createElement("span");
    tag.className = "fe-sw-tag";
    tag.textContent = currentLang === "en" ? "Phase 0 · Mockups" : "Phase 0 · Maquettes";
    left.appendChild(tag);

    var nav = doc.createElement("div");
    nav.className = "fe-sw-nav";

    for (var i = 0; i < ITEMS.length; i++) {
      var item = ITEMS[i];
      var a = doc.createElement("a");
      a.className = "fe-sw-link" + (item.id === activeId ? " is-active" : "");
      a.setAttribute("data-item-id", item.id);
      a.setAttribute("href", item.href + "?lang=" + currentLang);
      if (item.id === activeId) {
        a.setAttribute("aria-current", "page");
      }

      if (item.isHome) {
        a.innerHTML =
          '<span aria-hidden="true">◈</span><span class="fe-sw-label">' +
          (currentLang === "en" ? item.labelEn : item.labelFr) +
          "</span>";
      } else {
        a.innerHTML =
          '<span class="fe-sw-num">' +
          item.short +
          '</span><span class="fe-sw-label fe-sw-label-extra">' +
          (currentLang === "en" ? item.labelEn : item.labelFr) +
          "</span>";
      }
      nav.appendChild(a);
    }

    var langBox = doc.createElement("div");
    langBox.className = "fe-sw-lang";
    langBox.setAttribute("role", "group");
    langBox.setAttribute("aria-label", "Language");

    ["fr", "en"].forEach(function (code) {
      var btn = doc.createElement("button");
      btn.type = "button";
      btn.setAttribute("data-lang", code);
      btn.textContent = code.toUpperCase();
      btn.className = code === currentLang ? "is-active" : "";
      btn.setAttribute("aria-pressed", code === currentLang ? "true" : "false");
      btn.addEventListener("click", function () {
        if (currentLang !== code) {
          setLang(code, false);
        }
      });
      langBox.appendChild(btn);
    });

    bar.appendChild(left);
    bar.appendChild(nav);
    bar.appendChild(langBox);

    doc.body.insertBefore(bar, doc.body.firstChild);

    // Notify listeners if initial persisted/URL language is EN so mockups stay synced
    if (currentLang !== "fr") {
      global.setTimeout(function () {
        global.dispatchEvent(new CustomEvent("fe:langchange", { detail: { lang: currentLang } }));
      }, 0);
    }
  }

  global.addEventListener("fe:langchange", function (e) {
    var next = e && e.detail && e.detail.lang;
    if (next !== "fr" && next !== "en") return;
    if (next === currentLang) return;
    syncingFromEvent = true;
    currentLang = next;
    persistLang(next);
    updateDomForLang(next);
    syncingFromEvent = false;
  });

  if (doc.readyState === "loading") {
    doc.addEventListener("DOMContentLoaded", mount);
  } else {
    mount();
  }

  global.FE_SWITCHER = {
    mount: mount,
    getLang: function () {
      return currentLang;
    },
    setLang: function (lang) {
      setLang(lang, false);
    },
    items: ITEMS
  };
})(window, document);
