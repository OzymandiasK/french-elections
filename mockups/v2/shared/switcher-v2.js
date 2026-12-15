/* ==========================================================================
 * France 2027 — Bas les masques (french-elections) · v2 Whisper-Quiet Folio Bar
 * 34px hairline editorial navigation & synchronized FR / EN switch.
 * Zero pill badges, zero heavy chrome; melts smoothly into each edition's paper.
 * Attaches globally to window.FE_V2_SWITCHER (works over http:// and file://)
 * ========================================================================== */
(function (global, doc) {
  "use strict";

  var SWITCHER_HEIGHT = "34px";
  var STORAGE_KEY = "fe_lang";
  var currentLang = "fr";
  var mounted = false;
  var syncingFromEvent = false;

  var ITEMS = [
    { id: "index", href: "./index.html", labelFr: "Index", labelEn: "Index", shortLabel: "Index" },
    { id: "01", href: "./01-le-monde-enquete.html", labelFr: "I. L’Enquête", labelEn: "I. L’Enquête", shortLabel: "I. Enquête" },
    { id: "02", href: "./02-la-revue-monographe.html", labelFr: "II. La Revue", labelEn: "II. La Revue", shortLabel: "II. Revue" },
    { id: "03", href: "./03-l-instrument-clarte.html", labelFr: "III. L’Instrument", labelEn: "III. L’Instrument", shortLabel: "III. Instrument" }
  ];

  // Immediately expose CSS custom property before first paint to prevent layout shift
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
    if (doc.body && doc.body.getAttribute("data-v2-id")) {
      return doc.body.getAttribute("data-v2-id");
    }
    var path = (global.location && global.location.pathname) || "";
    for (var i = 0; i < ITEMS.length; i++) {
      var file = ITEMS[i].href.replace("./", "");
      if (path.indexOf(file) !== -1) return ITEMS[i].id;
    }
    return "index";
  }

  function hexToRgba(hex, alpha) {
    var clean = String(hex || "").trim().replace(/^#/, "");
    if (clean.length === 3) {
      clean = clean[0] + clean[0] + clean[1] + clean[1] + clean[2] + clean[2];
    }
    if (!/^[0-9a-fA-F]{6}$/.test(clean)) {
      return "rgba(250, 248, 244, " + alpha + ")";
    }
    var r = parseInt(clean.slice(0, 2), 16);
    var g = parseInt(clean.slice(2, 4), 16);
    var b = parseInt(clean.slice(4, 6), 16);
    return "rgba(" + r + ", " + g + ", " + b + ", " + alpha + ")";
  }

  function detectPaperBg() {
    var attr = doc.body && doc.body.getAttribute("data-v2-paper");
    if (!attr) return "rgba(250, 248, 244, 0.92)";
    if (attr.charAt(0) === "#") return hexToRgba(attr, 0.92);
    return attr;
  }

  function injectStyles(paperRgba) {
    if (doc.getElementById("fe-v2-switcher-styles")) return;
    var style = doc.createElement("style");
    style.id = "fe-v2-switcher-styles";
    style.textContent = [
      ":root { --fe-switcher-height: 34px; }",
      "#fe-v2-switcher {",
      "  position: fixed; top: 0; left: 0; right: 0; z-index: 9999;",
      "  height: 34px; width: 100%; box-sizing: border-box;",
      "  display: flex; align-items: center; justify-content: space-between; gap: 12px;",
      "  padding: 0 clamp(14px, 3vw, 36px);",
      "  background: " + paperRgba + ";",
      "  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);",
      "  border-bottom: 1px solid rgba(22, 24, 28, 0.09);",
      "  color: #191E24;",
      "  font-family: 'Source Sans 3', 'Libre Franklin', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif;",
      "  font-size: 11.5px; line-height: 1; letter-spacing: 0.015em;",
      "  -webkit-font-smoothing: antialiased;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-nav {",
      "  display: flex; align-items: center; gap: 18px;",
      "  min-width: 0; overflow-x: auto; scrollbar-width: none; -ms-overflow-style: none;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-nav::-webkit-scrollbar { display: none; }",
      "#fe-v2-switcher a.fe-v2-sw-link {",
      "  position: relative; display: inline-flex; align-items: center; height: 34px;",
      "  text-decoration: none; color: rgba(25, 30, 36, 0.56); font-weight: 400;",
      "  white-space: nowrap; transition: color 140ms ease;",
      "}",
      "#fe-v2-switcher a.fe-v2-sw-link:hover { color: #191E24; }",
      "#fe-v2-switcher a.fe-v2-sw-link.is-active {",
      "  color: #191E24; font-weight: 600;",
      "}",
      "#fe-v2-switcher a.fe-v2-sw-link.is-active::after {",
      "  content: ''; position: absolute; left: 0; right: 0; bottom: 0;",
      "  height: 1.5px; background: #191E24;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-short { display: none; }",
      "#fe-v2-switcher .fe-v2-sw-right {",
      "  display: flex; align-items: center; gap: 12px; flex-shrink: 0;",
      "}",
      "#fe-v2-switcher a.fe-v2-sw-archive {",
      "  text-decoration: none; color: rgba(25, 30, 36, 0.44); font-size: 11px;",
      "  letter-spacing: 0.02em; white-space: nowrap; transition: color 140ms ease;",
      "}",
      "#fe-v2-switcher a.fe-v2-sw-archive:hover { color: rgba(25, 30, 36, 0.85); }",
      "#fe-v2-switcher .fe-v2-sw-sep {",
      "  width: 1px; height: 11px; background: rgba(25, 30, 36, 0.16); flex-shrink: 0;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-lang {",
      "  display: inline-flex; align-items: center; gap: 4px; flex-shrink: 0;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-slash {",
      "  color: rgba(25, 30, 36, 0.28); font-size: 10.5px; user-select: none;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-lang button {",
      "  appearance: none; border: 0; background: transparent; cursor: pointer;",
      "  padding: 4px 2px; font-family: inherit; font-size: 11px; line-height: 1;",
      "  letter-spacing: 0.06em; color: rgba(25, 30, 36, 0.45); font-weight: 500;",
      "  transition: color 140ms ease;",
      "}",
      "#fe-v2-switcher .fe-v2-sw-lang button:hover { color: #191E24; }",
      "#fe-v2-switcher .fe-v2-sw-lang button.is-active {",
      "  color: #191E24; font-weight: 700; text-decoration: underline;",
      "  text-underline-offset: 3px; text-decoration-thickness: 1px;",
      "}",
      "#fe-v2-switcher a:focus-visible, #fe-v2-switcher button:focus-visible {",
      "  outline: 1.5px solid #191E24; outline-offset: 2px; border-radius: 1px;",
      "}",
      "@media (max-width: 640px) {",
      "  #fe-v2-switcher { padding: 0 10px; gap: 8px; font-size: 11px; }",
      "  #fe-v2-switcher .fe-v2-sw-nav { gap: 11px; }",
      "  #fe-v2-switcher .fe-v2-sw-full { display: none; }",
      "  #fe-v2-switcher .fe-v2-sw-short { display: inline; }",
      "  #fe-v2-switcher .fe-v2-sw-right { gap: 8px; }",
      "  #fe-v2-switcher .fe-v2-sw-archive-full { display: none; }",
      "  #fe-v2-switcher .fe-v2-sw-archive-short { display: inline; }",
      "}",
      "@media (min-width: 641px) {",
      "  #fe-v2-switcher .fe-v2-sw-archive-short { display: none; }",
      "}"
    ].join("\n");
    (doc.head || doc.documentElement).appendChild(style);
  }

  function updateDomForLang(lang) {
    var bar = doc.getElementById("fe-v2-switcher");
    if (!bar) return;

    bar.setAttribute(
      "aria-label",
      lang === "en" ? "Edition folio navigation" : "Navigation des maquettes éditoriales"
    );

    var links = bar.querySelectorAll("a.fe-v2-sw-link");
    for (var i = 0; i < links.length; i++) {
      var a = links[i];
      var id = a.getAttribute("data-item-id");
      for (var j = 0; j < ITEMS.length; j++) {
        if (ITEMS[j].id === id) {
          a.setAttribute("href", ITEMS[j].href + "?lang=" + lang);
          var fullSpan = a.querySelector(".fe-v2-sw-full");
          if (fullSpan) {
            fullSpan.textContent = lang === "en" ? ITEMS[j].labelEn : ITEMS[j].labelFr;
          }
          break;
        }
      }
    }

    var arch = bar.querySelector("a.fe-v2-sw-archive");
    if (arch) {
      arch.setAttribute("href", "../index.html?lang=" + lang);
      var archFull = arch.querySelector(".fe-v2-sw-archive-full");
      if (archFull) {
        archFull.textContent = lang === "en" ? "v1 Archive" : "Archive v1";
      }
    }

    var btns = bar.querySelectorAll(".fe-v2-sw-lang button");
    for (var k = 0; k < btns.length; k++) {
      var b = btns[k];
      var isAct = b.getAttribute("data-lang") === lang;
      b.classList.toggle("is-active", isAct);
      b.setAttribute("aria-pressed", isAct ? "true" : "false");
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

    injectStyles(detectPaperBg());

    currentLang = detectInitialLang();
    persistLang(currentLang);

    var activeId = detectActiveId();

    var bar = doc.createElement("nav");
    bar.id = "fe-v2-switcher";
    bar.setAttribute(
      "aria-label",
      currentLang === "en" ? "Edition folio navigation" : "Navigation des maquettes éditoriales"
    );

    var nav = doc.createElement("div");
    nav.className = "fe-v2-sw-nav";

    for (var i = 0; i < ITEMS.length; i++) {
      var item = ITEMS[i];
      var a = doc.createElement("a");
      a.className = "fe-v2-sw-link" + (item.id === activeId ? " is-active" : "");
      a.setAttribute("data-item-id", item.id);
      a.setAttribute("href", item.href + "?lang=" + currentLang);
      if (item.id === activeId) {
        a.setAttribute("aria-current", "page");
      }
      var full = doc.createElement("span");
      full.className = "fe-v2-sw-full";
      full.textContent = currentLang === "en" ? item.labelEn : item.labelFr;

      var sh = doc.createElement("span");
      sh.className = "fe-v2-sw-short";
      sh.textContent = item.shortLabel;

      a.appendChild(full);
      a.appendChild(sh);
      nav.appendChild(a);
    }

    var right = doc.createElement("div");
    right.className = "fe-v2-sw-right";

    var arch = doc.createElement("a");
    arch.className = "fe-v2-sw-archive";
    arch.setAttribute("href", "../index.html?lang=" + currentLang);
    var archFull = doc.createElement("span");
    archFull.className = "fe-v2-sw-archive-full";
    archFull.textContent = currentLang === "en" ? "v1 Archive" : "Archive v1";
    var archShort = doc.createElement("span");
    archShort.className = "fe-v2-sw-archive-short";
    archShort.textContent = "v1";
    arch.appendChild(archFull);
    arch.appendChild(archShort);

    var sep = doc.createElement("span");
    sep.className = "fe-v2-sw-sep";
    sep.setAttribute("aria-hidden", "true");

    var langBox = doc.createElement("div");
    langBox.className = "fe-v2-sw-lang";
    langBox.setAttribute("role", "group");
    langBox.setAttribute("aria-label", "Language");

    ["fr", "en"].forEach(function (code, idx) {
      if (idx === 1) {
        var slash = doc.createElement("span");
        slash.className = "fe-v2-sw-slash";
        slash.setAttribute("aria-hidden", "true");
        slash.textContent = "/";
        langBox.appendChild(slash);
      }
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

    right.appendChild(arch);
    right.appendChild(sep);
    right.appendChild(langBox);

    bar.appendChild(nav);
    bar.appendChild(right);

    doc.body.insertBefore(bar, doc.body.firstChild);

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

  global.FE_V2_SWITCHER = {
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
