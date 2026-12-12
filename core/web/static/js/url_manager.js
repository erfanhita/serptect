/**
 * SerpTect — URL Management & Site Migration Workspace Controller
 * Manages Redirect Map (301/410), New Pages (CREATE), Target Site Blueprint (New Sitemap),
 * Live Sitemap Audit & Server Rules, Inline Override Editing, and Multi-Format Exports.
 */

(function () {
  "use strict";

  const UMState = {
    loadedTenant: null,
    loadSeq: 0,
    activeSub: "redirects",
    overview: null,
    redirectGroup: "ALL",
    newPageSection: "ALL",
    blueprintOrigin: "ALL",
    lastRedirects: [],
    lastRedirectsTotal: 0,
    lastRedirectsLoaded: false,
    lastNewPages: [],
    lastNewPagesTotal: 0,
    lastNewPagesDedups: [],
    lastNewPagesLoaded: false,
    lastBlueprint: [],
    lastBlueprintTotal: 0,
    lastBlueprintLoaded: false,
    editingItem: null,
    searchTimer: null,
  };

  function _tenant() {
    return (window.State && window.State.activeTenant) || "";
  }

  function _sectionLabel(code, faFallback) {
    const c = String(code || "").toUpperCase();
    const map = {
      SERVICES: ["Services", "خدمات"],
      REPAIRS: ["Services & Core", "خدمات و پایه"],
      BRANDS: ["Brand Hubs", "هاب برندها"],
      BLOG: ["Blog & Articles", "وبلاگ و مقالات"],
      PARTS: ["Products / Parts", "محصولات / قطعات"],
      PRODUCTS: ["Products & Projects", "محصولات و پروژه‌ها"],
      PORTFOLIO: ["Portfolio / Case Studies", "نمونه‌کار و مطالعات موردی"],
      CORE: ["Core Pages", "صفحات پایه"],
      UTILITY: ["Core / Utility", "صفحات پایه و کاربردی"],
      HOMEPAGE: ["Homepage", "صفحه اصلی"],
      HOME: ["Homepage", "صفحه اصلی"],
      REMOVED: ["Removed (410)", "حذف‌شده (410)"],
    };
    if (map[c]) return _tx(map[c][0], map[c][1]);
    return faFallback || code || "-";
  }

  function _recordGroupLabel(code, faFallback) {
    const c = String(code || "").toUpperCase();
    const map = {
      LIVE_SITEMAP_PAGE: ["Live Sitemap Page", "برگه سایت‌مپ زنده"],
      LIVE_SITEMAP_POST: ["Live Sitemap Post", "پست سایت‌مپ زنده"],
      LIVE_SITEMAP_CATEGORY: ["Live Sitemap Category", "دسته‌بندی سایت‌مپ"],
      LIVE_SITEMAP_TEMPLATE: ["Live Sitemap Template", "قالب سایت‌مپ"],
      WP_REDIRECTION_FLATTENED: ["Legacy Redirect Rule", "قانون ریدایرکت قبلی"],
      GSC_LEGACY_RECOVERY: ["GSC Legacy Recovery", "بازیابی آدرس قدیمی GSC"],
      TAG_HIGH_EQUITY: ["High-Equity Tag", "تگ دارای ارزش سئو"],
      CATEGORY_PAGINATION: ["Category Pagination", "صفحه‌بندی دسته‌بندی"],
      TRASHED_OR_AUDIT_LEGACY: ["Audited & Pruned", "ممیزی و حذف‌شده"],
    };
    if (map[c]) return _tx(map[c][0], map[c][1]);
    return faFallback || code || "-";
  }

  function _tx(en, fa, vars) {
    if (window.SerpTectI18n && typeof window.SerpTectI18n.tx === "function") {
      return window.SerpTectI18n.tx(en, fa, vars);
    }
    if (!vars || typeof en !== "string") return en;
    return en.replace(/\{([a-zA-Z0-9_]+)\}/g, (m, k) =>
      Object.prototype.hasOwnProperty.call(vars, k) && vars[k] !== undefined && vars[k] !== null
        ? String(vars[k])
        : m
    );
  }

  function _esc(v) {
    if (window.escapeHtml) return window.escapeHtml(v);
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function _fmtNum(n) {
    const val = n === null || n === undefined || n === "" || Number.isNaN(Number(n)) ? 0 : Number(n);
    if (window.SerpTectI18n && typeof window.SerpTectI18n.formatNumber === "function") {
      return window.SerpTectI18n.formatNumber(val);
    }
    return val.toLocaleString("en-US");
  }

  function _toast(msg, type) {
    if (window.showToast) window.showToast(msg, type || "success");
  }

  function _actionBadge(act) {
    const map = {
      REDIRECT_301: { cls: "um-badge blue", label: _tx("301 Redirect", "301 انتقال") },
      MERGE_301: { cls: "um-badge purple", label: _tx("301 Merge", "301 ادغام") },
      KEEP_200: { cls: "um-badge emerald", label: _tx("200 Keep", "200 حفظ") },
      GONE_410: { cls: "um-badge rose", label: _tx("410 Gone", "410 حذف") },
    };
    const m = map[act] || { cls: "um-badge neutral", label: act || "-" };
    return `<span class="${m.cls}"><bdi dir="auto">${_esc(m.label)}</bdi></span>`;
  }

  function _liveHttpBadge(lbl) {
    const v = String(lbl || "200");
    if (v === "200") {
      return `<span class="um-badge emerald" title="${_esc(_tx("Current live response: 200", "پاسخ زنده فعلی سایت: 200"))}"><bdi dir="auto">${_esc(_tx("Live 200", "فعلی 200"))}</bdi></span>`;
    }
    if (v === "301") {
      return `<span class="um-badge blue" title="${_esc(_tx("Current live response: 301 to 200", "پاسخ زنده فعلی سایت: 301 به 200"))}"><bdi dir="auto">${_esc(_tx("Live 301", "فعلی 301"))}</bdi></span>`;
    }
    if (v === "301→404") {
      return `<span class="um-badge rose" title="${_esc(_tx("Current broken redirect on live site (will be fixed)", "ریدایرکت شکسته فعلی در سایت (اصلاح می‌شود)"))}"><bdi dir="auto">${_esc(_tx("Live 301→404", "فعلی 301→404"))}</bdi></span>`;
    }
    if (v === "404") {
      return `<span class="um-badge amber" title="${_esc(_tx("Current 404 page with traffic/internal links (will be recovered)", "صفحه 404 فعلی دارای ترافیک/لینک داخلی (بازیابی می‌شود)"))}"><bdi dir="auto">${_esc(_tx("Live 404", "فعلی 404"))}</bdi></span>`;
    }
    return `<span class="um-badge neutral"><bdi dir="ltr">${_esc(v)}</bdi></span>`;
  }

  function _priorityBadge(p) {
    const key = String(p || "MEDIUM").toUpperCase();
    const map = {
      CRITICAL: { cls: "um-badge rose", label: _tx("Critical", "فوری") },
      HIGH: { cls: "um-badge amber", label: _tx("High", "بالا") },
      MEDIUM: { cls: "um-badge blue", label: _tx("Medium", "متوسط") },
      LOW: { cls: "um-badge neutral", label: _tx("Low", "پایین") },
    };
    const m = map[key] || map.MEDIUM;
    return `<span class="${m.cls}">${_esc(m.label)}</span>`;
  }

  function _statusBadge(st) {
    const key = String(st || "PENDING").toUpperCase();
    const map = {
      PENDING: { cls: "um-status pending", label: _tx("Pending", "در انتظار") },
      APPROVED: { cls: "um-status approved", label: _tx("Approved", "تأییدشده") },
      IMPLEMENTED: { cls: "um-status implemented", label: _tx("Implemented", "پیاده‌سازی‌شده") },
      VERIFIED: { cls: "um-status verified", label: _tx("Verified", "تست‌شده") },
    };
    const m = map[key] || map.PENDING;
    return `<span class="${m.cls}">${_esc(m.label)}</span>`;
  }

  function _originBadge(orig) {
    if (orig === "MIGRATED_EXISTING") return `<span class="um-badge emerald">${_esc(_tx("Migrated", "مهاجرت‌یافته"))}</span>`;
    if (orig === "REWRITE_RESTORE") return `<span class="um-badge amber">${_esc(_tx("Rewritten & Restored", "بازنویسی و احیا"))}</span>`;
    return `<span class="um-badge blue">${_esc(_tx("New (CREATE)", "جدید (CREATE)"))}</span>`;
  }

  function _copyText(text, label) {
    if (!navigator.clipboard) {
      _toast(_tx("Clipboard copy not supported by browser", "کپی در مرورگر پشتیبانی نشد"), "error");
      return;
    }
    navigator.clipboard.writeText(text).then(() => {
      _toast(label || _tx("Copied to clipboard", "در کلیپ‌بورد کپی شد"));
    }).catch(() => _toast(_tx("Failed to copy", "خطا در کپی کردن"), "error"));
  }

  function _updateExportLinks(tenant) {
    const base = `/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/export`;
    const linkMap = {
      umBtnDlXlsx: `${base}/xlsx`,
      umBtnDlDocx: `${base}/docx`,
      umBtnDlCsv: `${base}/csv`,
      umBtnDlNginx: `${base}/nginx`,
      umBtnDlNextjs: `${base}/nextjs`,
      umBtnDlHtaccess: `${base}/htaccess`,
      umCardDlXlsx: `${base}/xlsx`,
      umCardDlDocx: `${base}/docx`,
      umCardDlCsv: `${base}/csv`,
      umCardDlNginx: `${base}/nginx`,
      umCardDlNextjs: `${base}/nextjs`,
      umCardDlHtaccess: `${base}/htaccess`,
    };
    Object.entries(linkMap).forEach(([id, href]) => {
      const el = document.getElementById(id);
      if (el) el.setAttribute("href", href);
    });
  }

  function _renderOverview(data) {
    UMState.overview = data;
    const emptyEl = document.getElementById("umEmptyState");
    const mainEl = document.getElementById("umWorkspaceMain");
    const navBadge = document.getElementById("urlManagerBadge");
    if (!data || data.status !== "SUCCESS") {
      if (emptyEl) emptyEl.style.display = "block";
      if (mainEl) mainEl.style.display = "none";
      if (navBadge) {
        navBadge.textContent = "";
        navBadge.style.display = "none";
      }
      return;
    }
    if (emptyEl) emptyEl.style.display = "none";
    if (mainEl) mainEl.style.display = "block";

    const s = data.summary || {};
    const c = data.validation_checks || {};

    // Sidebar badge
    if (navBadge) {
      if (s.total_redirect_and_legacy_rows) {
        navBadge.textContent = _fmtNum(s.total_redirect_and_legacy_rows);
        navBadge.style.display = "inline-flex";
      } else {
        navBadge.textContent = "";
        navBadge.style.display = "none";
      }
    }

    // 4 KPI Cards
    const setText = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };

    setText("umKpiRedirects", _fmtNum(s.redirects_301_count || 0));
    setText(
      "umKpiRedirectsDesc",
      _tx(
        "{direct} redirects + {merge} merges | {gone} explicit 410s (+{tags} tags)",
        "{direct} انتقال + {merge} ادغام | {gone} حذف ۴۱۰ صریح (+{tags} تگ)",
        {
          direct: _fmtNum(s.direct_301_count || 0),
          merge: _fmtNum(s.merge_301_count || 0),
          gone: _fmtNum(s.gone_410_explicit_count || 0),
          tags: _fmtNum(s.dormant_tags_410_wildcard_count || 0),
        }
      )
    );

    setText("umKpiNewPages", _fmtNum(s.new_pages_create_count || 0));
    setText(
      "umKpiNewPagesDesc",
      _tx(
        "All URLs clean ASCII, no dates or non-ASCII slugs ({dedup} duplicates prevented)",
        "تمام URLها انگلیسی، بدون تاریخ و فارسی (حذف {dedup} مورد تکراری)",
        { dedup: _fmtNum(s.deduplicated_create_prevented_count || 0) }
      )
    );

    setText("umKpiFinalPages", _fmtNum(s.final_new_site_pages_count || 0));
    setText(
      "umKpiFinalPagesDesc",
      _tx(
        "{migrated} migrated + {created} new in target sitemap",
        "{migrated} مهاجرت‌یافته + {created} جدید در سایت‌مپ جدید",
        {
          migrated: _fmtNum(s.final_migrated_pages_count || 0),
          created: _fmtNum(s.final_new_created_pages_count || 0),
        }
      )
    );

    setText("umKpiProtectedTraffic", _fmtNum(s.gsc_clicks_protected_16m || 0));
    setText(
      "umKpiProtectedTrafficDesc",
      _tx(
        "16-month clicks & {impr} GSC impressions + {hits} redirect hits",
        "کلیک ۱۶ماهه و {impr} ایمپرشن GSC + {hits} بازدید Redirection",
        {
          impr: _fmtNum(s.gsc_impressions_protected_16m || 0),
          hits: _fmtNum(s.wp_redirect_hits_preserved || 0),
        }
      )
    );

    // Subtab badges
    setText("umSubCountRedirects", _fmtNum(s.total_redirect_and_legacy_rows || 0));
    setText("umSubCountNewPages", _fmtNum(s.new_pages_create_count || 0));
    setText("umSubCountBlueprint", _fmtNum(s.final_new_site_pages_count || 0));

    // Group pill counts
    const gc = s.group_counts || {};
    setText("umPillAll", _fmtNum(s.total_redirect_and_legacy_rows || 0));
    setText("umPillSitemap", _fmtNum(s.live_sitemap_urls_audited || 0));
    setText("umPillPages", _fmtNum(gc.LIVE_SITEMAP_PAGE || 0));
    setText("umPillPosts", _fmtNum(gc.LIVE_SITEMAP_POST || 0));
    setText("umPillWpRed", _fmtNum(gc.WP_REDIRECTION_FLATTENED || 0));
    setText("umPillGscLeg", _fmtNum(gc.GSC_LEGACY_RECOVERY || 0));
    setText("umPillTags", _fmtNum(gc.TAG_HIGH_EQUITY || 0));
    setText("umPillCats", _fmtNum((gc.LIVE_SITEMAP_CATEGORY || 0) + (gc.CATEGORY_PAGINATION || 0)));
    setText("umPillAudit", _fmtNum((gc.TRASHED_OR_AUDIT_LEGACY || 0) + (gc.LIVE_SITEMAP_TEMPLATE || 0)));

    // QA Validation Strip
    const qaStrip = document.getElementById("umQaValidationStrip");
    if (qaStrip) {
      const gates = [
        { ok: c.passed, text: c.passed ? _tx("QA 100% PASS", "تضمین کیفیت ۱۰۰٪ PASS") : _tx("Needs QA review", "نیازمند بررسی QA") },
        { ok: (c.redirect_chains_count || 0) === 0, text: _tx("{count} redirect chains", "{count} زنجیره ریدایرکت", { count: _fmtNum(c.redirect_chains_count || 0) }) },
        { ok: (c.redirect_loops_count || 0) === 0, text: _tx("{count} loops", "{count} حلقه", { count: _fmtNum(c.redirect_loops_count || 0) }) },
        { ok: (c.unbacked_301_targets_count || 0) === 0, text: _tx("{count} unbacked targets", "{count} مقصد بی‌پشتیبان", { count: _fmtNum(c.unbacked_301_targets_count || 0) }) },
        { ok: (c.live_crawled_200_missing_count || 0) === 0, text: _tx("{count} uncovered live pages", "{count} صفحه زنده جامانده", { count: _fmtNum(c.live_crawled_200_missing_count || 0) }) },
        { ok: (c.persian_in_new_urls_count || 0) === 0, text: _tx("{count} non-ASCII in new URLs", "{count} فارسی در URL جدید", { count: _fmtNum(c.persian_in_new_urls_count || 0) }) },
        { ok: (c.dates_in_new_urls_count || 0) === 0, text: _tx("{count} dates in new URLs", "{count} تاریخ در URL جدید", { count: _fmtNum(c.dates_in_new_urls_count || 0) }) },
        { ok: (c.duplicate_new_pages_count || 0) === 0 && (c.overlap_new_vs_migrated_count || 0) === 0, text: _tx("0 overlaps & duplicates", "۰ تداخل و تکراری") },
        { ok: c.live_sitemap_covered === c.live_sitemap_total, text: _tx("Sitemap: {cov}/{tot}", "سایت‌مپ: {cov}/{tot}", { cov: _fmtNum(c.live_sitemap_covered), tot: _fmtNum(c.live_sitemap_total) }) },
        { ok: (c.wp_redirection_coverage_pct || 0) === 100, text: _tx("Redirect Rules: {cov} active (+{pruned} dead pruned)", "قوانین ریدایرکت: {cov} فعال (+{pruned} مورد حذف‌شده)", { cov: _fmtNum(c.wp_redirection_covered), pruned: _fmtNum(c.wp_redirection_pruned_dead || 0) }) },
      ];
      qaStrip.innerHTML = gates.map((g) => `
        <span class="um-qa-pill ${g.ok ? "ok" : "fail"}">
          <span class="um-qa-dot" aria-hidden="true"></span>
          <span>${_esc(g.text)}</span>
        </span>
      `).join("");
    }

    // Synchronize section filter pills & select options to actual sections present in this project
    _syncSectionControls(s);

    // Populate Sitemap & Server tab immediately
    _renderSitemapAndServerTab(data);
  }

  function _syncSectionControls(summary) {
    const counts = (summary && summary.target_section_counts) || {};
    const keys = Object.keys(counts).filter((k) => (counts[k] || 0) > 0);
    if (!keys.length) return;

    const pillHost = document.getElementById("umNewPageSectionPills");
    if (pillHost) {
      const order = ["ALL", ...keys.filter((k) => k !== "ALL" && k !== "REMOVED")];
      if (!order.includes(UMState.newPageSection)) UMState.newPageSection = "ALL";
      pillHost.innerHTML = order.map((sec) => {
        const label = sec === "ALL" ? _tx("All Sections", "همه بخش‌ها") : `${_sectionLabel(sec)} (${_fmtNum(counts[sec])})`;
        return `<button class="pill-filter ${UMState.newPageSection === sec ? "active" : ""}" data-umsec="${_esc(sec)}" type="button">${_esc(label)}</button>`;
      }).join("");
    }

    const syncSelect = (selId, allLabel) => {
      const sel = document.getElementById(selId);
      if (!sel) return;
      const cur = sel.value || "ALL";
      const opts = ["ALL", ...keys.filter((k) => k !== "ALL")];
      sel.innerHTML = opts.map((sec) => {
        const label = sec === "ALL" ? allLabel : `${_sectionLabel(sec)} (${_fmtNum(counts[sec])})`;
        return `<option value="${_esc(sec)}">${_esc(label)}</option>`;
      }).join("");
      sel.value = opts.includes(cur) ? cur : "ALL";
    };
    syncSelect("umRedSectionFilter", _tx("All Target Sections", "همه بخش‌های مقصد"));
    syncSelect("umBpSectionFilter", _tx("All Sections", "همه بخش‌ها"));
  }

  function _renderSitemapAndServerTab(data) {
    const s = data.summary || {};
    const smAudit = data.sitemap_audit || {};
    const smBody = document.getElementById("umSitemapAuditBody");
    if (smBody) {
      const rows = smAudit.sitemaps || [];
      smBody.innerHTML = rows.map((sm) => `
        <tr>
          <td><code dir="ltr">${_esc(sm.sitemap_name)}</code></td>
          <td class="num-cell">${_fmtNum(sm.total_urls)}</td>
          <td class="num-cell">${_fmtNum(sm.persian_urls)}</td>
          <td class="num-cell">${_fmtNum(sm.dated_urls)}</td>
          <td class="num-cell"><span class="um-badge ${sm.needs_fix_urls > 0 ? "amber" : "emerald"}">${_esc(_tx("{count} issues", "{count} مورد", { count: _fmtNum(sm.needs_fix_urls) }))}</span></td>
          <td><bdi dir="ltr" style="font-size:0.78rem; color:var(--text-muted);">${_esc((sm.lastmod || "").slice(0, 10))}</bdi></td>
        </tr>
      `).join("") || `<tr><td colspan="6" style="text-align:center; padding:18px;">${_esc(_tx("No data found", "داده‌ای یافت نشد"))}</td></tr>`;
    }

    // Issue summary chips
    const issueBox = document.getElementById("umIssuesBreakdownGrid");
    if (issueBox) {
      const ic = s.issue_counts || {};
      const cards = [
        { label: _tx("URLs with non-ASCII characters", "آدرس‌های دارای کاراکتر فارسی"), count: ic.PERSIAN_CHARS || 0, cls: "amber" },
        { label: _tx("Dated URLs (/YYYY/MM/DD/)", "آدرس‌های تاریخ‌دار (/YYYY/MM/DD/)"), count: ic.DATE_IN_URL || 0, cls: "amber" },
        { label: _tx("Commercial landing page in dated post", "لندینگ تجاری در پست تاریخ‌دار"), count: ic.MISPLACED_COMMERCIAL_IN_POST || 0, cls: "purple" },
        { label: _tx("Truncated non-ASCII slug", "اسلاگ فارسی قطع‌شده"), count: ic.TRUNCATED_SLUG || 0, cls: "rose" },
        { label: _tx("Flattened legacy redirect chains", "قوانین ریدایرکت مسطح‌شده"), count: ic.EXISTING_REDIRECT_CHAIN || 0, cls: "blue" },
        { label: _tx("Current 404 pages with GSC traffic", "صفحات ۴۰۴ فعلی دارای ترافیک GSC"), count: ic.CURRENT_404_WITH_TRAFFIC || 0, cls: "rose" },
        { label: _tx("Misleading slug (mismatched content type)", "اسلاگ نامرتبط با موضوع صفحه"), count: ic.MISLEADING_SLUG || 0, cls: "purple" },
        { label: _tx("Spelling typos & invalid punctuation", "غلط املایی و علائم غیرمجاز (، / ؟)"), count: (ic.SPELLING_TYPO || 0) + (ic.SPECIAL_PUNCTUATION || 0), cls: "rose" },
      ];
      issueBox.innerHTML = cards.map((c) => `
        <div class="um-issue-card">
          <span class="um-issue-count um-text-${c.cls}">${_fmtNum(c.count)}</span>
          <span class="um-issue-label">${_esc(c.label)}</span>
        </div>
      `).join("");
    }

    // URL Standards list
    const stdBox = document.getElementById("umUrlStandardsGrid");
    if (stdBox) {
      const prefixes = (data.url_standards && data.url_standards.prefixes) || {};
      stdBox.innerHTML = Object.entries(prefixes).map(([pfx, desc]) => `
        <div class="um-std-card">
          <code class="um-std-prefix" dir="ltr">${_esc(pfx)}</code>
          <p class="um-std-desc">${_esc(desc)}</p>
        </div>
      `).join("");
    }

    // Server rules table
    const srvBody = document.getElementById("umServerRulesBody");
    if (srvBody) {
      const srules = data.server_rules || [];
      srvBody.innerHTML = srules.map((sr) => `
        <tr>
          <td><code dir="ltr">${_esc(sr.id)}</code></td>
          <td>${_priorityBadge(sr.priority)}</td>
          <td><span class="um-badge ${sr.status_code === 301 ? "blue" : "rose"}"><bdi dir="ltr">${_esc(sr.status_code)}</bdi></span></td>
          <td><code class="um-url-code" dir="ltr">${_esc(sr.pattern)}</code></td>
          <td><code class="um-url-code" dir="ltr">${_esc(sr.target)}</code></td>
          <td style="font-size:0.82rem; color:var(--text-secondary);">${_esc(sr.reason)}</td>
        </tr>
      `).join("");
    }
  }

  async function loadRedirectsTable() {
    const tenant = _tenant();
    const tbody = document.getElementById("umRedirectsTableBody");
    if (!tbody) return;

    const action = (document.getElementById("umRedActionFilter") || {}).value || "ALL";
    const liveHttp = (document.getElementById("umRedLiveHttpFilter") || {}).value || "ALL";
    const section = (document.getElementById("umRedSectionFilter") || {}).value || "ALL";
    const issue = (document.getElementById("umRedIssueFilter") || {}).value || "ALL";
    const status = (document.getElementById("umRedStatusFilter") || {}).value || "ALL";
    const sort = (document.getElementById("umRedSortSelect") || {}).value || "gsc_impressions_desc";
    const search = (document.getElementById("umRedSearchInput") || {}).value || "";

    const params = new URLSearchParams({
      group: UMState.redirectGroup,
      action,
      live_http: liveHttp,
      section,
      issue,
      status,
      sort,
      limit: "600",
    });
    if (search.trim()) params.set("search", search.trim());

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/redirects?${params}`);
      const data = await res.json();
      if (data.status !== "SUCCESS") {
        UMState.lastRedirects = [];
        UMState.lastRedirectsLoaded = false;
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">${_esc(_tx("No data available.", "داده‌ای برای نمایش وجود ندارد."))}</td></tr>`;
        return;
      }

      const items = data.items || [];
      UMState.lastRedirects = items;
      UMState.lastRedirectsTotal = data.total_filtered || items.length;
      UMState.lastRedirectsLoaded = true;
      _renderRedirectsRows(items, UMState.lastRedirectsTotal);
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">${_esc(_tx("Failed to load redirect map", "خطا در بارگذاری نقشه ریدایرکت‌ها"))}</td></tr>`;
    }
  }

  function _renderRedirectsRows(items, totalFiltered) {
    const tbody = document.getElementById("umRedirectsTableBody");
    if (!tbody) return;
    const counterEl = document.getElementById("umRedCounter");
    if (counterEl) {
      counterEl.textContent = _tx("{count} rows", "{count} ردیف", { count: _fmtNum(totalFiltered || 0) });
    }

    if (!items || !items.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:28px; color:var(--text-muted);">${_esc(_tx("No URLs match the selected filters.", "هیچ آدرسی با فیلتر انتخاب‌شده یافت نشد."))}</td></tr>`;
      return;
    }

    const isFa = window.SerpTectI18n ? window.SerpTectI18n.isRtl() : false;
    tbody.innerHTML = items.map((r, idx) => {
      const issuesList = isFa ? (r.url_issues_fa || r.url_issues || []) : (r.url_issues || r.url_issues_fa || []);
      const issuesHtml = issuesList.slice(0, 3).map((iss) => `<span class="um-issue-chip">${_esc(iss)}</span>`).join("");
      const targetHtml = r.target_path
        ? `<div class="um-url-line">
             <code class="um-url-new" dir="ltr">${_esc(r.target_path)}</code>
             <button type="button" class="um-copy-mini" data-copy="${_esc(r.target_url)}" title="${_esc(_tx("Copy new URL", "کپی URL جدید"))}">${_esc(_tx("Copy", "کپی"))}</button>
           </div>`
        : `<span class="um-badge rose"><bdi dir="ltr">410 GONE</bdi></span>`;
      const trafficMeta = [];
      if (r.gsc_clicks_16m > 0 || r.gsc_impressions_16m > 0) {
        trafficMeta.push(
          `<span>GSC: <strong>${_fmtNum(r.gsc_clicks_16m)}</strong> ${_esc(_tx("clicks", "کلیک"))} / ${_fmtNum(r.gsc_impressions_16m)} ${_esc(_tx("impr.", "نمایش"))}</span>`
        );
      }
      if (r.wp_redirect_hits > 0) {
        trafficMeta.push(
          `<span>${_esc(_tx("WP Plugin", "پلاگین WP"))}: <strong>${_fmtNum(r.wp_redirect_hits)}</strong> ${_esc(_tx("hits", "هیت"))}</span>`
        );
      }
      if (!trafficMeta.length) {
        trafficMeta.push(`<span style="color:var(--text-dim);">${_esc(_tx("No recorded traffic", "بدون ترافیک ثبت‌شده"))}</span>`);
      }

      const grpLabel = _recordGroupLabel(r.record_group, r.record_group_fa);
      const secLabel = _sectionLabel(r.target_section, r.target_section_fa);

      return `
        <tr>
          <td>
            <div style="display:flex; flex-direction:column; gap:4px; align-items:flex-start;">
              <code class="um-rule-id" dir="ltr">${_esc(r.rule_id)}</code>
              ${_priorityBadge(r.priority)}
            </div>
          </td>
          <td>
            <div class="um-url-line">
              <code class="um-url-old" dir="ltr" title="${_esc(r.source_url)}">${_esc(r.source_path)}</code>
              <button type="button" class="um-copy-mini" data-copy="${_esc(r.source_url)}" title="${_esc(_tx("Copy legacy URL", "کپی URL قدیمی"))}">${_esc(_tx("Copy", "کپی"))}</button>
            </div>
            <div class="um-meta-sub">${_esc(grpLabel)}${r.in_live_sitemap ? ` • <bdi dir="ltr">${_esc(r.sitemap_source)}</bdi>` : ""}</div>
            ${issuesHtml ? `<div class="um-chip-row">${issuesHtml}</div>` : ""}
          </td>
          <td>
            <div style="display:flex; flex-direction:column; gap:5px; align-items:flex-start;">
              ${_actionBadge(r.http_action)}
              ${_liveHttpBadge(r.live_http_label)}
            </div>
          </td>
          <td>
            ${targetHtml}
            <div class="um-meta-sub">${_esc(secLabel)}${r.parent_new_path ? ` • ${_esc(_tx("Parent:", "والد:"))} <bdi dir="ltr">${_esc(r.parent_new_path)}</bdi>` : ""}</div>
          </td>
          <td>
            <div style="font-weight:600; font-size:0.84rem; color:var(--text-main);">${_esc(r.page_title || "-")}</div>
            ${r.primary_keyword ? `<div class="um-meta-sub">${_esc(_tx("Keyword:", "کلیدواژه:"))} ${_esc(r.primary_keyword)}</div>` : ""}
            <div class="um-reason-text">${_esc(r.decision_reason)}</div>
          </td>
          <td class="num-cell" style="font-size:0.78rem;">
            <div style="display:flex; flex-direction:column; gap:3px;">${trafficMeta.join("")}</div>
          </td>
          <td>
            <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">
              ${_statusBadge(r.implementation_status)}
              <button type="button" class="btn btn-secondary btn-sm um-btn-edit-redirect" data-idx="${idx}">${_esc(_tx("Edit", "ویرایش"))}</button>
            </div>
          </td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
      btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", _tx("URL copied", "آدرس URL کپی شد")));
    });
    tbody.querySelectorAll(".um-btn-edit-redirect").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = UMState.lastRedirects[Number(btn.dataset.idx)];
        if (item) openEditModal("redirect", item);
      });
    });
  }

  async function loadNewPagesTable() {
    const tenant = _tenant();
    const tbody = document.getElementById("umNewPagesTableBody");
    if (!tbody) return;

    const priority = (document.getElementById("umNpPriorityFilter") || {}).value || "ALL";
    const intent = (document.getElementById("umNpIntentFilter") || {}).value || "ALL";
    const status = (document.getElementById("umNpStatusFilter") || {}).value || "ALL";
    const sort = (document.getElementById("umNpSortSelect") || {}).value || "priority";
    const search = (document.getElementById("umNpSearchInput") || {}).value || "";

    const params = new URLSearchParams({
      section: UMState.newPageSection,
      priority,
      intent,
      status,
      sort,
      limit: "500",
    });
    if (search.trim()) params.set("search", search.trim());

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/new-pages?${params}`);
      const data = await res.json();
      if (data.status !== "SUCCESS") {
        UMState.lastNewPages = [];
        UMState.lastNewPagesLoaded = false;
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">${_esc(_tx("No data found.", "داده‌ای یافت نشد."))}</td></tr>`;
        return;
      }

      const items = data.items || [];
      const dedups = data.deduplication_log || [];
      UMState.lastNewPages = items;
      UMState.lastNewPagesTotal = data.total_filtered || items.length;
      UMState.lastNewPagesDedups = dedups;
      UMState.lastNewPagesLoaded = true;
      _renderNewPagesRows(items, UMState.lastNewPagesTotal, dedups);
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">${_esc(_tx("Failed to load new pages", "خطا در بارگذاری صفحات جدید"))}</td></tr>`;
    }
  }

  function _renderNewPagesRows(items, totalFiltered, dedups) {
    const tbody = document.getElementById("umNewPagesTableBody");
    if (!tbody) return;
    const counterEl = document.getElementById("umNpCounter");
    if (counterEl) {
      counterEl.textContent = _tx("{count} new pages", "{count} صفحه جدید", { count: _fmtNum(totalFiltered || 0) });
    }

    if (!items || !items.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:28px; color:var(--text-muted);">${_esc(_tx("No new pages match this filter.", "صفحه جدیدی با این فیلتر یافت نشد."))}</td></tr>`;
    } else {
      tbody.innerHTML = items.map((np, idx) => `
        <tr>
          <td>
            <div style="display:flex; flex-direction:column; gap:4px; align-items:flex-start;">
              <code class="um-rule-id" dir="ltr">${_esc(np.page_id)}</code>
              ${_priorityBadge(np.priority)}
            </div>
          </td>
          <td>
            <div style="font-weight:700; font-size:0.85rem; color:var(--text-main);">${_esc(np.page_name)}</div>
            <div class="um-meta-sub">${_esc(_tx("Primary Keyword:", "کلیدواژه اصلی:"))} <strong>${_esc(np.primary_keyword)}</strong></div>
            ${np.brand ? `<div class="um-meta-sub">${_esc(_tx("Brand:", "برند:"))} ${_esc(np.brand)} • ${_esc(_tx("Intent:", "قصد:"))} <bdi dir="ltr">${_esc(np.search_intent)}</bdi></div>` : ""}
          </td>
          <td>
            <div class="um-url-line">
              <code class="um-url-new" dir="ltr">${_esc(np.target_path)}</code>
              <button type="button" class="um-copy-mini" data-copy="${_esc(np.target_url)}" title="${_esc(_tx("Copy URL", "کپی URL"))}">${_esc(_tx("Copy", "کپی"))}</button>
            </div>
            <div class="um-meta-sub">${_esc(_sectionLabel(np.target_section, np.target_section_fa))} • ${_esc(_tx("Level {lvl}", "سطح {lvl}", { lvl: _fmtNum(np.architecture_level) }))}</div>
          </td>
          <td><code class="um-url-code" dir="ltr">${_esc(np.parent_new_path || "/")}</code></td>
          <td class="num-cell"><strong>${np.search_volume ? _fmtNum(np.search_volume) : "—"}</strong></td>
          <td>
            ${np.legacy_proposed_url ? `<code class="um-url-old" dir="ltr" style="font-size:0.74rem;">${_esc(np.legacy_proposed_url.replace(/^https?:\/\/[^/]+/, ""))}</code>` : `<span style="color:var(--text-dim); font-size:0.78rem;">${_esc(_tx("New structural hub", "هاب ساختاری جدید"))}</span>`}
            <div class="um-reason-text">${_esc(np.decision_reason)}</div>
          </td>
          <td>
            <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">
              ${_statusBadge(np.implementation_status)}
              <button type="button" class="btn btn-secondary btn-sm um-btn-edit-np" data-idx="${idx}">${_esc(_tx("Edit", "ویرایش"))}</button>
            </div>
          </td>
        </tr>
      `).join("");

      tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
        btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", _tx("New page URL copied", "آدرس صفحه جدید کپی شد")));
      });
      tbody.querySelectorAll(".um-btn-edit-np").forEach((btn) => {
        btn.addEventListener("click", () => {
          const item = UMState.lastNewPages[Number(btn.dataset.idx)];
          if (item) openEditModal("new_page", item);
        });
      });
    }

    const dedupBody = document.getElementById("umDedupLogBody");
    const dedupPanel = document.getElementById("umDedupLogPanel");
    if (dedupPanel && dedupBody) {
      dedupPanel.style.display = dedups && dedups.length ? "block" : "none";
      dedupBody.innerHTML = (dedups || []).map((d) => `
        <tr>
          <td><code dir="ltr">${_esc(d.page_id)}</code></td>
          <td>${_esc(d.primary_keyword)}</td>
          <td><code class="um-url-new" dir="ltr">${_esc(d.resolved_canonical_path)}</code></td>
          <td style="font-size:0.82rem; color:var(--text-secondary);">${_esc(d.reason)}</td>
        </tr>
      `).join("");
    }
  }

  async function loadBlueprintTable() {
    const tenant = _tenant();
    const tbody = document.getElementById("umBlueprintTableBody");
    if (!tbody) return;

    const section = (document.getElementById("umBpSectionFilter") || {}).value || "ALL";
    const sort = (document.getElementById("umBpSortSelect") || {}).value || "path_asc";
    const search = (document.getElementById("umBpSearchInput") || {}).value || "";

    const params = new URLSearchParams({
      origin: UMState.blueprintOrigin,
      section,
      sort,
      limit: "600",
    });
    if (search.trim()) params.set("search", search.trim());

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/blueprint?${params}`);
      const data = await res.json();
      if (data.status !== "SUCCESS") {
        UMState.lastBlueprint = [];
        UMState.lastBlueprintLoaded = false;
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">${_esc(_tx("No data found.", "داده‌ای یافت نشد."))}</td></tr>`;
        return;
      }
      const items = data.items || [];
      UMState.lastBlueprint = items;
      UMState.lastBlueprintTotal = data.total_filtered || items.length;
      UMState.lastBlueprintLoaded = true;
      _renderBlueprintRows(items, UMState.lastBlueprintTotal);
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">${_esc(_tx("Failed to load target site architecture", "خطا در بارگذاری معماری سایت جدید"))}</td></tr>`;
    }
  }

  function _renderBlueprintRows(items, totalFiltered) {
    const tbody = document.getElementById("umBlueprintTableBody");
    if (!tbody) return;
    const counterEl = document.getElementById("umBpCounter");
    if (counterEl) {
      counterEl.textContent = _tx("{count} final pages (HTTP 200)", "{count} صفحه نهایی (HTTP 200)", {
        count: _fmtNum(totalFiltered || 0),
      });
    }

    tbody.innerHTML = (items || []).map((bp) => `
      <tr>
        <td>
          <div class="um-url-line">
            <code class="um-url-new" dir="ltr">${_esc(bp.target_path)}</code>
            <button type="button" class="um-copy-mini" data-copy="${_esc(bp.target_url)}" title="${_esc(_tx("Copy final URL", "کپی URL نهایی"))}">${_esc(_tx("Copy", "کپی"))}</button>
          </div>
          <div class="um-meta-sub">${_esc(_sectionLabel(bp.target_section, bp.target_section_fa))} • ${_esc(_tx("Level {lvl}", "سطح {lvl}", { lvl: _fmtNum(bp.architecture_level) }))}</div>
        </td>
        <td>${_originBadge(bp.origin)}</td>
        <td><code class="um-url-code" dir="ltr">${_esc(bp.parent_new_path || "—")}</code></td>
        <td>
          <div style="font-weight:600; font-size:0.84rem;">${_esc(bp.page_name || "-")}</div>
          ${bp.primary_keyword ? `<div class="um-meta-sub">${_esc(bp.primary_keyword)}</div>` : ""}
        </td>
        <td class="num-cell">
          ${bp.inbound_redirects_count > 0 ? `<span class="um-badge purple">+${_fmtNum(bp.inbound_redirects_count)} ${_esc(_tx("redirects", "ریدایرکت"))}</span>` : `<span style="color:var(--text-dim);">${_esc(_fmtNum(0))}</span>`}
        </td>
        <td class="num-cell" style="font-size:0.8rem;">
          ${bp.inherited_gsc_clicks_16m > 0 || bp.inherited_gsc_impressions_16m > 0
            ? `<strong>${_fmtNum(bp.inherited_gsc_clicks_16m)}</strong> / ${_fmtNum(bp.inherited_gsc_impressions_16m)}`
            : `<span style="color:var(--text-dim);">—</span>`}
        </td>
        <td>${_priorityBadge(bp.priority)}</td>
      </tr>
    `).join("") || `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">${_esc(_tx("No items found.", "موردی یافت نشد."))}</td></tr>`;

    tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
      btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", _tx("Final URL copied", "URL نهایی کپی شد")));
    });
  }

  function openEditModal(itemType, item) {
    UMState.editingItem = { itemType, item };
    const isRed = itemType === "redirect";
    const titleEl = document.getElementById("umEditModalTitle");
    const srcGroup = document.getElementById("umEditSourceGroup");
    const actionGroup = document.getElementById("umEditActionGroup");
    const srcInp = document.getElementById("umEditSourcePath");
    const tgtInp = document.getElementById("umEditTargetPath");
    const actSel = document.getElementById("umEditHttpAction");
    const stSel = document.getElementById("umEditImplStatus");
    const notesInp = document.getElementById("umEditNotes");
    const errBox = document.getElementById("umEditErrorBox");

    if (errBox) { errBox.style.display = "none"; errBox.textContent = ""; }
    if (titleEl) {
      titleEl.textContent = isRed
        ? _tx("Edit Redirect Rule ({id})", "ویرایش قانون ریدایرکت ({id})", { id: item.rule_id })
        : _tx("Edit New Page URL ({id})", "ویرایش URL صفحه جدید ({id})", { id: item.page_id });
    }
    if (srcGroup) srcGroup.style.display = isRed ? "block" : "none";
    if (actionGroup) actionGroup.style.display = isRed ? "block" : "none";
    if (srcInp) srcInp.value = isRed ? item.source_path : item.page_id;
    if (tgtInp) tgtInp.value = item.target_path || "";
    if (actSel && isRed) actSel.value = item.http_action || "REDIRECT_301";
    if (stSel) stSel.value = item.implementation_status || "PENDING";
    if (notesInp) notesInp.value = item.decision_reason || "";

    if (window.openModal) window.openModal("umEditUrlModal");
    else {
      const m = document.getElementById("umEditUrlModal");
      if (m) m.classList.add("active");
    }
  }

  async function submitEditModal() {
    if (!UMState.editingItem) return;
    const { itemType, item } = UMState.editingItem;
    const tenant = _tenant();
    const tgtInp = document.getElementById("umEditTargetPath");
    const actSel = document.getElementById("umEditHttpAction");
    const stSel = document.getElementById("umEditImplStatus");
    const notesInp = document.getElementById("umEditNotes");
    const errBox = document.getElementById("umEditErrorBox");
    const btn = document.getElementById("umBtnSaveEdit");

    const payload = {
      item_type: itemType,
      item_key: itemType === "redirect" ? item.source_path : item.page_id,
      target_path: tgtInp ? tgtInp.value.trim() : null,
      http_action: itemType === "redirect" && actSel ? actSel.value : null,
      implementation_status: stSel ? stSel.value : null,
      notes: notesInp ? notesInp.value.trim() : null,
    };

    if (btn) btn.disabled = true;
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/override`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const out = await res.json();
      if (!res.ok) {
        if (errBox) {
          errBox.textContent = out.detail || _tx("Failed to save URL override", "خطا در ذخیره تغییر URL");
          errBox.style.display = "block";
        }
        return;
      }
      if (window.closeModal) window.closeModal("umEditUrlModal");
      else {
        const m = document.getElementById("umEditUrlModal");
        if (m) m.classList.remove("active");
      }
      _toast(_tx("URL changes saved and all QA gates re-validated", "تغییرات URL ذخیره و تمام گیت‌های تضمین کیفیت بازبینی شد"));
      await loadUrlManagerView();
    } catch (err) {
      if (errBox) {
        errBox.textContent = _tx("Server connection error", "خطای ارتباط با سرور");
        errBox.style.display = "block";
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function rebuildUrlMigration() {
    const tenant = _tenant();
    if (!tenant) return;
    const btn = document.getElementById("umBtnRebuild");
    if (btn) { btn.disabled = true; btn.textContent = _tx("Rebuilding...", "در حال بازسازی..."); }
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/rebuild`, { method: "POST" });
      const data = await res.json();
      if (res.ok && data.status === "SUCCESS") {
        _toast(_tx("URL migration map and all exports (XLSX, DOCX, Nginx, Next.js) rebuilt successfully", "نقشه URL و تمام فایل‌های خروجی (اکسل، ورد، Nginx، Next.js) با موفقیت بازسازی شد"));
        await loadUrlManagerView();
      } else {
        _toast(data.detail || _tx("Failed to rebuild URL map", "خطا در بازسازی نقشه URL"), "error");
      }
    } catch (err) {
      _toast(_tx("Network error during rebuild", "خطای شبکه در بازسازی"), "error");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = _tx("Rebuild & Validate", "بازسازی و اعتبارسنجی"); }
    }
  }

  async function openSpecModal() {
    const tenant = _tenant();
    if (!tenant) return;
    const modal = document.getElementById("umSpecModal");
    const contentEl = document.getElementById("umSpecModalContent");
    if (modal) modal.classList.add("active");
    if (contentEl) contentEl.textContent = _tx("Loading migration specification...", "در حال بارگذاری سند مشخصات مهاجرت...");
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/spec-md`);
      const text = await res.text();
      if (contentEl) contentEl.textContent = text;
    } catch {
      if (contentEl) contentEl.textContent = _tx("Failed to load specification document.", "خطا در دریافت سند متنی.");
    }
  }

  function resetUrlManagerState() {
    UMState.loadedTenant = null;
    UMState.overview = null;
    UMState.lastRedirects = [];
    UMState.lastRedirectsTotal = 0;
    UMState.lastRedirectsLoaded = false;
    UMState.lastNewPages = [];
    UMState.lastNewPagesTotal = 0;
    UMState.lastNewPagesDedups = [];
    UMState.lastNewPagesLoaded = false;
    UMState.lastBlueprint = [];
    UMState.lastBlueprintTotal = 0;
    UMState.lastBlueprintLoaded = false;
    const emptyEl = document.getElementById("umEmptyState");
    const mainEl = document.getElementById("umWorkspaceMain");
    const navBadge = document.getElementById("urlManagerBadge");
    if (emptyEl) emptyEl.style.display = "block";
    if (mainEl) mainEl.style.display = "none";
    if (navBadge) {
      navBadge.textContent = "";
      navBadge.style.display = "none";
    }
  }

  function switchUrlManagerSub(sub) {
    UMState.activeSub = sub || "redirects";
    document.querySelectorAll(".um-subtab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.umsub === UMState.activeSub);
    });
    ["redirects", "new_pages", "blueprint", "sitemap_server"].forEach((key) => {
      const pane = document.getElementById(`umSub-${key}`);
      if (pane) pane.style.display = key === UMState.activeSub ? "block" : "none";
    });
    if (UMState.activeSub === "redirects") loadRedirectsTable();
    else if (UMState.activeSub === "new_pages") loadNewPagesTable();
    else if (UMState.activeSub === "blueprint") loadBlueprintTable();
  }

  async function loadUrlManagerView() {
    const tenant = _tenant();
    if (!tenant) {
      resetUrlManagerState();
      return;
    }
    if (UMState.loadedTenant !== tenant) {
      resetUrlManagerState();
      UMState.loadedTenant = tenant;
    }
    const seq = ++UMState.loadSeq;
    _updateExportLinks(tenant);
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/overview`);
      const data = await res.json();
      if (seq !== UMState.loadSeq) return;
      _renderOverview(data);
      if (data.status === "SUCCESS") {
        switchUrlManagerSub(UMState.activeSub || "redirects");
      }
    } catch (err) {
      _toast(_tx("Failed to load URL Manager data", "خطا در بارگذاری داده‌های مدیریت URL"), "error");
    }
  }

  function initUrlManagerEvents() {
    document.querySelectorAll(".um-subtab").forEach((btn) => {
      btn.addEventListener("click", () => switchUrlManagerSub(btn.dataset.umsub));
    });

    // Redirect group pills
    document.querySelectorAll("#umRedirectGroupPills .pill-filter").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#umRedirectGroupPills .pill-filter").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        UMState.redirectGroup = btn.dataset.umgroup || "ALL";
        loadRedirectsTable();
      });
    });

    // New pages section pills (delegated so dynamically synced sections work cleanly)
    const npPillContainer = document.getElementById("umNewPageSectionPills");
    if (npPillContainer) {
      npPillContainer.addEventListener("click", (e) => {
        const btn = e.target.closest(".pill-filter");
        if (!btn) return;
        npPillContainer.querySelectorAll(".pill-filter").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        UMState.newPageSection = btn.dataset.umsec || "ALL";
        loadNewPagesTable();
      });
    }

    // Blueprint origin pills
    document.querySelectorAll("#umBlueprintOriginPills .pill-filter").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#umBlueprintOriginPills .pill-filter").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        UMState.blueprintOrigin = btn.dataset.umorig || "ALL";
        loadBlueprintTable();
      });
    });

    const debounce = (fn) => {
      clearTimeout(UMState.searchTimer);
      UMState.searchTimer = setTimeout(fn, 180);
    };

    const bind = (id, ev, fn) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener(ev, fn);
    };

    // Redirect filters
    bind("umRedSearchInput", "input", () => debounce(loadRedirectsTable));
    bind("umRedActionFilter", "change", loadRedirectsTable);
    bind("umRedLiveHttpFilter", "change", loadRedirectsTable);
    bind("umRedSectionFilter", "change", loadRedirectsTable);
    bind("umRedIssueFilter", "change", loadRedirectsTable);
    bind("umRedStatusFilter", "change", loadRedirectsTable);
    bind("umRedSortSelect", "change", loadRedirectsTable);

    // New pages filters
    bind("umNpSearchInput", "input", () => debounce(loadNewPagesTable));
    bind("umNpPriorityFilter", "change", loadNewPagesTable);
    bind("umNpIntentFilter", "change", loadNewPagesTable);
    bind("umNpStatusFilter", "change", loadNewPagesTable);
    bind("umNpSortSelect", "change", loadNewPagesTable);

    // Blueprint filters
    bind("umBpSearchInput", "input", () => debounce(loadBlueprintTable));
    bind("umBpSectionFilter", "change", loadBlueprintTable);
    bind("umBpSortSelect", "change", loadBlueprintTable);

    // Actions & Modals
    bind("umBtnRebuild", "click", rebuildUrlMigration);
    bind("umBtnViewSpec", "click", openSpecModal);
    bind("umBtnSaveEdit", "click", submitEditModal);
    bind("umBtnCopySpec", "click", () => {
      const txt = (document.getElementById("umSpecModalContent") || {}).textContent || "";
      _copyText(txt, _tx("Migration specification copied", "سند مشخصات مهاجرت کپی شد"));
    });

    if (window.SerpTectI18n && typeof window.SerpTectI18n.onLangChange === "function") {
      window.SerpTectI18n.onLangChange(() => {
        if (UMState.overview) _renderOverview(UMState.overview);
        if (UMState.lastRedirectsLoaded) _renderRedirectsRows(UMState.lastRedirects, UMState.lastRedirectsTotal);
        if (UMState.lastNewPagesLoaded) _renderNewPagesRows(UMState.lastNewPages, UMState.lastNewPagesTotal, UMState.lastNewPagesDedups);
        if (UMState.lastBlueprintLoaded) _renderBlueprintRows(UMState.lastBlueprint, UMState.lastBlueprintTotal);
      });
    }
  }

  window.loadUrlManagerView = loadUrlManagerView;
  window.switchUrlManagerSub = switchUrlManagerSub;
  window.resetUrlManagerState = resetUrlManagerState;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initUrlManagerEvents);
  } else {
    initUrlManagerEvents();
  }
})();
