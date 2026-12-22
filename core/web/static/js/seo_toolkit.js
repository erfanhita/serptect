/**
 * SerpTect — Bilingual SEO Toolkit UI Controller
 * Wires Keywords CSV Import, Backlink Spam Audit / Disavow Builder,
 * Speed & CWV Readiness Audit, Scheduled Regression Monitor, and
 * Overview "Run First Crawl" shortcut.
 */
(function () {
  "use strict";

  function tx(en, fa) {
    if (window.SerpTectI18n && typeof window.SerpTectI18n.tx === "function") {
      return window.SerpTectI18n.tx(en, fa);
    }
    return en;
  }

  function esc(str) {
    if (typeof window.escapeHtml === "function") return window.escapeHtml(str);
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function activeTenant() {
    return (window.State && window.State.activeTenant) || "";
  }

  function toast(msg, type) {
    if (typeof window.showToast === "function") window.showToast(msg, type || "success");
  }

  function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const s = String(reader.result || "");
        resolve(s.includes(",") ? s.split(",")[1] : s);
      };
      reader.onerror = () => reject(new Error("Could not read file."));
      reader.readAsDataURL(file);
    });
  }

  // =========================================================================
  // 1. Run First Crawl shortcut on Overview
  // =========================================================================
  function wireRunFirstCrawl() {
    const btn = document.getElementById("btnDashRunFirstCrawl");
    if (!btn) return;
    btn.addEventListener("click", () => {
      const auditNav = document.querySelector('[data-tab="site_audit"]');
      if (auditNav) auditNav.click();
      setTimeout(() => {
        const techTab = document.querySelector('.audit-subtab[data-auditsub="technical"]');
        if (techTab) techTab.click();
      }, 60);
    });
  }

  // =========================================================================
  // 2. Keywords CSV Import & Imported Keywords Viewer
  // =========================================================================
  async function loadImportedKeywordsPanel() {
    const stage = document.getElementById("importedKeywordsStage");
    const t = activeTenant();
    if (!stage) return;
    if (!t) {
      stage.innerHTML = "";
      return;
    }
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/keywords/imported?limit=50`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.status !== "SUCCESS" || !(data.rows || []).length) {
        stage.innerHTML = "";
        return;
      }
      const rowsHtml = data.rows
        .map(
          (r) => `
          <tr>
            <td><bdi dir="auto">${esc(r.keyword)}</bdi></td>
            <td class="gsc-num">${Number(r.search_volume || 0).toLocaleString()}</td>
            <td><span class="badge-status active">${esc(r.intent)}</span></td>
            <td class="gsc-num">${Number(r.keyword_difficulty || 0).toFixed(1)}</td>
            <td class="gsc-num">$${Number(r.cpc_usd || 0).toFixed(2)}</td>
            <td><span class="provenance-tag estimate">${esc(r.source_provider)}</span></td>
          </tr>`
        )
        .join("");
      stage.innerHTML = `
        <div class="card" style="padding:14px 16px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <div>
              <strong>${tx("Imported Keywords CSV", "کلمات کلیدی واردشده از CSV")}</strong>
              <span style="margin-inline-start:8px; font-size:0.84rem; color:var(--text-secondary);">
                (${Number(data.total_count).toLocaleString()} ${tx("keywords", "کلمه")} · ${Number(data.total_volume).toLocaleString()} ${tx("total vol", "حجم کل")})
              </span>
            </div>
            <span class="provenance-tag estimate">USER_IMPORTED</span>
          </div>
          <div class="table-wrap" style="max-height:260px; overflow:auto;">
            <table class="data-table">
              <thead><tr>
                <th>${tx("Keyword", "کلمه کلیدی")}</th>
                <th>${tx("Volume", "حجم")}</th>
                <th>${tx("Intent", "قصد جستجو")}</th>
                <th>${tx("KD", "سختی")}</th>
                <th>${tx("CPC", "CPC")}</th>
                <th>${tx("Source", "منبع")}</th>
              </tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </div>`;
    } catch (err) {
      // Non-fatal
    }
  }
  window.loadImportedKeywordsPanel = loadImportedKeywordsPanel;

  function wireKeywordsImport() {
    const openBtn = document.getElementById("btnImportKeywordsCsv");
    const submitBtn = document.getElementById("btnSubmitKeywordsCsv");
    if (openBtn) {
      openBtn.addEventListener("click", () => {
        const st = document.getElementById("kwImportStatus");
        if (st) st.textContent = "";
        const m = document.getElementById("keywordsImportModal");
        if (m) m.classList.add("active");
      });
    }
    if (submitBtn) {
      submitBtn.addEventListener("click", async () => {
        const t = activeTenant();
        const input = document.getElementById("kwImportFileInput");
        const st = document.getElementById("kwImportStatus");
        if (!t) {
          if (st) st.textContent = tx("Select or create a project first.", "ابتدا یک پروژه انتخاب یا ایجاد کنید.");
          return;
        }
        const file = input && input.files && input.files[0];
        if (!file) {
          if (st) st.textContent = tx("Choose a CSV file first.", "ابتدا یک فایل CSV انتخاب کنید.");
          return;
        }
        if (st) st.textContent = tx("Importing...", "در حال وارد کردن...");
        try {
          const b64 = await readFileAsBase64(file);
          const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/keywords/import-csv`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ filename: file.name, content_base64: b64 }),
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.detail || "Import failed");
          toast(tx(`Imported ${data.row_count} keywords!`, `${data.row_count} کلمه کلیدی وارد شد!`));
          const m = document.getElementById("keywordsImportModal");
          if (m) m.classList.remove("active");
          loadImportedKeywordsPanel();
        } catch (err) {
          if (st) st.textContent = String(err.message || err);
        }
      });
    }
    const kwNav = document.querySelector('[data-tab="keywords"]');
    if (kwNav) kwNav.addEventListener("click", () => setTimeout(loadImportedKeywordsPanel, 120));
  }

  // =========================================================================
  // 3. Site Audit Toolkit Subtab (Speed · Disavow · Regression Monitor)
  // =========================================================================
  let lastDisavowTxt = "";

  function renderToolkitPanel() {
    const container = document.getElementById("auditSub-toolkit");
    if (!container) return;
    const t = activeTenant();
    const defaultDomain =
      (window.State && (window.State.tenants || []).find((x) => x.slug === t)?.primary_domain) || "https://erfanhita.com/";

    container.innerHTML = `
      <div style="display:grid; grid-template-columns:1fr; gap:16px;">
        <!-- Speed & CWV Readiness -->
        <div class="card" style="padding:18px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <div>
              <h3 style="margin:0;">${tx("Speed & Core Web Vitals Readiness", "بررسی سرعت و آمادگی Core Web Vitals")}</h3>
              <p style="margin:4px 0 0; font-size:0.84rem; color:var(--text-secondary);">
                ${tx("Measures TTFB, HTML size, gzip/br compression, render-blocking scripts, and image CLS risks (optional PageSpeed API if key set).", "اندازه‌گیری TTFB، حجم HTML، فشرده‌سازی، اسکریپت‌های مسدودکننده رندر و ریسک CLS تصاویر.")}
              </p>
            </div>
            <span class="provenance-tag observed">FIELD_OBSERVED</span>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <input class="form-control" id="tkSpeedUrl" dir="ltr" style="flex:1; min-width:240px;" value="${esc(defaultDomain)}" placeholder="https://example.com/"/>
            <button class="btn btn-primary btn-sm" id="tkBtnRunSpeed" type="button">${tx("Run Speed Check", "بررسی سرعت")}</button>
          </div>
          <div id="tkSpeedResult" style="margin-top:12px;"></div>
        </div>

        <!-- Backlink Audit & Disavow Builder -->
        <div class="card" style="padding:18px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <div>
              <h3 style="margin:0;">${tx("Backlink Spam Audit & Disavow Builder", "ممیزی بک‌لینک اسپم و ساخت disavow.txt")}</h3>
              <p style="margin:4px 0 0; font-size:0.84rem; color:var(--text-secondary);">
                ${tx("Upload a backlinks CSV (GSC, Ahrefs, Semrush). Trusted/editorial domains stay protected; flagged domains require manual review.", "آپلود فایل CSV بک‌لینک. دامنه‌های معتبر محافظت می‌شوند و فقط گزینه‌های مشکوک برای بررسی انسانی لیست می‌شوند.")}
              </p>
            </div>
            <span class="provenance-tag hypothesis">MODEL_HYPOTHESIS</span>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <input accept=".csv,.tsv,.txt" class="form-control" id="tkDisavowFile" style="flex:1; min-width:220px;" type="file"/>
            <button class="btn btn-primary btn-sm" id="tkBtnBuildDisavow" type="button">${tx("Audit & Build Disavow", "تحلیل و ساخت فایل")}</button>
            <button class="btn btn-secondary btn-sm" id="tkBtnDownloadDisavow" style="display:none;" type="button">${tx("Download disavow.txt", "دانلود disavow.txt")}</button>
          </div>
          <div id="tkDisavowResult" style="margin-top:12px;"></div>
        </div>

        <!-- Scheduled Watchlist & Regression Alerts -->
        <div class="card" style="padding:18px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <div>
              <h3 style="margin:0;">${tx("Regression Watchlist & Alerts", "پایش تغییرات و هشدار خطاهای سئو")}</h3>
              <p style="margin:4px 0 0; font-size:0.84rem; color:var(--text-secondary);">
                ${tx("Track critical URLs and detect HTTP 404 drops, removed canonicals, added noindex, H1 loss, or GEO score drops.", "ثبت صفحات کلیدی برای کشف خودکار افت کد HTTP، حذف کنونیکال، افزودن noindex یا افت امتیاز GEO.")}
              </p>
            </div>
            <button class="btn btn-secondary btn-sm" id="tkBtnRunMonitor" type="button">${tx("Check All Now", "بررسی همه صفحات")}</button>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <input class="form-control" id="tkMonitorUrl" dir="ltr" style="flex:1; min-width:220px;" value="${esc(defaultDomain)}" placeholder="https://example.com/important-page"/>
            <select class="form-control" id="tkMonitorCadence" style="width:130px;">
              <option value="daily">${tx("Daily", "روزانه")}</option>
              <option value="weekly" selected>${tx("Weekly", "هفتگی")}</option>
              <option value="monthly">${tx("Monthly", "ماهانه")}</option>
            </select>
            <button class="btn btn-primary btn-sm" id="tkBtnAddMonitor" type="button">${tx("Add URL", "افزودن آدرس")}</button>
          </div>
          <div id="tkMonitorResult" style="margin-top:12px;"></div>
        </div>
      </div>`;

    document.getElementById("tkBtnRunSpeed").addEventListener("click", handleRunSpeed);
    document.getElementById("tkBtnBuildDisavow").addEventListener("click", handleBuildDisavow);
    document.getElementById("tkBtnDownloadDisavow").addEventListener("click", handleDownloadDisavow);
    document.getElementById("tkBtnAddMonitor").addEventListener("click", handleAddMonitor);
    document.getElementById("tkBtnRunMonitor").addEventListener("click", handleRunMonitor);
    loadMonitorList();
  }

  async function handleRunSpeed() {
    const t = activeTenant();
    const out = document.getElementById("tkSpeedResult");
    const url = (document.getElementById("tkSpeedUrl")?.value || "").trim();
    if (!t || !url) {
      if (out) out.innerHTML = `<span style="color:var(--accent-red,#b91c1c);">${tx("Select a project and enter a URL.", "پروژه را انتخاب کرده و یک URL وارد کنید.")}</span>`;
      return;
    }
    if (out) out.textContent = tx("Measuring...", "در حال اندازه‌گیری...");
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/audit/speed`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Speed audit failed");
      const m = data.metrics;
      const issuesHtml = (data.issues || [])
        .map((it) => `<li><span class="badge-status ${it.severity === "HIGH" ? "failed" : "pending"}">${esc(it.severity)}</span> ${esc(it.message)}</li>`)
        .join("") || `<li>${tx("No speed/CWV DOM issues detected.", "مشکل سرعت یا CLS شناسایی نشد.")}</li>`;
      out.innerHTML = `
        <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr)); gap:10px; margin-bottom:10px;">
          <div class="stat-card"><div class="stat-label">${tx("Score", "امتیاز")}</div><div class="stat-value">${data.readiness_score}/100</div></div>
          <div class="stat-card"><div class="stat-label">TTFB</div><div class="stat-value">${m.ttfb_ms}ms</div></div>
          <div class="stat-card"><div class="stat-label">${tx("HTML Size", "حجم HTML")}</div><div class="stat-value">${m.html_kb} KB</div></div>
          <div class="stat-card"><div class="stat-label">${tx("Encoding", "فشرده‌سازی")}</div><div class="stat-value">${esc(m.content_encoding)}</div></div>
        </div>
        <ul style="margin:0; padding-inline-start:18px; font-size:0.86rem; line-height:1.8;">${issuesHtml}</ul>`;
    } catch (err) {
      if (out) out.innerHTML = `<span style="color:var(--accent-red,#b91c1c);">${esc(err.message || err)}</span>`;
    }
  }

  async function handleBuildDisavow() {
    const t = activeTenant();
    const file = document.getElementById("tkDisavowFile")?.files?.[0];
    const out = document.getElementById("tkDisavowResult");
    const dlBtn = document.getElementById("tkBtnDownloadDisavow");
    if (!t || !file) {
      if (out) out.innerHTML = `<span style="color:var(--accent-red,#b91c1c);">${tx("Choose a backlink CSV file first.", "ابتدا یک فایل CSV بک‌لینک انتخاب کنید.")}</span>`;
      return;
    }
    if (out) out.textContent = tx("Analyzing domains...", "در حال بررسی دامنه‌ها...");
    try {
      const b64 = await readFileAsBase64(file);
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/backlinks/disavow`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content_base64: b64, threshold: 50 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Disavow audit failed");
      lastDisavowTxt = data.disavow_txt || "";
      if (dlBtn) dlBtn.style.display = "inline-flex";
      const rowsHtml = (data.flagged_domains || [])
        .map((r) => `<tr><td><code>${esc(r.domain)}</code></td><td>${r.risk_score}</td><td>${r.link_count}</td><td>${esc((r.reasons || []).join(", "))}</td></tr>`)
        .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No high-risk spam domains flagged.", "دامنه اسپم پرریسک پیدا نشد.")}</td></tr>`;
      out.innerHTML = `
        <div style="font-size:0.86rem; margin-bottom:8px;">
          ${tx("Total domains", "کل دامنه‌ها")}: <strong>${data.total_domains}</strong> ·
          ${tx("Flagged for review", "مشکوک (نیازمند بررسی انسانی)")}: <strong>${data.flagged_count}</strong> ·
          ${tx("Protected trusted", "محافظت‌شده")}: <strong>${data.protected_count}</strong>
        </div>
        <div class="table-wrap" style="max-height:220px; overflow:auto;">
          <table class="data-table"><thead><tr><th>${tx("Domain", "دامنه")}</th><th>${tx("Risk", "ریسک")}</th><th>${tx("Links", "لینک")}</th><th>${tx("Reasons", "دلایل")}</th></tr></thead><tbody>${rowsHtml}</tbody></table>
        </div>`;
    } catch (err) {
      if (out) out.innerHTML = `<span style="color:var(--accent-red,#b91c1c);">${esc(err.message || err)}</span>`;
    }
  }

  function handleDownloadDisavow() {
    if (!lastDisavowTxt) return;
    const blob = new Blob([lastDisavowTxt], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "disavow.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function loadMonitorList() {
    const t = activeTenant();
    const out = document.getElementById("tkMonitorResult");
    if (!out || !t) return;
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/monitor`);
      if (!res.ok) return;
      const data = await res.json();
      const targets = data.targets || [];
      const alerts = data.alerts || [];
      if (!targets.length) {
        out.innerHTML = `<div style="font-size:0.84rem; color:var(--text-secondary);">${tx("No URLs monitored yet. Add your homepage or key landing pages above.", "هنوز آدرسی ثبت نشده است. صفحه اصلی یا لندینگ‌های مهم را بالا اضافه کنید.")}</div>`;
        return;
      }
      const rows = targets
        .map((x) => `<tr><td><bdi dir="ltr">${esc(x.url)}</bdi></td><td>${esc(x.cadence)}</td><td>${x.last_status ?? "—"}</td><td>${x.last_geo_score ?? "—"}</td><td>${esc((x.last_checked_at || "—").slice(0, 16).replace("T", " "))}</td></tr>`)
        .join("");
      const alertsHtml = alerts.length
        ? `<div style="margin-top:10px;"><strong>${tx("Recent Alerts", "هشدارهای اخیر")} (${alerts.length}):</strong><ul style="font-size:0.84rem; margin:6px 0 0; padding-inline-start:18px;">${alerts.slice(0, 10).map((a) => `<li><strong>[${esc(a.severity)}]</strong> ${esc(a.url)} — ${esc(a.message)}</li>`).join("")}</ul></div>`
        : "";
      out.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>URL</th><th>${tx("Cadence", "دوره")}</th><th>HTTP</th><th>GEO</th><th>${tx("Last Check", "آخرین بررسی")}</th></tr></thead><tbody>${rows}</tbody></table></div>${alertsHtml}`;
    } catch (err) {
      // Non-fatal
    }
  }

  async function handleAddMonitor() {
    const t = activeTenant();
    const url = (document.getElementById("tkMonitorUrl")?.value || "").trim();
    const cadence = document.getElementById("tkMonitorCadence")?.value || "weekly";
    if (!t || !url) return;
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/monitor/targets`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, cadence }),
    });
    if (res.ok) {
      toast(tx("Added URL to watchlist!", "آدرس به لیست پایش اضافه شد!"));
      loadMonitorList();
    }
  }

  async function handleRunMonitor() {
    const t = activeTenant();
    if (!t) return;
    toast(tx("Running watchlist checks...", "در حال بررسی صفحات..."));
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/monitor/run`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      toast(tx(`Checked ${data.checked_count} URL(s), ${data.new_alerts_count} alert(s).`, `${data.checked_count} صفحه بررسی شد (${data.new_alerts_count} هشدار).`));
      loadMonitorList();
    }
  }

  function wireToolkitTab() {
    const tabBtn = document.getElementById("auditToolkitTabBtn");
    if (!tabBtn) return;
    tabBtn.addEventListener("click", () => {
      document.querySelectorAll(".audit-subtab").forEach((b) => b.classList.remove("active"));
      tabBtn.classList.add("active");
      ["auditSub-pages", "auditSub-technical", "auditSub-tags"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.style.display = "none";
      });
      const panel = document.getElementById("auditSub-toolkit");
      if (panel) {
        panel.style.display = "block";
        renderToolkitPanel();
      }
    });
    document.querySelectorAll('.audit-subtab:not([data-auditsub="toolkit"])').forEach((b) => {
      b.addEventListener("click", () => {
        const panel = document.getElementById("auditSub-toolkit");
        if (panel) panel.style.display = "none";
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    wireRunFirstCrawl();
    wireKeywordsImport();
    wireToolkitTab();
  });

  if (window.SerpTectI18n && typeof window.SerpTectI18n.onLangChange === "function") {
    window.SerpTectI18n.onLangChange(() => {
      const panel = document.getElementById("auditSub-toolkit");
      if (panel && panel.style.display !== "none") renderToolkitPanel();
      loadImportedKeywordsPanel();
    });
  }
})();
