/**
 * SerpTect — Bilingual Internationalization Engine (EN LTR / FA RTL)
 * Default language in standalone SerpTect is English (en / LTR), configurable
 * via SERPTECT_DEFAULT_LANG env var, ?lang=en|fa query param, or topbar toggle.
 */

(function (global) {
  "use strict";

  const STORAGE_KEY = "serptect_lang";
  const SUPPORTED = ["en", "fa"];
  const DICTIONARIES = { en: {}, fa: {} };
  const LISTENERS = [];

  function normalizeLang(val) {
    if (!val) return null;
    const s = String(val).trim().toLowerCase();
    if (s === "fa" || s === "fa-ir" || s === "persian") return "fa";
    if (s === "en" || s === "en-us" || s === "en-gb" || s === "english") return "en";
    return null;
  }

  function getDefaultLang() {
    const attr = document.documentElement
      ? document.documentElement.getAttribute("data-default-lang")
      : null;
    return normalizeLang(attr) || "en";
  }

  function resolveInitialLang() {
    try {
      const params = new URLSearchParams(window.location.search || "");
      const queryLang = normalizeLang(params.get("lang"));
      if (queryLang) return queryLang;
    } catch (e) {}

    try {
      const saved = normalizeLang(localStorage.getItem(STORAGE_KEY));
      if (saved) return saved;
    } catch (e) {}

    return getDefaultLang();
  }

  let currentLang = resolveInitialLang();

  function interpolate(str, params) {
    if (typeof str !== "string" || !params) return str;
    return str.replace(/\{([a-zA-Z0-9_]+)\}/g, function (match, key) {
      return Object.prototype.hasOwnProperty.call(params, key) && params[key] !== undefined && params[key] !== null
        ? String(params[key])
        : match;
    });
  }

  function getLang() {
    return currentLang;
  }

  function isRtl() {
    return currentLang === "fa";
  }

  function getDir() {
    return currentLang === "fa" ? "rtl" : "ltr";
  }

  function getLocale() {
    return currentLang === "fa" ? "fa-IR" : "en-US";
  }

  function registerDictionary(lang, entries) {
    const norm = normalizeLang(lang);
    if (!norm || !entries || typeof entries !== "object") return;
    Object.assign(DICTIONARIES[norm], entries);
  }

  function registerDictionaries(bundle) {
    if (!bundle || typeof bundle !== "object") return;
    if (bundle.en) registerDictionary("en", bundle.en);
    if (bundle.fa) registerDictionary("fa", bundle.fa);
  }

  function t(key, params) {
    if (!key) return "";
    const dict = DICTIONARIES[currentLang] || {};
    let val = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : undefined;
    if (val === undefined && Object.prototype.hasOwnProperty.call(DICTIONARIES.en, key)) {
      val = DICTIONARIES.en[key];
    }
    if (val === undefined) return key;
    return interpolate(val, params);
  }

  function tx(enText, faText, params) {
    const chosen = currentLang === "fa" ? (faText !== undefined ? faText : enText) : enText;
    return interpolate(chosen, params);
  }

  function formatNumber(num, options) {
    if (num === null || num === undefined || num === "" || Number.isNaN(Number(num))) {
      return "—";
    }
    try {
      return Number(num).toLocaleString(getLocale(), options);
    } catch (e) {
      return String(num);
    }
  }

  function formatDecimal(num, maxDecimals) {
    if (num === null || num === undefined || num === "" || Number.isNaN(Number(num))) {
      return "—";
    }
    const maxF = typeof maxDecimals === "number" ? maxDecimals : 2;
    try {
      return Number(num).toLocaleString(getLocale(), {
        minimumFractionDigits: 0,
        maximumFractionDigits: maxF,
      });
    } catch (e) {
      return Number(num).toFixed(maxF);
    }
  }

  function formatDate(isoStr) {
    if (!isoStr) return "—";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr);
      return d.toLocaleDateString(getLocale());
    } catch (e) {
      return String(isoStr);
    }
  }

  function formatDateTime(isoStr) {
    if (!isoStr) return "—";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return String(isoStr);
      return (
        d.toLocaleDateString(getLocale()) +
        " " +
        d.toLocaleTimeString(getLocale(), { hour: "2-digit", minute: "2-digit" })
      );
    } catch (e) {
      return String(isoStr);
    }
  }

  function syncHtmlAttributes() {
    const html = document.documentElement;
    if (!html) return;
    html.setAttribute("lang", currentLang);
    html.setAttribute("dir", getDir());
    html.setAttribute("data-lang", currentLang);
  }

  function syncSwitcherUI() {
    const buttons = document.querySelectorAll("#langSwitcher .lang-opt");
    buttons.forEach(function (btn) {
      const btnLang = btn.getAttribute("data-lang");
      const active = btnLang === currentLang;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    // Update sidebar toggle tooltip according to current collapsed state & language
    const container = document.querySelector(".app-container") || document.body;
    const collapsed = !!(container && container.classList.contains("sidebar-collapsed"));
    const toggleTitle = collapsed
      ? tx("Expand sidebar (Ctrl+B)", "باز کردن منو (Ctrl+B)")
      : tx("Collapse sidebar (Ctrl+B)", "جمع کردن منو (Ctrl+B)");
    ["sidebarToggleBtn", "headerSidebarToggleBtn"].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.title = toggleTitle;
    });
  }

  function applyDomTranslations(root) {
    const scope = root || document;
    syncHtmlAttributes();

    const docTitle = DICTIONARIES[currentLang] && DICTIONARIES[currentLang]["meta.title"];
    if (docTitle && scope === document) {
      document.title = docTitle;
    }

    scope.querySelectorAll("[data-i18n]").forEach(function (el) {
      const key = el.getAttribute("data-i18n");
      if (!key) return;
      const val = t(key);
      if (val !== key || Object.prototype.hasOwnProperty.call(DICTIONARIES[currentLang], key)) {
        el.textContent = val;
      }
    });

    scope.querySelectorAll("[data-i18n-html]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-html");
      if (!key) return;
      const val = t(key);
      if (val !== key || Object.prototype.hasOwnProperty.call(DICTIONARIES[currentLang], key)) {
        el.innerHTML = val;
      }
    });

    scope.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-placeholder");
      if (!key) return;
      const val = t(key);
      if (val !== key || Object.prototype.hasOwnProperty.call(DICTIONARIES[currentLang], key)) {
        el.setAttribute("placeholder", val);
      }
    });

    scope.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-title");
      if (!key) return;
      const val = t(key);
      if (val !== key || Object.prototype.hasOwnProperty.call(DICTIONARIES[currentLang], key)) {
        el.setAttribute("title", val);
      }
    });

    scope.querySelectorAll("[data-i18n-aria-label]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-aria-label");
      if (!key) return;
      const val = t(key);
      if (val !== key || Object.prototype.hasOwnProperty.call(DICTIONARIES[currentLang], key)) {
        el.setAttribute("aria-label", val);
      }
    });

    syncSwitcherUI();
  }

  function onLangChange(callback) {
    if (typeof callback === "function") {
      LISTENERS.push(callback);
    }
  }

  function setLang(lang, options) {
    const norm = normalizeLang(lang);
    if (!norm || SUPPORTED.indexOf(norm) === -1) return currentLang;

    const opts = Object.assign({ persist: true, notify: true, force: false }, options || {});
    const changed = norm !== currentLang;
    currentLang = norm;

    if (opts.persist) {
      try {
        localStorage.setItem(STORAGE_KEY, currentLang);
      } catch (e) {}
    }

    applyDomTranslations(document);

    if (opts.notify && (changed || opts.force)) {
      LISTENERS.forEach(function (fn) {
        try {
          fn(currentLang);
        } catch (err) {
          console.error("[SerpTectI18n] listener error:", err);
        }
      });
      try {
        window.dispatchEvent(
          new CustomEvent("serptect:langchange", {
            detail: { lang: currentLang, dir: getDir(), locale: getLocale() },
          })
        );
      } catch (e) {}
    }
    return currentLang;
  }

  function toggleLang() {
    return setLang(currentLang === "fa" ? "en" : "fa");
  }

  // Apply html[lang] and html[dir] immediately on script evaluation
  syncHtmlAttributes();

  const api = {
    STORAGE_KEY,
    SUPPORTED,
    getLang,
    getDefaultLang,
    isRtl,
    getDir,
    getLocale,
    registerDictionary,
    registerDictionaries,
    t,
    tx,
    formatNumber,
    formatDecimal,
    formatDate,
    formatDateTime,
    applyDomTranslations,
    syncSwitcherUI,
    onLangChange,
    setLang,
    toggleLang,
    _dictionaries: DICTIONARIES,
  };

  global.SerpTectI18n = api;
  global.t = t;
  global.tx = tx;
  global.setLanguage = function (lang) {
    return setLang(lang, { persist: true, notify: true });
  };
  global.toggleLanguage = toggleLang;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      applyDomTranslations(document);
    });
  } else {
    applyDomTranslations(document);
  }
})(window);
