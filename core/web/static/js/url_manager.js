/**
 * SerpTect — URL Management & Site Migration Workspace Controller
 * Manages Redirect Map (301/410), New Pages (CREATE), Target Site Blueprint (New Sitemap),
 * Live Sitemap Audit & Server Rules, Inline Override Editing, and Multi-Format Exports.
 */

(function () {
  "use strict";

  const UMState = {
    activeSub: "redirects",
    overview: null,
    redirectGroup: "ALL",
    newPageSection: "ALL",
    blueprintOrigin: "ALL",
    lastRedirects: [],
    lastNewPages: [],
    editingItem: null,
    searchTimer: null,
  };

  function _tenant() {
    return (window.State && window.State.activeTenant) || "demo_tenant";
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
    if (n === null || n === undefined || n === "") return "۰";
    return Number(n).toLocaleString("fa-IR");
  }

  function _toast(msg, type) {
    if (window.showToast) window.showToast(msg, type || "success");
  }

  function _actionBadge(act) {
    const map = {
      REDIRECT_301: { cls: "um-badge blue", label: "301 انتقال" },
      MERGE_301: { cls: "um-badge purple", label: "301 ادغام" },
      KEEP_200: { cls: "um-badge emerald", label: "200 حفظ" },
      GONE_410: { cls: "um-badge rose", label: "410 حذف" },
    };
    const m = map[act] || { cls: "um-badge neutral", label: act || "-" };
    return `<span class="${m.cls}"><bdi dir="ltr">${_esc(m.label)}</bdi></span>`;
  }

  function _liveHttpBadge(lbl) {
    const v = String(lbl || "200");
    if (v === "200") return `<span class="um-badge emerald" title="پاسخ زنده فعلی وردپرس: 200"><bdi dir="ltr">فعلی 200</bdi></span>`;
    if (v === "301") return `<span class="um-badge blue" title="پاسخ زنده فعلی وردپرس: 301 به 200"><bdi dir="ltr">فعلی 301</bdi></span>`;
    if (v === "301→404") return `<span class="um-badge rose" title="ریدایرکت شکسته فعلی در وردپرس (اصلاح می‌شود)"><bdi dir="ltr">فعلی 301→404</bdi></span>`;
    if (v === "404") return `<span class="um-badge amber" title="صفحه 404 فعلی در وردپرس دارای ترافیک/لینک داخلی (بازیابی می‌شود)"><bdi dir="ltr">فعلی 404</bdi></span>`;
    return `<span class="um-badge neutral"><bdi dir="ltr">${_esc(v)}</bdi></span>`;
  }

  function _priorityBadge(p) {
    const key = String(p || "MEDIUM").toUpperCase();
    const map = {
      CRITICAL: { cls: "um-badge rose", label: "فوری" },
      HIGH: { cls: "um-badge amber", label: "بالا" },
      MEDIUM: { cls: "um-badge blue", label: "متوسط" },
      LOW: { cls: "um-badge neutral", label: "پایین" },
    };
    const m = map[key] || map.MEDIUM;
    return `<span class="${m.cls}">${m.label}</span>`;
  }

  function _statusBadge(st) {
    const key = String(st || "PENDING").toUpperCase();
    const map = {
      PENDING: { cls: "um-status pending", label: "در انتظار" },
      APPROVED: { cls: "um-status approved", label: "تأییدشده" },
      IMPLEMENTED: { cls: "um-status implemented", label: "پیاده‌سازی‌شده" },
      VERIFIED: { cls: "um-status verified", label: "تست‌شده" },
    };
    const m = map[key] || map.PENDING;
    return `<span class="${m.cls}">${m.label}</span>`;
  }

  function _originBadge(orig) {
    if (orig === "MIGRATED_EXISTING") return `<span class="um-badge emerald">مهاجرت‌یافته</span>`;
    if (orig === "REWRITE_RESTORE") return `<span class="um-badge amber">بازنویسی و احیا</span>`;
    return `<span class="um-badge blue">جدید (CREATE)</span>`;
  }

  function _copyText(text, label) {
    if (!navigator.clipboard) {
      _toast("کپی در مرورگر پشتیبانی نشد", "error");
      return;
    }
    navigator.clipboard.writeText(text).then(() => {
      _toast(label || "در کلیپ‌بورد کپی شد");
    }).catch(() => _toast("خطا در کپی کردن", "error"));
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
    if (!data || data.status !== "SUCCESS") {
      if (emptyEl) emptyEl.style.display = "block";
      if (mainEl) mainEl.style.display = "none";
      return;
    }
    if (emptyEl) emptyEl.style.display = "none";
    if (mainEl) mainEl.style.display = "block";

    const s = data.summary || {};
    const c = data.validation_checks || {};

    // Sidebar badge
    const navBadge = document.getElementById("urlManagerBadge");
    if (navBadge && s.total_redirect_and_legacy_rows) {
      navBadge.textContent = _fmtNum(s.total_redirect_and_legacy_rows);
      navBadge.style.display = "inline-flex";
    }

    // 4 KPI Cards
    const setText = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };

    setText("umKpiRedirects", _fmtNum(s.redirects_301_count || 0));
    setText(
      "umKpiRedirectsDesc",
      `${_fmtNum(s.direct_301_count || 0)} انتقال + ${_fmtNum(s.merge_301_count || 0)} ادغام | ${_fmtNum(s.gone_410_explicit_count || 0)} حذف ۴۱۰ صریح (+${_fmtNum(s.dormant_tags_410_wildcard_count || 0)} تگ)`
    );

    setText("umKpiNewPages", _fmtNum(s.new_pages_create_count || 0));
    setText(
      "umKpiNewPagesDesc",
      `تمام URLها انگلیسی، بدون تاریخ و فارسی (حذف ${_fmtNum(s.deduplicated_create_prevented_count || 0)} مورد تکراری)`
    );

    setText("umKpiFinalPages", _fmtNum(s.final_new_site_pages_count || 0));
    setText(
      "umKpiFinalPagesDesc",
      `${_fmtNum(s.final_migrated_pages_count || 0)} مهاجرت‌یافته + ${_fmtNum(s.final_new_created_pages_count || 0)} جدید در سایت‌مپ جدید`
    );

    setText("umKpiProtectedTraffic", _fmtNum(s.gsc_clicks_protected_16m || 0));
    setText(
      "umKpiProtectedTrafficDesc",
      `کلیک ۱۶ماهه و ${_fmtNum(s.gsc_impressions_protected_16m || 0)} ایمپرشن GSC + ${_fmtNum(s.wp_redirect_hits_preserved || 0)} بازدید Redirection`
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
        { ok: c.passed, text: c.passed ? "تضمین کیفیت ۱۰۰٪ PASS" : "نیازمند بررسی QA" },
        { ok: (c.redirect_chains_count || 0) === 0, text: `${_fmtNum(c.redirect_chains_count || 0)} زنجیره ریدایرکت` },
        { ok: (c.redirect_loops_count || 0) === 0, text: `${_fmtNum(c.redirect_loops_count || 0)} حلقه` },
        { ok: (c.unbacked_301_targets_count || 0) === 0, text: `${_fmtNum(c.unbacked_301_targets_count || 0)} مقصد بی‌پشتیبان` },
        { ok: (c.live_crawled_200_missing_count || 0) === 0, text: `${_fmtNum(c.live_crawled_200_missing_count || 0)} صفحه زنده جامانده` },
        { ok: (c.persian_in_new_urls_count || 0) === 0, text: `${_fmtNum(c.persian_in_new_urls_count || 0)} فارسی در URL جدید` },
        { ok: (c.dates_in_new_urls_count || 0) === 0, text: `${_fmtNum(c.dates_in_new_urls_count || 0)} تاریخ در URL جدید` },
        { ok: (c.duplicate_new_pages_count || 0) === 0 && (c.overlap_new_vs_migrated_count || 0) === 0, text: "۰ تداخل و تکراری" },
        { ok: c.live_sitemap_covered === c.live_sitemap_total, text: `سایت‌مپ: ${_fmtNum(c.live_sitemap_covered)}/${_fmtNum(c.live_sitemap_total)}` },
        { ok: (c.wp_redirection_coverage_pct || 0) === 100, text: `Redirection WP: ${_fmtNum(c.wp_redirection_covered)} فعال (+${_fmtNum(c.wp_redirection_pruned_dead || 0)} دمو حذف‌شده)` },
      ];
      qaStrip.innerHTML = gates.map((g) => `
        <span class="um-qa-pill ${g.ok ? "ok" : "fail"}">
          <span class="um-qa-dot" aria-hidden="true"></span>
          <span>${_esc(g.text)}</span>
        </span>
      `).join("");
    }

    // Populate Sitemap & Server tab immediately
    _renderSitemapAndServerTab(data);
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
          <td class="num-cell"><span class="um-badge ${sm.needs_fix_urls > 0 ? "amber" : "emerald"}">${_fmtNum(sm.needs_fix_urls)} مورد</span></td>
          <td><bdi dir="ltr" style="font-size:0.78rem; color:var(--text-muted);">${_esc((sm.lastmod || "").slice(0, 10))}</bdi></td>
        </tr>
      `).join("") || `<tr><td colspan="6" style="text-align:center; padding:18px;">داده‌ای یافت نشد</td></tr>`;
    }

    // Issue summary chips
    const issueBox = document.getElementById("umIssuesBreakdownGrid");
    if (issueBox) {
      const ic = s.issue_counts || {};
      const cards = [
        { label: "آدرس‌های دارای کاراکتر فارسی", count: ic.PERSIAN_CHARS || 0, cls: "amber" },
        { label: "آدرس‌های تاریخ‌دار (/YYYY/MM/DD/)", count: ic.DATE_IN_URL || 0, cls: "amber" },
        { label: "لندینگ تجاری در پست تاریخ‌دار", count: ic.MISPLACED_COMMERCIAL_IN_POST || 0, cls: "purple" },
        { label: "اسلاگ فارسی قطع‌شده (...-اصفه)", count: ic.TRUNCATED_SLUG || 0, cls: "rose" },
        { label: "قوانین پلاگین Redirection مسطح‌شده", count: ic.EXISTING_REDIRECT_CHAIN || 0, cls: "blue" },
        { label: "صفحات ۴۰۴ فعلی دارای ترافیک GSC", count: ic.CURRENT_404_WITH_TRAFFIC || 0, cls: "rose" },
        { label: "اسلاگ نامرتبط با موضوع (مثل agency برای مقاله)", count: ic.MISLEADING_SLUG || 0, cls: "purple" },
        { label: "غلط املایی و علائم غیرمجاز (، / ؟)", count: (ic.SPELLING_TYPO || 0) + (ic.SPECIAL_PUNCTUATION || 0), cls: "rose" },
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
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">داده‌ای برای نمایش وجود ندارد.</td></tr>`;
        return;
      }

      const items = data.items || [];
      UMState.lastRedirects = items;
      const counterEl = document.getElementById("umRedCounter");
      if (counterEl) counterEl.textContent = `${_fmtNum(data.total_filtered)} ردیف`;

      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:28px; color:var(--text-muted);">هیچ آدرسی با فیلتر انتخاب‌شده یافت نشد.</td></tr>`;
        return;
      }

      tbody.innerHTML = items.map((r, idx) => {
        const issuesHtml = (r.url_issues_fa || []).slice(0, 3).map((iss) => `<span class="um-issue-chip">${_esc(iss)}</span>`).join("");
        const targetHtml = r.target_path
          ? `<div class="um-url-line">
               <code class="um-url-new" dir="ltr">${_esc(r.target_path)}</code>
               <button type="button" class="um-copy-mini" data-copy="${_esc(r.target_url)}" title="کپی URL جدید">کپی</button>
             </div>`
          : `<span class="um-badge rose"><bdi dir="ltr">410 GONE</bdi></span>`;
        const trafficMeta = [];
        if (r.gsc_clicks_16m > 0 || r.gsc_impressions_16m > 0) {
          trafficMeta.push(`<span>GSC: <strong>${_fmtNum(r.gsc_clicks_16m)}</strong> کلیک / ${_fmtNum(r.gsc_impressions_16m)} نمایش</span>`);
        }
        if (r.wp_redirect_hits > 0) {
          trafficMeta.push(`<span>پلاگین WP: <strong>${_fmtNum(r.wp_redirect_hits)}</strong> هیت</span>`);
        }
        if (!trafficMeta.length) {
          trafficMeta.push(`<span style="color:var(--text-dim);">بدون ترافیک ثبت‌شده</span>`);
        }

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
                <button type="button" class="um-copy-mini" data-copy="${_esc(r.source_url)}" title="کپی URL قدیمی">کپی</button>
              </div>
              <div class="um-meta-sub">${_esc(r.record_group_fa)}${r.in_live_sitemap ? ` • <bdi dir="ltr">${_esc(r.sitemap_source)}</bdi>` : ""}</div>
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
              <div class="um-meta-sub">${_esc(r.target_section_fa)}${r.parent_new_path ? ` • والد: <bdi dir="ltr">${_esc(r.parent_new_path)}</bdi>` : ""}</div>
            </td>
            <td>
              <div style="font-weight:600; font-size:0.84rem; color:var(--text-main);">${_esc(r.page_title || "-")}</div>
              ${r.primary_keyword ? `<div class="um-meta-sub">کلیدواژه: ${_esc(r.primary_keyword)}</div>` : ""}
              <div class="um-reason-text">${_esc(r.decision_reason)}</div>
            </td>
            <td class="num-cell" style="font-size:0.78rem;">
              <div style="display:flex; flex-direction:column; gap:3px;">${trafficMeta.join("")}</div>
            </td>
            <td>
              <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">
                ${_statusBadge(r.implementation_status)}
                <button type="button" class="btn btn-secondary btn-sm um-btn-edit-redirect" data-idx="${idx}">ویرایش</button>
              </div>
            </td>
          </tr>
        `;
      }).join("");

      tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
        btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", "آدرس URL کپی شد"));
      });
      tbody.querySelectorAll(".um-btn-edit-redirect").forEach((btn) => {
        btn.addEventListener("click", () => {
          const item = UMState.lastRedirects[Number(btn.dataset.idx)];
          if (item) openEditModal("redirect", item);
        });
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">خطا در بارگذاری نقشه ریدایرکت‌ها</td></tr>`;
    }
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
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">داده‌ای یافت نشد.</td></tr>`;
        return;
      }

      const items = data.items || [];
      UMState.lastNewPages = items;
      const counterEl = document.getElementById("umNpCounter");
      if (counterEl) counterEl.textContent = `${_fmtNum(data.total_filtered)} صفحه جدید`;

      if (!items.length) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:28px; color:var(--text-muted);">صفحه جدیدی با این فیلتر یافت نشد.</td></tr>`;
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
              <div class="um-meta-sub">کلیدواژه اصلی: <strong>${_esc(np.primary_keyword)}</strong></div>
              ${np.brand ? `<div class="um-meta-sub">برند: ${_esc(np.brand)} • قصد: <bdi dir="ltr">${_esc(np.search_intent)}</bdi></div>` : ""}
            </td>
            <td>
              <div class="um-url-line">
                <code class="um-url-new" dir="ltr">${_esc(np.target_path)}</code>
                <button type="button" class="um-copy-mini" data-copy="${_esc(np.target_url)}" title="کپی URL">کپی</button>
              </div>
              <div class="um-meta-sub">${_esc(np.target_section_fa)} • سطح ${_fmtNum(np.architecture_level)}</div>
            </td>
            <td><code class="um-url-code" dir="ltr">${_esc(np.parent_new_path || "/")}</code></td>
            <td class="num-cell"><strong>${np.search_volume ? _fmtNum(np.search_volume) : "—"}</strong></td>
            <td>
              ${np.legacy_proposed_url ? `<code class="um-url-old" dir="ltr" style="font-size:0.74rem;">${_esc(np.legacy_proposed_url.replace(/^https?:\/\/[^/]+/, ""))}</code>` : `<span style="color:var(--text-dim); font-size:0.78rem;">هاب ساختاری جدید</span>`}
              <div class="um-reason-text">${_esc(np.decision_reason)}</div>
            </td>
            <td>
              <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">
                ${_statusBadge(np.implementation_status)}
                <button type="button" class="btn btn-secondary btn-sm um-btn-edit-np" data-idx="${idx}">ویرایش</button>
              </div>
            </td>
          </tr>
        `).join("");

        tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
          btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", "آدرس صفحه جدید کپی شد"));
        });
        tbody.querySelectorAll(".um-btn-edit-np").forEach((btn) => {
          btn.addEventListener("click", () => {
            const item = UMState.lastNewPages[Number(btn.dataset.idx)];
            if (item) openEditModal("new_page", item);
          });
        });
      }

      // Render deduplication prevention log
      const dedupBody = document.getElementById("umDedupLogBody");
      const dedupPanel = document.getElementById("umDedupLogPanel");
      const dedups = data.deduplication_log || [];
      if (dedupPanel && dedupBody) {
        dedupPanel.style.display = dedups.length ? "block" : "none";
        dedupBody.innerHTML = dedups.map((d) => `
          <tr>
            <td><code dir="ltr">${_esc(d.page_id)}</code></td>
            <td>${_esc(d.primary_keyword)}</td>
            <td><code class="um-url-new" dir="ltr">${_esc(d.resolved_canonical_path)}</code></td>
            <td style="font-size:0.82rem; color:var(--text-secondary);">${_esc(d.reason)}</td>
          </tr>
        `).join("");
      }
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">خطا در بارگذاری صفحات جدید</td></tr>`;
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
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">داده‌ای یافت نشد.</td></tr>`;
        return;
      }
      const items = data.items || [];
      const counterEl = document.getElementById("umBpCounter");
      if (counterEl) counterEl.textContent = `${_fmtNum(data.total_filtered)} صفحه نهایی (HTTP 200)`;

      tbody.innerHTML = items.map((bp) => `
        <tr>
          <td>
            <div class="um-url-line">
              <code class="um-url-new" dir="ltr">${_esc(bp.target_path)}</code>
              <button type="button" class="um-copy-mini" data-copy="${_esc(bp.target_url)}" title="کپی URL نهایی">کپی</button>
            </div>
            <div class="um-meta-sub">${_esc(bp.target_section_fa)} • سطح ${_fmtNum(bp.architecture_level)}</div>
          </td>
          <td>${_originBadge(bp.origin)}</td>
          <td><code class="um-url-code" dir="ltr">${_esc(bp.parent_new_path || "—")}</code></td>
          <td>
            <div style="font-weight:600; font-size:0.84rem;">${_esc(bp.page_name || "-")}</div>
            ${bp.primary_keyword ? `<div class="um-meta-sub">${_esc(bp.primary_keyword)}</div>` : ""}
          </td>
          <td class="num-cell">
            ${bp.inbound_redirects_count > 0 ? `<span class="um-badge purple">+${_fmtNum(bp.inbound_redirects_count)} ریدایرکت</span>` : `<span style="color:var(--text-dim);">۰</span>`}
          </td>
          <td class="num-cell" style="font-size:0.8rem;">
            ${bp.inherited_gsc_clicks_16m > 0 || bp.inherited_gsc_impressions_16m > 0
              ? `<strong>${_fmtNum(bp.inherited_gsc_clicks_16m)}</strong> / ${_fmtNum(bp.inherited_gsc_impressions_16m)}`
              : `<span style="color:var(--text-dim);">—</span>`}
          </td>
          <td>${_priorityBadge(bp.priority)}</td>
        </tr>
      `).join("") || `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">موردی یافت نشد.</td></tr>`;

      tbody.querySelectorAll(".um-copy-mini").forEach((btn) => {
        btn.addEventListener("click", () => _copyText(btn.dataset.copy || "", "URL نهایی کپی شد"));
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--accent-rose);">خطا در بارگذاری معماری سایت جدید</td></tr>`;
    }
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
        ? `ویرایش قانون ریدایرکت (${item.rule_id})`
        : `ویرایش URL صفحه جدید (${item.page_id})`;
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
          errBox.textContent = out.detail || "خطا در ذخیره تغییر URL";
          errBox.style.display = "block";
        }
        return;
      }
      if (window.closeModal) window.closeModal("umEditUrlModal");
      else {
        const m = document.getElementById("umEditUrlModal");
        if (m) m.classList.remove("active");
      }
      _toast("تغییرات URL ذخیره و تمام گیت‌های تضمین کیفیت بازبینی شد");
      await loadUrlManagerView();
    } catch (err) {
      if (errBox) {
        errBox.textContent = "خطای ارتباط با سرور";
        errBox.style.display = "block";
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function rebuildUrlMigration() {
    const tenant = _tenant();
    const btn = document.getElementById("umBtnRebuild");
    if (btn) { btn.disabled = true; btn.textContent = "در حال بازسازی..."; }
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/rebuild`, { method: "POST" });
      const data = await res.json();
      if (res.ok && data.status === "SUCCESS") {
        _toast("نقشه URL و تمام فایل‌های خروجی (اکسل، ورد، Nginx، Next.js) با موفقیت بازسازی شد");
        await loadUrlManagerView();
      } else {
        _toast(data.detail || "خطا در بازسازی نقشه URL", "error");
      }
    } catch (err) {
      _toast("خطای شبکه در بازسازی", "error");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "بازسازی و اعتبارسنجی"; }
    }
  }

  async function openSpecModal() {
    const tenant = _tenant();
    const modal = document.getElementById("umSpecModal");
    const contentEl = document.getElementById("umSpecModalContent");
    if (modal) modal.classList.add("active");
    if (contentEl) contentEl.textContent = "در حال بارگذاری سند مشخصات مهاجرت...";
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/spec-md`);
      const text = await res.text();
      if (contentEl) contentEl.textContent = text;
    } catch {
      if (contentEl) contentEl.textContent = "خطا در دریافت سند متنی.";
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
    _updateExportLinks(tenant);
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/url-manager/overview`);
      const data = await res.json();
      _renderOverview(data);
      if (data.status === "SUCCESS") {
        switchUrlManagerSub(UMState.activeSub || "redirects");
      }
    } catch (err) {
      _toast("خطا در بارگذاری داده‌های مدیریت URL", "error");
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

    // New pages section pills
    document.querySelectorAll("#umNewPageSectionPills .pill-filter").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#umNewPageSectionPills .pill-filter").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        UMState.newPageSection = btn.dataset.umsec || "ALL";
        loadNewPagesTable();
      });
    });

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
      _copyText(txt, "سند مشخصات مهاجرت کپی شد");
    });
  }

  window.loadUrlManagerView = loadUrlManagerView;
  window.switchUrlManagerSub = switchUrlManagerSub;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initUrlManagerEvents);
  } else {
    initUrlManagerEvents();
  }
})();
