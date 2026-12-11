/**
 * SerpTect — Technical Crawl Studio Controller
 * Orchestrates Crawl Runs, Live Smart Sync, Page Inspector, Redirect Chains,
 * Internal PageRank Link Graph, and Run-to-Run Diff Comparator.
 * Concept 3 (Editorial Light + Carbon Dark), Impeccable Operate Mode, Persian RTL.
 */
(function () {
  "use strict";

  const StudioState = {
    activeSubTab: "pages",
    selectedRunId: null,
    runs: [],
    freshness: null,
    checks: null,
    crawlStatus: null,
    pagesData: null,
    pagesOffset: 0,
    pagesLimit: 50,
    pagesFilters: {
      search: "",
      status_group: "all",
      indexability: "all",
      issue: "all",
    },
    findingsData: null,
    findingsSeverity: "ALL",
    findingsSearch: "",
    redirectsData: null,
    redirectsFilter: "all",
    linkGraphData: null,
    diffData: null,
    inspectorUrl: null,
    pollTimer: null,
    isLoading: false,
  };

  function getTenant() {
    return (window.State && window.State.activeTenant) || "demo_tenant";
  }

  function esc(v) {
    if (window.escapeHtml) return window.escapeHtml(v);
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtNum(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "۰";
    return Number(n).toLocaleString("fa-IR");
  }

  function fmtDate(iso) {
    if (!iso) return "ثبت نشده";
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return esc(iso);
      return (
        d.toLocaleDateString("fa-IR") +
        " — " +
        d.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" })
      );
    } catch {
      return esc(iso);
    }
  }

  function decodeUrlDisplay(url) {
    try {
      return decodeURIComponent(String(url || ""));
    } catch {
      return String(url || "");
    }
  }

  function toast(msg, type) {
    if (window.showToast) window.showToast(msg, type || "success");
  }

  function svgIcon(name) {
    const icons = {
      sync: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>',
      play: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><polygon points="6 4 20 12 6 20 6 4"/></svg>',
      stop: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="1.5"/></svg>',
      check: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>',
      alert: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5"/><path d="M12 16.5h.01"/></svg>',
      link: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
      layers: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2 9 4.5-9 4.5-9-4.5Z"/><path d="m3 12 9 4.5 9-4.5"/><path d="m3 17.5 9 4.5 9-4.5"/></svg>',
      globe: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8"/><path d="M3.6 15h16.8"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/></svg>',
      cpu: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/></svg>',
      close: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>',
      diff: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3v12"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>',
      external: '<svg class="cs-svg cs-svg-xs" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>',
    };
    return icons[name] || "";
  }

  function statusBadge(code) {
    const c = Number(code || 0);
    let tone = "neutral";
    if (c >= 200 && c < 300) tone = "success";
    else if (c >= 300 && c < 400) tone = "warning";
    else if (c >= 400 || c === 0) tone = "danger";
    return `<span class="cs-code-pill cs-tone-${tone} cs-num"><bdi dir="ltr">${c === 0 ? "ERR" : esc(c)}</bdi></span>`;
  }

  function severityBadge(sev) {
    const s = String(sev || "INFO").toUpperCase();
    let tone = "info";
    let label = "اطلاعات";
    if (s === "CRITICAL" || s === "HIGH") {
      tone = "danger";
      label = s === "CRITICAL" ? "بحرانی" : "بالا";
    } else if (s === "WARNING" || s === "MEDIUM") {
      tone = "warning";
      label = "هشدار";
    }
    return `<span class="cs-pill cs-tone-${tone}">${label} (<bdi dir="ltr">${esc(s)}</bdi>)</span>`;
  }

  async function apiGet(path) {
    const res = await fetch(`/api/v1/projects/${getTenant()}/technical${path}`, { cache: "no-store" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || data.message || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(path, body) {
    const opts = { method: "POST" };
    if (body !== undefined) {
      opts.headers = { "Content-Type": "application/json" };
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(`/api/v1/projects/${getTenant()}/technical${path}`, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || data.message || `HTTP ${res.status}`);
    return data;
  }

  function renderFreshnessStrip() {
    const el = document.getElementById("csFreshnessStrip");
    if (!el) return;
    const f = StudioState.freshness || {};
    const run = f.latest_crawl_run || null;
    const tags = f.tag_live_sync || null;
    const sm = f.live_sitemaps || null;
    const mig = f.url_migration || null;

    const runSummary = run
      ? `${fmtNum(run.urls_crawled || 0)} صفحه (${fmtDate(run.completed_at || run.started_at)})`
      : "هنوز خزش ثبت نشده";

    let tagSummary = "نیازمند بررسی";
    let tagTone = "neutral";
    if (tags) {
      const pending = Number(tags.still_exists_count || 0);
      const urgent = Number(tags.deleted_needs_301_count || 0);
      const redir = Number(tags.redirected_301_count || 0);
      const delOk = Number(tags.deleted_success_count || 0);
      tagSummary = `${fmtNum(delOk)} حذف · ${fmtNum(urgent)} نیازمند ۳۰۱ · ${fmtNum(redir)} ریدایرکت فعال · ${fmtNum(pending)} باقی‌مانده`;
      tagTone = pending === 0 ? (urgent > 0 ? "warning" : "success") : "danger";
    }

    const smSummary = sm && sm.total_urls !== undefined
      ? `${fmtNum(sm.total_urls)} آدرس (${fmtDate(sm.fetched_at_utc)})`
      : "سایت‌مپ زنده همگام نشده";

    let migSummary = "ساخته نشده";
    let migTone = "neutral";
    if (mig && mig.final_new_site_pages_count !== undefined) {
      migSummary = mig.passed
        ? `QA تاییدشده · ${fmtNum(mig.redirects_301_count || 0)} ریدایرکت ۳۰۱`
        : `نیازمند بررسی (${fmtNum(mig.live_crawled_200_missing_count || 0)} آدرس پوشش‌داده‌نشده)`;
      migTone = mig.passed ? "success" : "danger";
    }

    el.innerHTML = `
      <div class="cs-freshness-items">
        <div class="cs-fresh-pill">
          <span class="cs-fresh-dot cs-tone-${run ? "success" : "neutral"}"></span>
          <span class="cs-fresh-label">آخرین خزش:</span>
          <span class="cs-fresh-val cs-num">${esc(runSummary)}</span>
        </div>
        <div class="cs-fresh-pill">
          <span class="cs-fresh-dot cs-tone-${tagTone}"></span>
          <span class="cs-fresh-label">وضعیت زنده تگ‌ها:</span>
          <span class="cs-fresh-val cs-num">${esc(tagSummary)}</span>
        </div>
        <div class="cs-fresh-pill">
          <span class="cs-fresh-dot cs-tone-${sm ? "success" : "neutral"}"></span>
          <span class="cs-fresh-label">سایت‌مپ زنده:</span>
          <span class="cs-fresh-val cs-num">${esc(smSummary)}</span>
        </div>
        <div class="cs-fresh-pill">
          <span class="cs-fresh-dot cs-tone-${migTone}"></span>
          <span class="cs-fresh-label">مهاجرت URL:</span>
          <span class="cs-fresh-val cs-num">${esc(migSummary)}</span>
        </div>
      </div>
      <button type="button" id="btnSyncAllLive" class="btn btn-secondary btn-sm cs-btn-icon">
        ${svgIcon("sync")}
        <span>همگام‌سازی کامل با سایت زنده</span>
      </button>
    `;

    const syncBtn = document.getElementById("btnSyncAllLive");
    if (syncBtn) {
      syncBtn.addEventListener("click", syncAll);
    }
  }

  function renderRunSelector() {
    const sel = document.getElementById("selectCrawlRunId");
    const cancelBtn = document.getElementById("btnCancelCrawl");
    const resumeBtn = document.getElementById("btnResumeCrawl");
    const badgeEl = document.getElementById("crawlEngineBadge");
    if (!sel) return;

    const runs = StudioState.runs || [];
    if (runs.length === 0) {
      sel.innerHTML = `<option value="">بدون تاریخچه خزش</option>`;
    } else {
      sel.innerHTML = runs
        .map((r) => {
          const id = r.run_id || "";
          const dt = fmtDate(r.started_at || r.completed_at);
          const count = fmtNum(r.urls_crawled || 0);
          const st = r.status || "COMPLETED";
          return `<option value="${esc(id)}" ${id === StudioState.selectedRunId ? "selected" : ""}>${esc(r.engine || "SCRAPY_SEO")} — ${count} صفحه (${esc(st)}) | ${esc(dt)}</option>`;
        })
        .join("");
    }

    const activeRun = (StudioState.crawlStatus?.active_runs || [])[0] || runs.find((r) => ["RUNNING", "CANCELLING"].includes(r.status));
    const currentRun = runs.find((r) => r.run_id === StudioState.selectedRunId) || runs[0];

    if (cancelBtn) {
      cancelBtn.style.display = activeRun ? "inline-flex" : "none";
      cancelBtn.dataset.runId = activeRun ? activeRun.run_id : "";
    }
    if (resumeBtn) {
      const canResume = currentRun && ["CANCELLED", "TIMEOUT", "FAILED", "INTERRUPTED"].includes(currentRun.status);
      resumeBtn.style.display = canResume ? "inline-flex" : "none";
      resumeBtn.dataset.runId = canResume ? currentRun.run_id : "";
    }
    if (badgeEl) {
      if (activeRun) {
        badgeEl.className = "cs-status-chip cs-tone-info";
        badgeEl.textContent = "خزش در حال اجرا";
      } else if (currentRun) {
        badgeEl.className = `cs-status-chip cs-tone-${currentRun.status === "FAILED" ? "danger" : "success"}`;
        badgeEl.textContent = `${currentRun.engine || "SCRAPY_SEO"} · ${fmtNum(currentRun.urls_crawled || 0)} صفحه`;
      } else {
        badgeEl.className = "cs-status-chip cs-tone-neutral";
        badgeEl.textContent = "خزشگر آماده";
      }
    }

    // Populate Diff run selects too
    const diffOld = document.getElementById("csDiffOldRun");
    const diffNew = document.getElementById("csDiffNewRun");
    if (diffOld && diffNew && runs.length >= 2) {
      const curOld = diffOld.value || runs[1].run_id;
      const curNew = diffNew.value || runs[0].run_id;
      const optsHtml = (selectedVal) =>
        runs
          .map(
            (r) =>
              `<option value="${esc(r.run_id)}" ${r.run_id === selectedVal ? "selected" : ""}>${esc(r.run_id)} (${fmtNum(r.urls_crawled || 0)} صفحه — ${fmtDate(r.started_at)})</option>`
          )
          .join("");
      diffOld.innerHTML = optsHtml(curOld);
      diffNew.innerHTML = optsHtml(curNew);
    }
  }

  function renderKpis() {
    const grid = document.getElementById("techStatsGrid");
    if (!grid) return;

    const summary = StudioState.pagesData?.summary || {};
    const total = summary.total ?? StudioState.pagesData?.total_pages ?? 0;
    const s2 = summary.status_2xx ?? 0;
    const s3 = summary.status_3xx ?? 0;
    const s4 = summary.status_4xx ?? 0;
    const s5 = summary.status_5xx ?? 0;

    const idxCount = summary.indexable ?? 0;
    const nonIdx = summary.non_indexable ?? 0;
    const idxPct = total > 0 ? Math.round((idxCount / total) * 100) : 0;

    const findings = StudioState.findingsData || {};
    const critCount = findings.critical_count ?? 0;
    const warnCount = findings.warning_count ?? 0;

    const redir = StudioState.redirectsData || {};
    const totalHops = redir.total_hops ?? 0;
    const chainsCount = redir.chains_count ?? 0;
    const loopsCount = redir.loops_count ?? 0;

    const lg = StudioState.linkGraphData || {};
    const orphans = (lg.orphan_pages || []).length;
    const depthVals = Object.values(lg.click_depths || {}).map(Number).filter((x) => !Number.isNaN(x));
    const avgDepth = depthVals.length ? (depthVals.reduce((a, b) => a + b, 0) / depthVals.length).toFixed(1) : "۰";

    const checks = StudioState.checks || {};
    const scrapyEng = checks.engines?.scrapy_seo || {};
    const pwEng = checks.engines?.playwright_renderer || {};
    const currentRun = (StudioState.runs || []).find((r) => r.run_id === StudioState.selectedRunId) || (StudioState.runs || [])[0];
    const runSec = currentRun?.summary?.execution_time_sec;

    grid.innerHTML = `
      <div class="stat-card cs-kpi-card">
        <div class="stat-label">کل صفحات خزش‌شده</div>
        <div class="stat-value cs-num">${fmtNum(total)}</div>
        <div class="cs-kpi-breakdown cs-num">
          <span class="cs-tone-success">2xx: ${fmtNum(s2)}</span>
          <span class="cs-tone-warning">3xx: ${fmtNum(s3)}</span>
          <span class="cs-tone-danger">4xx: ${fmtNum(s4)}</span>
          ${s5 > 0 ? `<span class="cs-tone-danger">5xx/Err: ${fmtNum(s5)}</span>` : ""}
        </div>
      </div>
      <div class="stat-card cs-kpi-card ${idxPct < 50 && total > 0 ? "amber" : "emerald"}">
        <div class="stat-label">نرخ ایندکس‌پذیری</div>
        <div class="stat-value cs-num"><bdi dir="ltr">${idxPct}%</bdi></div>
        <div class="stat-desc cs-num">${fmtNum(idxCount)} ایندکس‌پذیر · ${fmtNum(nonIdx)} غیرایندکس</div>
      </div>
      <div class="stat-card cs-kpi-card ${critCount > 0 ? "rose" : "emerald"}">
        <div class="stat-label">یافته‌های فنی و بحرانی</div>
        <div class="stat-value cs-num">${fmtNum(findings.total_findings ?? 0)}</div>
        <div class="stat-desc cs-num">${fmtNum(critCount)} بحرانی · ${fmtNum(warnCount)} هشدار</div>
      </div>
      <div class="stat-card cs-kpi-card ${chainsCount > 0 || loopsCount > 0 ? "amber" : ""}">
        <div class="stat-label">گام‌ها و زنجیره‌های ریدایرکت</div>
        <div class="stat-value cs-num">${fmtNum(totalHops)}</div>
        <div class="stat-desc cs-num">${fmtNum(chainsCount)} زنجیره چندگامی · ${fmtNum(loopsCount)} حلقه</div>
      </div>
      <div class="stat-card cs-kpi-card ${orphans > 10 ? "amber" : ""}">
        <div class="stat-label">گراف لینک داخلی</div>
        <div class="stat-value cs-num">${fmtNum(lg.total_internal_links ?? 0)}</div>
        <div class="stat-desc cs-num">${fmtNum(orphans)} صفحه یتیم · میانگین عمق <bdi dir="ltr">${esc(avgDepth)}</bdi></div>
      </div>
      <div class="stat-card cs-kpi-card emerald">
        <div class="stat-label">موتور اصلی خزش</div>
        <div class="stat-value cs-engine-title"><bdi dir="ltr">ScrapySeoEngine</bdi></div>
        <div class="stat-desc cs-num">نسخه <bdi dir="ltr">${esc(scrapyEng.version || "-")}</bdi> · JS: <bdi dir="ltr">${esc(pwEng.status || "-")}</bdi>${runSec ? ` · ${fmtNum(runSec)} ثانیه` : ""}</div>
      </div>
    `;
  }

  function renderPagesTab() {
    const tbody = document.getElementById("csPagesTableBody");
    const pagEl = document.getElementById("csPagesPagination");
    const countEl = document.getElementById("csPagesTotalBadge");
    if (!tbody) return;

    const data = StudioState.pagesData || {};
    const pages = data.pages || [];
    const total = data.total_pages || 0;

    if (countEl) countEl.textContent = `${fmtNum(total)} صفحه منطبق`;

    if (pages.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="cs-empty-cell">صفحه‌ای با این فیلترها در این خزش ثبت نشده است.</td></tr>`;
      if (pagEl) pagEl.innerHTML = "";
      return;
    }

    tbody.innerHTML = pages
      .map((p, idx) => {
        const sd = p.structured_data || {};
        const decUrl = decodeUrlDisplay(p.url);
        const title = p.title || "(بدون عنوان)";
        const h1Text = Array.isArray(p.h1) && p.h1.length > 0 ? p.h1[0] : "—";
        const idxStatus = sd.indexability || "Indexable";
        const isIdx = idxStatus === "Indexable";
        const depth = sd.crawl_depth ?? 0;
        const inlinks = sd.inlinks_count ?? 0;
        const issues = Array.isArray(p.issues) ? p.issues : [];
        const selected = StudioState.inspectorUrl === p.url;
        const ttfb = p.response_time_ms ? `${Math.round(p.response_time_ms)}ms` : "—";

        return `
          <tr class="cs-clickable-row ${selected ? "is-selected" : ""}" data-url="${esc(p.url)}">
            <td class="cs-url-cell">
              <div class="cs-url-main"><bdi dir="ltr">${esc(decUrl)}</bdi></div>
              <div class="cs-url-sub">
                <span>عمق <span class="cs-num">${fmtNum(depth)}</span></span>
                <span>لینک ورودی <span class="cs-num">${fmtNum(inlinks)}</span></span>
                <span><bdi dir="ltr">${esc(ttfb)}</bdi></span>
              </div>
            </td>
            <td class="cs-num">${statusBadge(p.status_code)}</td>
            <td>
              <span class="cs-pill cs-tone-${isIdx ? "success" : "warning"}">${isIdx ? "ایندکس‌پذیر" : esc(idxStatus)}</span>
            </td>
            <td class="cs-title-cell">
              <div class="cs-ellipsis" title="${esc(title)}">${esc(title)}</div>
              <div class="cs-meta-sub cs-num">${fmtNum(sd.title_length || title.length)} کاراکتر</div>
            </td>
            <td class="cs-h1-cell"><div class="cs-ellipsis" title="${esc(h1Text)}">${esc(h1Text)}</div></td>
            <td class="cs-num">${fmtNum(sd.word_count || 0)}</td>
            <td class="cs-num">
              ${issues.length > 0 ? `<span class="cs-pill cs-tone-danger">${fmtNum(issues.length)} خطا</span>` : `<span class="cs-pill cs-tone-success">سالم</span>`}
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr.cs-clickable-row").forEach((tr) => {
      tr.addEventListener("click", () => {
        const u = tr.dataset.url;
        if (u) openInspector(u);
      });
    });

    if (pagEl) {
      const start = StudioState.pagesOffset + 1;
      const end = Math.min(StudioState.pagesOffset + pages.length, total);
      const hasPrev = StudioState.pagesOffset > 0;
      const hasNext = StudioState.pagesOffset + pages.length < total;
      pagEl.innerHTML = `
        <span class="cs-pag-info cs-num">نمایش ${fmtNum(start)} تا ${fmtNum(end)} از ${fmtNum(total)}</span>
        <div class="cs-pag-btns">
          <button type="button" id="csBtnPrevPage" class="btn btn-secondary btn-sm" ${hasPrev ? "" : "disabled"}>صفحه قبل</button>
          <button type="button" id="csBtnNextPage" class="btn btn-secondary btn-sm" ${hasNext ? "" : "disabled"}>صفحه بعد</button>
        </div>
      `;
      const prevBtn = document.getElementById("csBtnPrevPage");
      const nextBtn = document.getElementById("csBtnNextPage");
      if (prevBtn) {
        prevBtn.addEventListener("click", async () => {
          StudioState.pagesOffset = Math.max(0, StudioState.pagesOffset - StudioState.pagesLimit);
          await fetchPages();
        });
      }
      if (nextBtn) {
        nextBtn.addEventListener("click", async () => {
          StudioState.pagesOffset += StudioState.pagesLimit;
          await fetchPages();
        });
      }
    }
  }

  function openInspector(url) {
    const drawer = document.getElementById("csPageInspector");
    const body = document.getElementById("csInspectorBody");
    if (!drawer || !body) return;
    const page = (StudioState.pagesData?.pages || []).find((p) => p.url === url);
    if (!page) return;

    StudioState.inspectorUrl = url;
    renderPagesTab();

    const sd = page.structured_data || {};
    const h1List = Array.isArray(page.h1) ? page.h1 : [];
    const h2List = Array.isArray(page.h2) ? page.h2 : [];
    const schemas = Array.isArray(sd.schema_types) ? sd.schema_types : [];
    const issues = Array.isArray(page.issues) ? page.issues : [];

    body.innerHTML = `
      <div class="cs-insp-header-url">
        <div class="cs-insp-badges">
          ${statusBadge(page.status_code)}
          <span class="cs-pill cs-tone-${sd.indexability === "Indexable" ? "success" : "warning"}">${esc(sd.indexability || "Indexable")}</span>
          ${sd.js_rendered ? '<span class="cs-pill cs-tone-info">JS Rendered</span>' : ""}
          ${sd.in_sitemap ? '<span class="cs-pill cs-tone-success">در سایت‌مپ</span>' : '<span class="cs-pill cs-tone-neutral">خارج از سایت‌مپ</span>'}
        </div>
        <a href="${esc(page.url)}" target="_blank" rel="noopener noreferrer" class="cs-insp-link">
          <bdi dir="ltr">${esc(decodeUrlDisplay(page.url))}</bdi>
          ${svgIcon("external")}
        </a>
        ${page.redirect_url ? `<div class="cs-insp-redir">مقصد ریدایرکت: <bdi dir="ltr">${esc(decodeUrlDisplay(page.redirect_url))}</bdi></div>` : ""}
      </div>

      <div class="cs-insp-metrics cs-num">
        <div class="cs-insp-metric"><span>عمق خزش</span><strong>${fmtNum(sd.crawl_depth ?? 0)}</strong></div>
        <div class="cs-insp-metric"><span>لینک ورودی</span><strong>${fmtNum(sd.inlinks_count ?? 0)}</strong></div>
        <div class="cs-insp-metric"><span>لینک خروجی</span><strong>${fmtNum(sd.outlinks_count ?? 0)}</strong></div>
        <div class="cs-insp-metric"><span>تعداد کلمه</span><strong>${fmtNum(sd.word_count ?? 0)}</strong></div>
        <div class="cs-insp-metric"><span>زمان پاسخ</span><strong><bdi dir="ltr">${page.response_time_ms ? `${Math.round(page.response_time_ms)}ms` : "-"}</bdi></strong></div>
        <div class="cs-insp-metric"><span>تصویر بدون Alt</span><strong>${fmtNum(sd.images_missing_alt ?? 0)}</strong></div>
      </div>

      <div class="cs-insp-section">
        <h4>تگ‌های متا و کانونیکال</h4>
        <div class="cs-insp-kv">
          <div><label>SEO Title (${fmtNum(sd.title_length || (page.title || "").length)} کاراکتر)</label><p>${esc(page.title || "ثبت نشده")}</p></div>
          <div><label>Meta Description (${fmtNum(sd.meta_desc_length || (page.meta_description || "").length)} کاراکتر)</label><p>${esc(page.meta_description || "ثبت نشده")}</p></div>
          <div><label>Canonical</label><p><bdi dir="ltr">${esc(decodeUrlDisplay(page.canonical || "ثبت نشده"))}</bdi></p></div>
          <div><label>Robots Directive</label><p><bdi dir="ltr">${esc(page.robots_directive || sd.meta_robots || "index, follow (پیش‌فرض)")}</bdi></p></div>
        </div>
      </div>

      <div class="cs-insp-section">
        <h4>ساختار هدینگ و اسکیما</h4>
        <div class="cs-insp-kv">
          <div><label>H1 (${fmtNum(h1List.length)})</label><p>${h1List.length ? h1List.map((x) => esc(x)).join(" | ") : "ندارد"}</p></div>
          <div><label>H2 (${fmtNum(h2List.length)})</label><p>${h2List.length ? h2List.slice(0, 6).map((x) => esc(x)).join(" · ") : "ندارد"}</p></div>
          <div><label>Schema Types</label><p>${schemas.length ? schemas.map((s) => `<span class="cs-pill cs-tone-info"><bdi dir="ltr">${esc(s)}</bdi></span>`).join(" ") : "یافت نشد"}</p></div>
        </div>
      </div>

      <div class="cs-insp-section">
        <h4>مسائل فنی صفحه (${fmtNum(issues.length)})</h4>
        ${
          issues.length === 0
            ? '<p class="cs-muted-note">هیچ خطای فنی برای این URL ثبت نشده است.</p>'
            : `<ul class="cs-insp-issue-list">${issues
                .map(
                  (it) => `
                  <li class="cs-insp-issue-item">
                    <div class="cs-insp-issue-head">${severityBadge(it.severity)} <span>${esc(it.issue_type || it.issue_id || "")}</span></div>
                    <p>${esc(it.issue_summary || "")}</p>
                    ${it.suggested_action ? `<div class="cs-insp-issue-act">${esc(it.suggested_action)}</div>` : ""}
                  </li>`
                )
                .join("")}</ul>`
        }
      </div>
    `;

    drawer.hidden = false;
    requestAnimationFrame(() => drawer.classList.add("is-open"));
  }

  function closeInspector() {
    const drawer = document.getElementById("csPageInspector");
    if (!drawer) return;
    drawer.classList.remove("is-open");
    drawer.hidden = true;
    StudioState.inspectorUrl = null;
    renderPagesTab();
  }

  function renderFindingsTab() {
    const tbody = document.getElementById("techFindingsTableBody");
    if (!tbody) return;
    const rawFindings = StudioState.findingsData?.findings || [];
    const sev = StudioState.findingsSeverity;
    const q = (StudioState.findingsSearch || "").trim().toLowerCase();

    const filtered = rawFindings.filter((f) => {
      const fSev = String(f.severity || "INFO").toUpperCase();
      if (sev === "CRITICAL" && !["CRITICAL", "HIGH"].includes(fSev)) return false;
      if (sev === "WARNING" && !["WARNING", "MEDIUM"].includes(fSev)) return false;
      if (sev === "INFO" && ["CRITICAL", "HIGH", "WARNING", "MEDIUM"].includes(fSev)) return false;
      if (q) {
        const hay = `${decodeUrlDisplay(f.url)} ${f.issue_type || ""} ${f.issue_summary || ""} ${f.suggested_action || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="cs-empty-cell">یافته فنی مطابق فیلتر انتخابی ثبت نشده است.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .slice(0, 300)
      .map(
        (f) => `
        <tr>
          <td class="cs-url-cell">
            <a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer" class="cs-table-link"><bdi dir="ltr">${esc(decodeUrlDisplay(f.url))}</bdi></a>
          </td>
          <td class="cs-num">${statusBadge(f.status_code || 0)}</td>
          <td>
            <div class="cs-finding-title">${esc(f.issue_summary || f.issue_type || "-")}</div>
            <div class="cs-meta-sub"><bdi dir="ltr">${esc(f.issue_type || f.issue_id || "")}</bdi></div>
          </td>
          <td>${severityBadge(f.severity)}</td>
          <td class="cs-action-cell">${esc(f.suggested_action || "بررسی دستی توسط متخصص سئو")}</td>
        </tr>
      `
      )
      .join("");
  }

  function renderRedirectsTab() {
    const container = document.getElementById("csRedirectsContent");
    if (!container) return;
    const data = StudioState.redirectsData || {};
    const chains = data.chains || [];
    const hops = data.hops || [];

    const filteredChains = chains.filter((c) => {
      if (StudioState.redirectsFilter === "chains_only") return c.is_chain || c.is_loop;
      if (StudioState.redirectsFilter === "loops_only") return c.is_loop;
      return true;
    });

    const chainCardsHtml =
      filteredChains.length === 0
        ? `<div class="cs-empty-panel">هیچ زنجیره یا هاپ ریدایرکتی در این فیلتر ثبت نشده است.</div>`
        : filteredChains
            .slice(0, 80)
            .map((c) => {
              const stepHtml = (c.hops || [])
                .map(
                  (h, idx) => `
                  <div class="cs-hop-step">
                    <span class="cs-hop-idx cs-num">گام ${fmtNum(h.hop_index || idx + 1)}</span>
                    ${statusBadge(h.status_code)}
                    <span class="cs-hop-url"><bdi dir="ltr">${esc(decodeUrlDisplay(h.from_url))}</bdi></span>
                    <span class="cs-hop-arrow" aria-hidden="true">→</span>
                    <span class="cs-hop-url"><bdi dir="ltr">${esc(decodeUrlDisplay(h.to_url))}</bdi></span>
                    ${h.response_time_ms ? `<span class="cs-meta-sub cs-num"><bdi dir="ltr">${Math.round(h.response_time_ms)}ms</bdi></span>` : ""}
                  </div>`
                )
                .join("");

              return `
                <div class="cs-chain-card ${c.is_loop ? "is-loop" : c.is_chain ? "is-chain" : ""}">
                  <div class="cs-chain-head">
                    <div class="cs-chain-title">
                      ${statusBadge(c.first_status)}
                      <bdi dir="ltr">${esc(decodeUrlDisplay(c.initial_url))}</bdi>
                    </div>
                    <div class="cs-chain-meta">
                      ${c.is_loop ? '<span class="cs-pill cs-tone-danger">حلقه ریدایرکت</span>' : ""}
                      ${c.is_chain ? `<span class="cs-pill cs-tone-warning cs-num">${fmtNum(c.hops_count)} گام</span>` : `<span class="cs-pill cs-tone-neutral cs-num">تک‌گام</span>`}
                    </div>
                  </div>
                  <div class="cs-hop-list">${stepHtml}</div>
                </div>
              `;
            })
            .join("");

    container.innerHTML = `
      <div class="cs-subbar">
        <div class="cs-chip-group">
          <button type="button" class="cs-chip-btn ${StudioState.redirectsFilter === "all" ? "active" : ""}" data-rfilter="all">همه ریدایرکت‌ها (${fmtNum(chains.length)})</button>
          <button type="button" class="cs-chip-btn ${StudioState.redirectsFilter === "chains_only" ? "active" : ""}" data-rfilter="chains_only">زنجیره‌های چندگامی (${fmtNum(data.chains_count || 0)})</button>
          <button type="button" class="cs-chip-btn ${StudioState.redirectsFilter === "loops_only" ? "active" : ""}" data-rfilter="loops_only">حلقه‌ها (${fmtNum(data.loops_count || 0)})</button>
        </div>
        <span class="cs-meta-sub cs-num">مجموع گام‌های ثبت‌شده: ${fmtNum(hops.length)}</span>
      </div>
      <div class="cs-chains-grid">${chainCardsHtml}</div>
    `;

    container.querySelectorAll("[data-rfilter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        StudioState.redirectsFilter = btn.dataset.rfilter;
        renderRedirectsTab();
      });
    });
  }

  function renderLinkGraphTab() {
    const container = document.getElementById("csLinkGraphContent");
    if (!container) return;
    const lg = StudioState.linkGraphData || {};
    const hubs = lg.top_hubs || [];
    const orphans = lg.orphan_pages || [];
    const depths = Object.values(lg.click_depths || {});

    const maxPr = hubs.reduce((m, h) => Math.max(m, Number(h.pagerank || 0)), 0.0001);
    const depthBuckets = {};
    depths.forEach((d) => {
      const k = String(d);
      depthBuckets[k] = (depthBuckets[k] || 0) + 1;
    });
    const maxDepthBucket = Math.max(1, ...Object.values(depthBuckets));

    const hubsRows =
      hubs.length === 0
        ? `<tr><td colspan="4" class="cs-empty-cell">داده PageRank برای این خزش موجود نیست.</td></tr>`
        : hubs
            .slice(0, 25)
            .map((h) => {
              const pr = Number(h.pagerank || 0);
              const pct = Math.min(100, Math.round((pr / maxPr) * 100));
              return `
                <tr>
                  <td class="cs-url-cell"><a href="${esc(h.url)}" target="_blank" rel="noopener noreferrer" class="cs-table-link"><bdi dir="ltr">${esc(decodeUrlDisplay(h.url))}</bdi></a></td>
                  <td class="cs-pr-cell">
                    <div class="cs-pr-wrap">
                      <span class="cs-num"><bdi dir="ltr">${pr.toFixed(5)}</bdi></span>
                      <div class="cs-progress"><div class="cs-progress-fill" style="width:${pct}%"></div></div>
                    </div>
                  </td>
                  <td class="cs-num">${fmtNum(h.in_links || 0)}</td>
                  <td class="cs-num">${fmtNum(h.out_links || 0)}</td>
                </tr>
              `;
            })
            .join("");

    const depthBarsHtml = Object.keys(depthBuckets)
      .sort((a, b) => Number(a) - Number(b))
      .map((k) => {
        const cnt = depthBuckets[k];
        const w = Math.round((cnt / maxDepthBucket) * 100);
        return `
          <div class="cs-depth-row">
            <span class="cs-depth-label cs-num">عمق ${fmtNum(k)}</span>
            <div class="cs-progress cs-depth-bar"><div class="cs-progress-fill" style="width:${w}%"></div></div>
            <span class="cs-depth-val cs-num">${fmtNum(cnt)} صفحه</span>
          </div>
        `;
      })
      .join("");

    container.innerHTML = `
      <div class="cs-graph-grid">
        <div class="cs-subpanel cs-graph-main">
          <div class="cs-subpanel-head">
            <h4>صفحات مرجع با بیشترین امتیاز PageRank داخلی</h4>
            <span class="cs-meta-sub cs-num">کل یال‌های داخلی: ${fmtNum(lg.total_internal_links || 0)}</span>
          </div>
          <div class="table-responsive" style="max-height:460px; overflow-y:auto;">
            <table class="data-table">
              <thead>
                <tr>
                  <th>صفحه مقصد</th>
                  <th>امتیاز PageRank</th>
                  <th>لینک ورودی</th>
                  <th>لینک خروجی</th>
                </tr>
              </thead>
              <tbody>${hubsRows}</tbody>
            </table>
          </div>
        </div>
        <div class="cs-graph-side">
          <div class="cs-subpanel">
            <div class="cs-subpanel-head"><h4>توزیع عمق کلیک از صفحه اصلی</h4></div>
            <div class="cs-depth-list">${depthBarsHtml || '<p class="cs-muted-note">داده عمق ثبت نشده است.</p>'}</div>
          </div>
          <div class="cs-subpanel">
            <div class="cs-subpanel-head">
              <h4>صفحات یتیم (Orphan Pages)</h4>
              <span class="cs-pill cs-tone-${orphans.length > 0 ? "warning" : "success"} cs-num">${fmtNum(orphans.length)} مورد</span>
            </div>
            <div class="cs-orphan-list">
              ${
                orphans.length === 0
                  ? '<p class="cs-muted-note">تمام صفحات خزش‌شده دارای لینک داخلی هستند.</p>'
                  : orphans
                      .slice(0, 40)
                      .map((u) => `<div class="cs-orphan-item"><bdi dir="ltr">${esc(decodeUrlDisplay(u))}</bdi></div>`)
                      .join("")
              }
            </div>
          </div>
        </div>
      </div>
    `;
  }

  async function loadDiffComparison() {
    const oldSel = document.getElementById("csDiffOldRun");
    const newSel = document.getElementById("csDiffNewRun");
    const outEl = document.getElementById("csDiffResult");
    if (!outEl) return;

    const runs = StudioState.runs || [];
    if (runs.length < 2) {
      outEl.innerHTML = `<div class="cs-empty-panel">برای مقایسه تاریخی حداقل به ۲ اجرای خزش در تاریخچه نیاز است. پس از اجرای بعدی می‌توانید تغییرات بین دو خزش را مقایسه کنید.</div>`;
      return;
    }

    const oldId = oldSel?.value || runs[1].run_id;
    const newId = newSel?.value || runs[0].run_id;
    if (oldId === newId) {
      outEl.innerHTML = `<div class="cs-empty-panel">دو اجرای متفاوت را برای مقایسه انتخاب کنید.</div>`;
      return;
    }

    outEl.innerHTML = `<div class="cs-empty-panel">در حال محاسبه تفاوت دو خزش...</div>`;
    try {
      const diff = await apiGet(`/crawl-diff?old_run_id=${encodeURIComponent(oldId)}&new_run_id=${encodeURIComponent(newId)}`);
      StudioState.diffData = diff;
      const sum = diff.summary || {};
      const statusChanges = diff.status_changes || [];
      const issuesDelta = Object.entries(diff.issues_delta || {});

      outEl.innerHTML = `
        <div class="cs-diff-kpis cs-num">
          <div class="cs-diff-kpi"><span>آدرس جدید افزوده‌شده</span><strong>${fmtNum(sum.added_count ?? 0)}</strong></div>
          <div class="cs-diff-kpi"><span>آدرس حذف‌شده</span><strong>${fmtNum(sum.removed_count ?? 0)}</strong></div>
          <div class="cs-diff-kpi"><span>تغییر کد HTTP</span><strong>${fmtNum(sum.status_changes_count ?? 0)}</strong></div>
          <div class="cs-diff-kpi"><span>تغییر Title / H1</span><strong>${fmtNum((sum.title_changes_count || 0) + (sum.h1_changes_count || 0))}</strong></div>
          <div class="cs-diff-kpi"><span>تغییر ایندکس‌پذیری</span><strong>${fmtNum(sum.indexability_changes_count ?? 0)}</strong></div>
        </div>
        <div class="cs-diff-cols">
          <div class="cs-subpanel">
            <div class="cs-subpanel-head"><h4>تغییرات وضعیت HTTP (${fmtNum(statusChanges.length)})</h4></div>
            <div class="table-responsive" style="max-height:360px; overflow-y:auto;">
              <table class="data-table">
                <thead><tr><th>آدرس</th><th>قبلی</th><th>جدید</th></tr></thead>
                <tbody>
                  ${
                    statusChanges.length === 0
                      ? `<tr><td colspan="3" class="cs-empty-cell">تغییر وضعیت HTTP بین دو خزش ثبت نشد.</td></tr>`
                      : statusChanges
                          .slice(0, 60)
                          .map(
                            (sc) => `
                            <tr>
                              <td class="cs-url-cell"><bdi dir="ltr">${esc(decodeUrlDisplay(sc.url))}</bdi></td>
                              <td class="cs-num">${statusBadge(sc.old ?? sc.old_status)}</td>
                              <td class="cs-num">${statusBadge(sc.new ?? sc.new_status)}</td>
                            </tr>`
                          )
                          .join("")
                  }
                </tbody>
              </table>
            </div>
          </div>
          <div class="cs-subpanel">
            <div class="cs-subpanel-head"><h4>تغییر تعداد خطاهای فنی</h4></div>
            <div class="table-responsive" style="max-height:360px; overflow-y:auto;">
              <table class="data-table">
                <thead><tr><th>نوع خطا</th><th>خزش قبل</th><th>خزش جدید</th><th>تغییر</th></tr></thead>
                <tbody>
                  ${
                    issuesDelta.length === 0
                      ? `<tr><td colspan="4" class="cs-empty-cell">تغییری در تعداد خطاها رخ نداده است.</td></tr>`
                      : issuesDelta
                          .map(([code, vals]) => {
                            const delta = Number(vals.delta || 0);
                            const tone = delta > 0 ? "danger" : delta < 0 ? "success" : "neutral";
                            return `
                              <tr>
                                <td><bdi dir="ltr">${esc(code)}</bdi></td>
                                <td class="cs-num">${fmtNum(vals.old)}</td>
                                <td class="cs-num">${fmtNum(vals.new)}</td>
                                <td class="cs-num"><span class="cs-pill cs-tone-${tone}"><bdi dir="ltr">${delta > 0 ? `+${delta}` : delta}</bdi></span></td>
                              </tr>`;
                          })
                          .join("")
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    } catch (err) {
      outEl.innerHTML = `<div class="cs-empty-panel cs-tone-danger">خطا در دریافت مقایسه خزش: ${esc(err.message)}</div>`;
    }
  }

  function renderEnginesStrip() {
    const container = document.getElementById("techEnginesContent");
    if (!container) return;
    const checks = StudioState.checks || {};
    const eng = checks.engines || {};
    const pw = eng.playwright_renderer || {};

    const cards = [
      {
        title: eng.scrapy_seo?.name || "SerpTect Scrapy Engine",
        status: eng.scrapy_seo?.status || "OPERATIONAL",
        role: "موتور اصلی و پیش‌فرض سیستم",
        detail: `Scrapy ${eng.scrapy_seo?.version || "-"} · lxml + extruct + Protego · JS (Playwright): ${pw.status || "-"}`,
        primary: true,
      },
      {
        title: eng.siteone_crawler?.name || "SiteOne Crawler (Rust CLI)",
        status: eng.siteone_crawler?.status || "NOT_INSTALLED",
        role: "موتور مکمل سرعت، کش و هدرهای امنیتی",
        detail: `نسخه: ${eng.siteone_crawler?.version || "نصب نشده"} · مرورگر CDP: ${eng.siteone_browser?.browser_supported ? "فعال" : "غیرفعال"}`,
        primary: false,
      },
      {
        title: eng.native_crawler?.name || "Native SafeLiveCrawler",
        status: "OPERATIONAL",
        role: "موتور پشتیبان داخلی و تست ایزوله",
        detail: "محافظت SSRF · رعایت robots.txt · کنترل نرخ درخواست",
        primary: false,
      },
      {
        title: eng.screaming_frog?.name || "Screaming Frog (MCP)",
        status: eng.screaming_frog?.status || "OFFLINE",
        role: "مرجع مقایسه‌ای اختیاری (خارجی)",
        detail: `آدرس سرویس: ${eng.screaming_frog?.mcp_url || "http://127.0.0.1:11435/mcp"}`,
        primary: false,
      },
    ];

    container.innerHTML = `
      <div class="cs-engines-grid">
        ${cards
          .map(
            (c) => `
            <div class="cs-engine-card ${c.primary ? "is-primary" : ""}">
              <div class="cs-engine-head">
                <div class="cs-engine-title">${svgIcon(c.primary ? "cpu" : "globe")} <span><bdi dir="ltr">${esc(c.title)}</bdi></span></div>
                <span class="cs-pill cs-tone-${c.status === "OPERATIONAL" ? "success" : "neutral"}"><bdi dir="ltr">${esc(c.status)}</bdi></span>
              </div>
              <div class="cs-engine-role">${esc(c.role)}</div>
              <div class="cs-engine-detail"><bdi dir="auto">${esc(c.detail)}</bdi></div>
            </div>`
          )
          .join("")}
      </div>
    `;
  }

  async function fetchPages() {
    const f = StudioState.pagesFilters;
    const params = new URLSearchParams({
      limit: String(StudioState.pagesLimit),
      offset: String(StudioState.pagesOffset),
      status_group: f.status_group,
      indexability: f.indexability,
      issue: f.issue,
    });
    if (StudioState.selectedRunId) params.set("run_id", StudioState.selectedRunId);
    if (f.search.trim()) params.set("search", f.search.trim());
    StudioState.pagesData = await apiGet(`/pages?${params.toString()}`);
    renderKpis();
    renderPagesTab();
  }

  async function refreshRunArtifacts() {
    const runParam = StudioState.selectedRunId ? `run_id=${encodeURIComponent(StudioState.selectedRunId)}` : "";
    const [pagesRes, findingsRes, redirectsRes, lgRes] = await Promise.all([
      apiGet(
        `/pages?limit=${StudioState.pagesLimit}&offset=${StudioState.pagesOffset}&status_group=${encodeURIComponent(StudioState.pagesFilters.status_group)}&indexability=${encodeURIComponent(StudioState.pagesFilters.indexability)}&issue=${encodeURIComponent(StudioState.pagesFilters.issue)}${StudioState.pagesFilters.search ? `&search=${encodeURIComponent(StudioState.pagesFilters.search)}` : ""}${runParam ? `&${runParam}` : ""}`
      ),
      apiGet(`/findings${runParam ? `?${runParam}` : ""}`),
      apiGet(`/redirects${runParam ? `?${runParam}` : ""}`),
      apiGet(`/link-graph${runParam ? `?${runParam}` : ""}`),
    ]);
    StudioState.pagesData = pagesRes;
    StudioState.findingsData = findingsRes;
    StudioState.redirectsData = redirectsRes;
    StudioState.linkGraphData = lgRes;

    renderKpis();
    renderActiveSubTab();
  }

  function renderActiveSubTab() {
    document.querySelectorAll(".cs-subtab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.cstab === StudioState.activeSubTab);
    });
    ["pages", "findings", "redirects", "link_graph", "history_diff"].forEach((t) => {
      const panel = document.getElementById(`csTab-${t}`);
      if (panel) panel.style.display = t === StudioState.activeSubTab ? "block" : "none";
    });

    if (StudioState.activeSubTab === "pages") renderPagesTab();
    else if (StudioState.activeSubTab === "findings") renderFindingsTab();
    else if (StudioState.activeSubTab === "redirects") renderRedirectsTab();
    else if (StudioState.activeSubTab === "link_graph") renderLinkGraphTab();
    else if (StudioState.activeSubTab === "history_diff") loadDiffComparison();
  }

  function bindEventsOnce() {
    const root = document.getElementById("auditSub-technical");
    if (!root || root.dataset.csBound === "true") return;
    root.dataset.csBound = "true";

    root.querySelectorAll(".cs-subtab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        StudioState.activeSubTab = btn.dataset.cstab || "pages";
        renderActiveSubTab();
      });
    });

    const runSel = document.getElementById("selectCrawlRunId");
    if (runSel) {
      runSel.addEventListener("change", async () => {
        await selectRun(runSel.value);
      });
    }

    const pSearch = document.getElementById("csPagesSearchInput");
    const pStatus = document.getElementById("csPagesStatusFilter");
    const pIdx = document.getElementById("csPagesIdxFilter");
    const pIssue = document.getElementById("csPagesIssueFilter");
    let searchDebounce = null;
    if (pSearch) {
      pSearch.addEventListener("input", () => {
        clearTimeout(searchDebounce);
        searchDebounce = setTimeout(async () => {
          StudioState.pagesFilters.search = pSearch.value;
          StudioState.pagesOffset = 0;
          await fetchPages();
        }, 250);
      });
    }
    [
      [pStatus, "status_group"],
      [pIdx, "indexability"],
      [pIssue, "issue"],
    ].forEach(([el, key]) => {
      if (el) {
        el.addEventListener("change", async () => {
          StudioState.pagesFilters[key] = el.value;
          StudioState.pagesOffset = 0;
          await fetchPages();
        });
      }
    });

    const fSev = document.getElementById("csFindingsSevFilter");
    const fSearch = document.getElementById("csFindingsSearchInput");
    if (fSev) {
      fSev.addEventListener("change", () => {
        StudioState.findingsSeverity = fSev.value;
        renderFindingsTab();
      });
    }
    if (fSearch) {
      fSearch.addEventListener("input", () => {
        StudioState.findingsSearch = fSearch.value;
        renderFindingsTab();
      });
    }

    const diffBtn = document.getElementById("csBtnCompareDiff");
    if (diffBtn) diffBtn.addEventListener("click", loadDiffComparison);

    const closeInspBtn = document.getElementById("csBtnCloseInspector");
    if (closeInspBtn) closeInspBtn.addEventListener("click", closeInspector);

    const btnRun = document.getElementById("btnRunCrawl");
    if (btnRun) btnRun.addEventListener("click", triggerCrawl);

    const btnCancel = document.getElementById("btnCancelCrawl");
    if (btnCancel) {
      btnCancel.addEventListener("click", async () => {
        const rid = btnCancel.dataset.runId;
        if (!rid) return;
        try {
          await apiPost(`/crawl/${encodeURIComponent(rid)}/cancel`);
          toast("درخواست توقف خزش ارسال شد.", "success");
          await load();
        } catch (err) {
          toast(`خطا در توقف خزش: ${err.message}`, "error");
        }
      });
    }

    const btnResume = document.getElementById("btnResumeCrawl");
    if (btnResume) {
      btnResume.addEventListener("click", async () => {
        const rid = btnResume.dataset.runId;
        if (!rid) return;
        try {
          await apiPost(`/crawl/${encodeURIComponent(rid)}/resume`);
          toast("ادامه خزش متوقف‌شده آغاز شد.", "success");
          await load();
        } catch (err) {
          toast(`خطا در ادامه خزش: ${err.message}`, "error");
        }
      });
    }
  }

  async function triggerCrawl() {
    const btnRun = document.getElementById("btnRunCrawl");
    const alertEl = document.getElementById("crawlProgressAlert");
    const engine = document.getElementById("selectCrawlEngine")?.value || "scrapy_seo";
    const jsRender = document.getElementById("selectJsRender")?.value || "auto";
    const maxUrls = parseInt(document.getElementById("selectCrawlMaxUrls")?.value || "50", 10);
    const mockMode = Boolean(document.getElementById("checkCrawlMockMode")?.checked);

    if (btnRun) {
      btnRun.disabled = true;
      btnRun.innerHTML = `${svgIcon("sync")} <span>در حال اجرای خزش...</span>`;
    }
    if (alertEl) {
      alertEl.hidden = false;
      alertEl.style.display = "flex";
      alertEl.className = "cs-alert cs-tone-info";
      alertEl.innerHTML = `${svgIcon("sync")} <span>خزش فنی در حال اجراست — موتور <bdi dir="ltr">${esc(engine)}</bdi> | JS: <bdi dir="ltr">${esc(jsRender)}</bdi> | سقف: ${maxUrls === 0 ? "کل سایت" : fmtNum(maxUrls)} صفحه</span>`;
    }

    try {
      const postData = await apiPost("/crawl", {
        engine,
        js_render: jsRender,
        max_urls: maxUrls,
        mock_mode: mockMode,
      });

      if (alertEl) {
        alertEl.className = "cs-alert cs-tone-success";
        alertEl.innerHTML = `${svgIcon("check")} <span>خزش با موفقیت تکمیل شد: ${fmtNum(postData.urls_crawled_count)} صفحه، ${fmtNum(postData.findings_count)} یافته و همگام‌سازی خودکار تگ‌ها/سایت‌مپ انجام شد.</span>`;
      }

      StudioState.selectedRunId = postData.run_id || null;
      StudioState.pagesOffset = 0;
      await load();
      if (typeof window.loadTechTagUrls === "function") {
        window.loadTechTagUrls();
      }
      if (typeof window.loadUrlManagerView === "function" && window.State?.activeTab === "url_manager") {
        window.loadUrlManagerView();
      }
    } catch (err) {
      if (alertEl) {
        alertEl.className = "cs-alert cs-tone-danger";
        alertEl.innerHTML = `${svgIcon("alert")} <span>خطا در اجرای خزش: ${esc(err.message)}</span>`;
      }
      toast(`خطا در اجرای خزش: ${err.message}`, "error");
    } finally {
      if (btnRun) {
        btnRun.disabled = false;
        btnRun.innerHTML = `${svgIcon("play")} <span>اجرای خزش فنی</span>`;
      }
    }
  }

  async function syncAll() {
    const btn = document.getElementById("btnSyncAllLive");
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `${svgIcon("sync")} <span>در حال همگام‌سازی...</span>`;
    }
    try {
      const res = await apiPost("/sync-all");
      const rep = res.sync_report || {};
      const chg = rep.tags_sync?.changed_count ?? 0;
      const smUrls = rep.sitemap_sync?.total_urls ?? 0;
      toast(`همگام‌سازی کامل انجام شد (${fmtNum(smUrls)} آدرس سایت‌مپ، ${fmtNum(chg)} تغییر وضعیت تگ).`, "success");
      await load();
      if (typeof window.loadTechTagUrls === "function") {
        window.loadTechTagUrls();
      }
      if (typeof window.loadUrlManagerView === "function" && window.State?.activeTab === "url_manager") {
        window.loadUrlManagerView();
      }
    } catch (err) {
      toast(`خطا در همگام‌سازی زنده: ${err.message}`, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function selectRun(runId) {
    StudioState.selectedRunId = runId || null;
    StudioState.pagesOffset = 0;
    StudioState.inspectorUrl = null;
    renderRunSelector();
    await refreshRunArtifacts();
  }

  async function refreshFreshness() {
    StudioState.freshness = await apiGet("/freshness");
    renderFreshnessStrip();
  }

  async function load() {
    bindEventsOnce();
    if (StudioState.isLoading) return;
    StudioState.isLoading = true;
    try {
      const [freshness, runsRes, statusRes, checksRes] = await Promise.all([
        apiGet("/freshness"),
        apiGet("/crawl-runs?limit=20"),
        apiGet("/crawl-status"),
        apiGet("/checks"),
      ]);
      StudioState.freshness = freshness;
      StudioState.runs = runsRes.runs || [];
      StudioState.crawlStatus = statusRes;
      StudioState.checks = checksRes;

      if (!StudioState.selectedRunId || !StudioState.runs.some((r) => r.run_id === StudioState.selectedRunId)) {
        StudioState.selectedRunId = StudioState.runs[0]?.run_id || null;
      }

      renderFreshnessStrip();
      renderRunSelector();
      renderEnginesStrip();
      await refreshRunArtifacts();
    } catch (err) {
      console.error("CrawlStudio load error:", err);
      const tbody = document.getElementById("csPagesTableBody");
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="7" class="cs-empty-cell cs-tone-danger">خطا در بارگذاری استودیو خزش: ${esc(err.message)}</td></tr>`;
      }
    } finally {
      StudioState.isLoading = false;
    }
  }

  window.CrawlStudio = {
    load,
    refreshFreshness,
    syncAll,
    selectRun,
    openInspector,
    closeInspector,
  };
})();
