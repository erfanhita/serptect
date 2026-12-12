/* ==========================================================================
   SerpTect — Workboard v2, All-Clients Overview, Deep-Linking & HITA Handoff
   Modular companion script loaded after app.js (preserves all existing views).
   ========================================================================== */
(function () {
  "use strict";

  const HITA_LOCAL_API = "http://127.0.0.1:8760";

  const I18N = () => window.SerpTectI18n || null;

  function tx(en, fa, vars) {
    const api = I18N();
    if (api && typeof api.tx === "function") return api.tx(en, fa, vars);
    if (!vars) return en;
    return String(en).replace(/\{([a-zA-Z0-9_]+)\}/g, (match, key) => (
      Object.prototype.hasOwnProperty.call(vars, key) && vars[key] !== undefined && vars[key] !== null
        ? String(vars[key])
        : match
    ));
  }

  function fmtNum(val, options) {
    const api = I18N();
    if (api && typeof api.formatNumber === "function") return api.formatNumber(val, options);
    if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return "—";
    return String(val);
  }

  function fmtDec(val, maxDecimals = 1) {
    const api = I18N();
    if (api && typeof api.formatDecimal === "function") return api.formatDecimal(val, maxDecimals);
    if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return "—";
    return Number(val).toFixed(maxDecimals);
  }

  function fmtDate(val) {
    const api = I18N();
    if (api && typeof api.formatDate === "function") return api.formatDate(val);
    return val ? String(val) : "—";
  }

  function fmtDateTime(val) {
    const api = I18N();
    if (api && typeof api.formatDateTime === "function") return api.formatDateTime(val);
    return val ? String(val).slice(0, 19) : "—";
  }

  const STATUS_META = {
    BACKLOG:     { en: "Backlog",              fa: "صف شروع (Backlog)",    color: "#94a3b8", col: "backlog" },
    READY:       { en: "Ready",                fa: "آماده اجرا (Ready)",   color: "#38bdf8", col: "ready" },
    IN_PROGRESS: { en: "In Progress",          fa: "در حال اقدام",         color: "#60a5fa", col: "in_progress" },
    IN_REVIEW:   { en: "In Review",            fa: "در حال بازبینی",       color: "#f59e0b", col: "in_review" },
    BLOCKED:     { en: "Blocked",              fa: "مسدود (Blocked)",      color: "#ef4444", col: "blocked" },
    COMPLETED:   { en: "Completed",            fa: "تکمیل شده",            color: "#10b981", col: "completed" },
    CANCELLED:   { en: "Cancelled / Archived", fa: "لغو / بایگانی",       color: "#64748b", col: "cancelled" },
  };

  const PRIO_BADGE = {
    CRITICAL: { en: "Critical", fa: "فوری (Critical)", cls: "prio-critical" },
    HIGH:     { en: "High",     fa: "بالا (High)",     cls: "prio-high" },
    MEDIUM:   { en: "Medium",   fa: "متوسط (Medium)",  cls: "prio-medium" },
    LOW:      { en: "Low",      fa: "پایین (Low)",     cls: "prio-low" },
  };

  function getStatusLabel(statusKey) {
    const key = String(statusKey || "BACKLOG").toUpperCase();
    const meta = STATUS_META[key];
    return meta ? tx(meta.en, meta.fa) : String(statusKey || "");
  }

  function getPriorityLabel(prioKey) {
    const key = String(prioKey || "MEDIUM").toUpperCase();
    const meta = PRIO_BADGE[key];
    return meta ? tx(meta.en, meta.fa) : String(prioKey || "");
  }

  function formatOwnerDisplay(owner) {
    if (!owner || owner === "UNASSIGNED") {
      return tx("Unassigned", "بدون مسئول");
    }
    return owner;
  }

  const WB = {
    viewMode: "list",      // "list" | "kanban"
    page: 1,
    pageSize: 50,
    status: "",
    priority: "",
    category: "",
    owner: "",
    search: "",
    overdueOnly: false,
    sortBy: "score",
    sortDir: "desc",
    selectedIds: new Set(),
    lastTenantSlug: "",
    requestSeq: 0,
    lastData: null,
    activeTask: null,
    activeTaskHistory: [],
    lastAllClientsData: null,
    lastSeoOverviewData: null,
    lastLogsData: null,
    lastAiOpsData: null,
    lastSystemHealthData: null,
  };

  function resetTenantState(nextSlug = "") {
    WB.requestSeq += 1;
    WB.lastTenantSlug = nextSlug || "";
    WB.page = 1;
    WB.category = "";
    WB.owner = "";
    WB.selectedIds.clear();
    WB.lastData = null;
    WB.activeTask = null;
    WB.activeTaskHistory = [];
    WB.lastSeoOverviewData = null;
    WB.lastLogsData = null;
    WB.lastAiOpsData = null;
    WB.lastSystemHealthData = null;

    const selAll = document.getElementById("wbSelectAll");
    if (selAll) selAll.checked = false;
    const catSel = document.getElementById("wbFilterCategory");
    if (catSel) catSel.value = "";
    const ownSel = document.getElementById("wbFilterOwner");
    if (ownSel) ownSel.value = "";
    renderBulkToolbar();

    const modal = document.getElementById("wbTaskDetailModal");
    if (modal) modal.classList.remove("open");

    const pill = document.getElementById("workboardSummaryPill");
    if (pill) pill.textContent = "";
    const statsGrid = document.getElementById("workboardStatsGrid");
    if (statsGrid) statsGrid.innerHTML = "";
    const tbody = document.getElementById("wbTableBody");
    if (tbody) tbody.innerHTML = "";
    const pag = document.getElementById("wbPagination");
    if (pag) pag.innerHTML = "";

    ["backlog", "ready", "in_progress", "in_review", "blocked", "completed"].forEach(col => {
      const countEl = document.getElementById(`kanbanCount-${col}`);
      const cardsEl = document.getElementById(`kanbanCards-${col}`);
      if (countEl) countEl.textContent = fmtNum(0);
      if (cardsEl) cardsEl.innerHTML = "";
    });

    ["seoOverviewBody", "logsViewBody", "aiOpsViewBody", "systemHealthViewBody"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = "";
    });
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg, type = "info") {
    if (typeof window.showToast === "function") {
      window.showToast(msg, type);
      return;
    }
    const cont = document.getElementById("toastContainer");
    if (!cont) return;
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.textContent = msg;
    cont.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  function activeTenant() {
    if (window.State && window.State.activeTenant) return window.State.activeTenant;
    const sel = document.getElementById("tenantSelect");
    return (sel && sel.value) || "";
  }

  // ── Deep Linking (`?tenant=...&tab=...&task=...`) ────────────────────────
  function updateUrlParams({ tenant, tab, task }, replace = false) {
    try {
      const url = new URL(window.location.href);
      if (tenant) url.searchParams.set("tenant", tenant);
      if (tab) url.searchParams.set("tab", tab);
      if (task) url.searchParams.set("task", task);
      else if (task === null) url.searchParams.delete("task");
      if (replace) window.history.replaceState({ tenant, tab, task }, "", url.toString());
      else window.history.pushState({ tenant, tab, task }, "", url.toString());
    } catch (_) {}
  }

  function buildDeepLink(tenant, tab, taskId = "") {
    const base = `${window.location.origin}${window.location.pathname}`;
    const qs = new URLSearchParams();
    if (tenant) qs.set("tenant", tenant);
    if (tab) qs.set("tab", tab);
    if (taskId) qs.set("task", taskId);
    return `${base}?${qs.toString()}`;
  }

  // ── External Tracker Context Handoff & Passive Active-Context Sync ───────
  async function sendToHita(payload, silent = false) {
    const body = Object.assign(
      {
        tenant_slug: activeTenant(),
        page_url: window.location.href,
        silent: silent,
      },
      payload || {}
    );
    try {
      const res = await fetch(`${HITA_LOCAL_API}/api/context-handoff`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!silent) {
        if (res.ok && data.ok !== false) {
          toast(
            tx(
              "✅ Item sent to external tracker.",
              "✅ موضوع به ابزار مدیریت کار ارسال شد."
            ),
            "success"
          );
        } else {
          toast(
            tx(
              "⚠️ External tracker response: {err}",
              "⚠️ پاسخ ابزار مدیریت کار: {err}",
              { err: data.error || res.status }
            ),
            "warning"
          );
        }
      }
      return data;
    } catch (err) {
      if (!silent) {
        toast(
          tx(
            "⚠️ Local tracker service on port 8760 is unreachable (make sure the integration service is running).",
            "⚠️ سرویس محلی مدیریت کار روی پورت 8760 در دسترس نیست (مطمئن شوید سرویس روشن است)."
          ),
          "warning"
        );
      }
      return { ok: false, error: String(err) };
    }
  }
  window.sendToHita = sendToHita;

  // ── Workboard v2 Loader ──────────────────────────────────────────────────
  async function loadWorkboardV2(resetPage = false) {
    if (resetPage) WB.page = 1;
    const slug = activeTenant();
    if (!slug) {
      resetTenantState("");
      return;
    }
    if (WB.lastTenantSlug && WB.lastTenantSlug !== slug) {
      resetTenantState(slug);
    } else {
      WB.lastTenantSlug = slug;
    }
    const reqId = ++WB.requestSeq;

    const params = new URLSearchParams({
      page: String(WB.page),
      page_size: String(WB.pageSize),
      sort_by: WB.sortBy,
      sort_dir: WB.sortDir,
    });
    if (WB.status) params.set("status", WB.status);
    if (WB.priority) params.set("priority", WB.priority);
    if (WB.category) params.set("category", WB.category);
    if (WB.owner) params.set("owner", WB.owner);
    if (WB.search) params.set("search", WB.search);
    if (WB.overdueOnly) params.set("overdue_only", "true");

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks?${params.toString()}`, { cache: "no-store" });
      const data = await res.json();
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      if (data.status !== "SUCCESS") {
        toast(tx("Failed to load project tasks", "خطا در دریافت تسک‌های پروژه"), "error");
        return;
      }
      WB.lastData = data;
      renderWorkboardHeaderAndStats(data);
      populateFacetSelects(data.facets || {});
      renderBulkToolbar();
      if (WB.viewMode === "kanban") {
        renderKanbanView(data);
      } else {
        renderListView(data);
      }
      renderPagination(data);
    } catch (e) {
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      toast(
        tx("Failed to reach tasks API: {msg}", "خطا در ارتباط با API تسک‌ها: {msg}", { msg: e.message }),
        "error"
      );
    }
  }
  window.loadWorkboardV2 = loadWorkboardV2;

  function renderWorkboardHeaderAndStats(data) {
    const sc = data.status_counts || {};
    const pill = document.getElementById("workboardSummaryPill");
    if (pill) {
      pill.textContent = tx(
        "Progress: {pct}% ({done} of {total} tasks)",
        "پیشرفت: {pct}% ({done} از {total} تسک)",
        {
          pct: fmtDec(data.completion_percentage, 1),
          done: fmtNum(sc.COMPLETED || 0),
          total: fmtNum(data.total_tasks),
        }
      );
    }
    const grid = document.getElementById("workboardStatsGrid");
    if (!grid) return;
    grid.innerHTML = `
      <div class="stat-card" onclick="window._wbQuickFilter('')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">${esc(tx("Total Client Tasks", "کل تسک‌های کلاینت"))}</span><span class="stat-icon">📋</span></div>
        <div class="stat-value">${esc(fmtNum(data.total_tasks))}</div>
        <div class="stat-meta">${esc(tx("Page {page} of {pages} (filtered: {filtered})", "صفحه {page} از {pages} (فیلترشده: {filtered})", { page: fmtNum(data.page), pages: fmtNum(data.total_pages), filtered: fmtNum(data.filtered_count) }))}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('BACKLOG')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">${esc(tx("Backlog", "صف شروع (Backlog)"))}</span><span class="stat-icon">🗂️</span></div>
        <div class="stat-value" style="color:#94a3b8;">${esc(fmtNum(sc.BACKLOG || 0))}</div>
        <div class="stat-meta">${esc(tx("Ready: {count}", "آماده اجرا (Ready): {count}", { count: fmtNum(sc.READY || 0) }))}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('IN_PROGRESS')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">${esc(tx("In Progress", "در حال انجام"))}</span><span class="stat-icon">⚡</span></div>
        <div class="stat-value" style="color:#60a5fa;">${esc(fmtNum(sc.IN_PROGRESS || 0))}</div>
        <div class="stat-meta">${esc(tx("In Review: {count}", "در بازبینی (In Review): {count}", { count: fmtNum(sc.IN_REVIEW || 0) }))}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('OVERDUE')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">${esc(tx("Overdue / Blocked", "عقب‌افتاده / مسدود"))}</span><span class="stat-icon">⚠️</span></div>
        <div class="stat-value" style="color:var(--accent-danger);">${esc(fmtNum(data.overdue_count || 0))}</div>
        <div class="stat-meta">${esc(tx("Blocked: {count}", "مسدود (Blocked): {count}", { count: fmtNum(sc.BLOCKED || 0) }))}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('COMPLETED')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">${esc(tx("Completed", "تکمیل شده"))}</span><span class="stat-icon">✅</span></div>
        <div class="stat-value" style="color:var(--accent-success);">${esc(fmtNum(sc.COMPLETED || 0))}</div>
        <div class="stat-meta">${esc(tx("Cancelled / Archived: {count}", "لغو/بایگانی: {count}", { count: fmtNum(sc.CANCELLED || 0) }))}</div>
      </div>
    `;
  }

  window._wbQuickFilter = function (kind) {
    const stSel = document.getElementById("wbFilterStatus");
    const ovChk = document.getElementById("wbFilterOverdue");
    if (kind === "OVERDUE") {
      WB.status = "";
      WB.overdueOnly = true;
      if (stSel) stSel.value = "";
      if (ovChk) ovChk.checked = true;
    } else {
      WB.status = kind;
      WB.overdueOnly = false;
      if (stSel) stSel.value = kind;
      if (ovChk) ovChk.checked = false;
    }
    loadWorkboardV2(true);
  };

  function populateFacetSelects(facets) {
    const catSel = document.getElementById("wbFilterCategory");
    if (catSel) {
      const cur = WB.category;
      const cats = facets.categories || [];
      const allCatsLabel = tx("All categories ({count})", "همه دسته‌بندی‌ها ({count})", { count: fmtNum(cats.length) });
      catSel.innerHTML = `<option value="">${esc(allCatsLabel)}</option>` +
        cats.map(c => `<option value="${esc(c)}" ${c === cur ? "selected" : ""}>${esc(c)}</option>`).join("");
    }
    const ownSel = document.getElementById("wbFilterOwner");
    if (ownSel) {
      const curO = WB.owner;
      const owners = facets.owners || [];
      ownSel.innerHTML = `<option value="">${esc(tx("All owners", "همه مسئولین"))}</option>` +
        owners.map(o => `<option value="${esc(o)}" ${o === curO ? "selected" : ""}>${esc(formatOwnerDisplay(o))}</option>`).join("");
    }
  }

  function renderBulkToolbar() {
    const bar = document.getElementById("wbBulkBar");
    const cnt = document.getElementById("wbBulkCount");
    if (!bar) return;
    if (WB.selectedIds.size > 0) {
      bar.style.display = "flex";
      if (cnt) {
        cnt.textContent = WB.selectedIds.size === 1
          ? tx("{count} task selected", "{count} تسک انتخاب‌شده", { count: fmtNum(WB.selectedIds.size) })
          : tx("{count} tasks selected", "{count} تسک انتخاب‌شده", { count: fmtNum(WB.selectedIds.size) });
      }
    } else {
      bar.style.display = "none";
    }
  }

  function renderListView(data) {
    const listWrap = document.getElementById("wbListViewWrap");
    const kanbanWrap = document.getElementById("wbKanbanViewWrap");
    if (listWrap) listWrap.style.display = "block";
    if (kanbanWrap) kanbanWrap.style.display = "none";

    const tbody = document.getElementById("wbTableBody");
    if (!tbody) return;
    const tasks = data.tasks || [];
    if (!tasks.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:28px; color:var(--text-muted);">${esc(tx("No tasks match this filter.", "هیچ تسکی با این فیلتر یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = tasks.map(t => {
      const checked = WB.selectedIds.has(t.task_id) ? "checked" : "";
      const stKey = (t.status || "BACKLOG").toUpperCase();
      const stMeta = STATUS_META[stKey] || STATUS_META.BACKLOG;
      const prKey = (t.priority || "MEDIUM").toUpperCase();
      const prMeta = PRIO_BADGE[prKey] || PRIO_BADGE.MEDIUM;
      const dueHtml = t.due_date
        ? `<span class="${t.is_overdue ? "wb-overdue-pill" : ""}">${esc(fmtDate(t.due_date))}${t.is_overdue ? " ⚠️" : ""}</span>`
        : `<span style="color:var(--text-muted);">—</span>`;
      const urlCount = (t.related_urls || []).length;
      const kwCount = (t.related_keywords || []).length;
      const depCount = (t.dependencies || []).length;
      const metaChips = [
        urlCount ? `🔗 ${fmtNum(urlCount)}` : "",
        kwCount ? `🔑 ${fmtNum(kwCount)}` : "",
        depCount ? `⛓️ ${fmtNum(depCount)}` : "",
      ].filter(Boolean).join(" ");

      return `
        <tr class="wb-row ${t.is_overdue ? "wb-row-overdue" : ""}">
          <td><input type="checkbox" class="wb-chk" data-tid="${esc(t.task_id)}" ${checked}></td>
          <td>
            <div class="wb-title-link" onclick="window.openTaskDetail('${esc(t.task_id)}')">${esc(t.title)}</div>
            <div class="wb-sub-meta"><code>${esc(t.task_id)}</code> ${metaChips ? `· ${esc(metaChips)}` : ""}</div>
          </td>
          <td><span class="wb-cat-chip">${esc(t.category)}</span></td>
          <td><span class="wb-prio-badge ${prMeta.cls}">${esc(getPriorityLabel(prKey))}</span></td>
          <td><strong>${esc(fmtDec(Number(t.score || 0), 1))}</strong></td>
          <td>
            <select class="wb-inline-status" data-tid="${esc(t.task_id)}" style="border-color:${stMeta.color};">
              ${Object.keys(STATUS_META).map(k => `<option value="${k}" ${k === stKey ? "selected" : ""}>${esc(getStatusLabel(k))}</option>`).join("")}
            </select>
          </td>
          <td>${esc(formatOwnerDisplay(t.owner))}</td>
          <td>${dueHtml}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" onclick="window.openTaskDetail('${esc(t.task_id)}')" title="${esc(tx("Details & edit", "جزئیات و ویرایش"))}">${esc(tx("Details", "جزئیات"))}</button>
            <button class="btn btn-primary btn-sm" onclick="window.handoffTaskToHita('${esc(t.task_id)}')" title="${esc(tx("Send to External Tracker", "ارسال به ابزار مدیریت کار"))}">${esc(tx("Send to External Tracker", "ارسال به ابزار مدیریت کار"))}</button>
          </td>
        </tr>
      `;
    }).join("");

    tbody.querySelectorAll(".wb-chk").forEach(cb => {
      cb.addEventListener("change", (e) => {
        const tid = e.target.getAttribute("data-tid");
        if (e.target.checked) WB.selectedIds.add(tid);
        else WB.selectedIds.delete(tid);
        renderBulkToolbar();
      });
    });

    tbody.querySelectorAll(".wb-inline-status").forEach(sel => {
      sel.addEventListener("change", async (e) => {
        const tid = e.target.getAttribute("data-tid");
        const newStatus = e.target.value;
        await quickUpdateTaskStatus(tid, newStatus);
      });
    });
  }

  function renderKanbanView(data) {
    const listWrap = document.getElementById("wbListViewWrap");
    const kanbanWrap = document.getElementById("wbKanbanViewWrap");
    if (listWrap) listWrap.style.display = "none";
    if (kanbanWrap) kanbanWrap.style.display = "block";

    const cols = ["BACKLOG", "READY", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "COMPLETED"];
    const grouped = {};
    cols.forEach(c => { grouped[c] = []; });
    (data.tasks || []).forEach(t => {
      const st = (t.status || "BACKLOG").toUpperCase();
      if (grouped[st]) grouped[st].push(t);
    });

    const sc = data.status_counts || {};
    cols.forEach(st => {
      const meta = STATUS_META[st];
      const countEl = document.getElementById(`kanbanCount-${meta.col}`);
      const cardsEl = document.getElementById(`kanbanCards-${meta.col}`);
      if (countEl) countEl.textContent = fmtNum(sc[st] || 0);
      if (!cardsEl) return;
      const items = grouped[st] || [];
      if (!items.length) {
        cardsEl.innerHTML = `<p style="color:var(--text-muted); font-size:0.8rem; text-align:center; padding:16px 0;">${esc(tx("No tasks on this page (total: {count})", "در این صفحه تسکی نیست (کل: {count})", { count: fmtNum(sc[st] || 0) }))}</p>`;
        return;
      }
      cardsEl.innerHTML = items.map(t => {
        const prKey = (t.priority || "MEDIUM").toUpperCase();
        const prMeta = PRIO_BADGE[prKey] || PRIO_BADGE.MEDIUM;
        return `
          <div class="kanban-card ${t.is_overdue ? "wb-card-overdue" : ""}" onclick="window.openTaskDetail('${esc(t.task_id)}')">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:6px;">
              <span class="wb-prio-badge ${prMeta.cls}">${esc(getPriorityLabel(prKey))}</span>
              <span style="font-size:0.75rem; color:var(--text-muted);">${esc(tx("Score", "Score"))}: <strong>${esc(fmtDec(Number(t.score || 0), 1))}</strong></span>
            </div>
            <div class="kanban-card-title">${esc(t.title)}</div>
            <div style="font-size:0.74rem; color:var(--text-muted); margin-top:6px; display:flex; justify-content:space-between;">
              <span>${esc(t.category)}</span>
              <span>${t.due_date ? esc(fmtDate(t.due_date)) : esc(tx("No due date", "بدون ددلاین"))}</span>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px; gap:6px;" onclick="event.stopPropagation();">
              <span style="font-size:0.72rem; color:#94a3b8;">👤 ${esc(formatOwnerDisplay(t.owner))}</span>
              <button class="btn btn-primary btn-sm" style="padding:2px 8px; font-size:0.72rem;" onclick="window.handoffTaskToHita('${esc(t.task_id)}')">${esc(tx("Send to External Tracker", "ارسال به ابزار مدیریت کار"))}</button>
            </div>
          </div>
        `;
      }).join("");
    });
  }

  function renderPagination(data) {
    const el = document.getElementById("wbPagination");
    if (!el) return;
    const summaryHtml = tx(
      "Page <strong>{page}</strong> of <strong>{pages}</strong> — showing {shown} of {filtered} tasks (project total: {total})",
      "صفحه <strong>{page}</strong> از <strong>{pages}</strong> — نمایش {shown} از {filtered} تسک (کل پروژه: {total})",
      {
        page: esc(fmtNum(data.page)),
        pages: esc(fmtNum(data.total_pages)),
        shown: esc(fmtNum((data.tasks || []).length)),
        filtered: esc(fmtNum(data.filtered_count)),
        total: esc(fmtNum(data.total_tasks)),
      }
    );
    el.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" ${data.page <= 1 ? "disabled" : ""} onclick="window._wbGoPage(${data.page - 1})">${esc(tx("Previous page", "صفحه قبلی"))}</button>
        <span style="font-size:0.84rem;">${summaryHtml}</span>
        <button class="btn btn-secondary btn-sm" ${data.page >= data.total_pages ? "disabled" : ""} onclick="window._wbGoPage(${data.page + 1})">${esc(tx("Next page", "صفحه بعدی"))}</button>
      </div>
    `;
  }

  window._wbGoPage = function (p) {
    WB.page = Math.max(1, p);
    loadWorkboardV2(false);
  };

  async function quickUpdateTaskStatus(taskId, newStatus) {
    const slug = activeTenant();
    if (!slug) return;
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(taskId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus, force_status: true, actor: "HUMAN_OPERATOR_WEB_UI" }),
      });
      const data = await res.json();
      if (!res.ok) {
        toast(
          tx("Failed to update status: {err}", "خطا در تغییر وضعیت: {err}", { err: data.detail || res.status }),
          "error"
        );
        return;
      }
      toast(
        tx("Task {id} status updated to {status}.", "وضعیت تسک {id} به {status} تغییر کرد.", {
          id: taskId,
          status: getStatusLabel(newStatus),
        }),
        "success"
      );
      loadWorkboardV2(false);
    } catch (e) {
      toast(tx("Network error: {msg}", "خطای شبکه: {msg}", { msg: e.message }), "error");
    }
  }

  function renderTaskDetailHistory(hist) {
    const histEl = document.getElementById("wbDetailHistory");
    if (!histEl) return;
    histEl.innerHTML = hist && hist.length
      ? hist.map(h => `<div class="wb-hist-item"><strong>${esc(h.event_type)}</strong> · ${esc(fmtDateTime(h.timestamp))} · ${esc(h.actor)}<div style="font-size:0.75rem; color:var(--text-muted);">${esc(JSON.stringify(h.new_value || {}))}</div></div>`).join("")
      : `<p style="color:var(--text-muted); font-size:0.8rem;">${esc(tx("No change history recorded yet.", "هنوز تاریخچه تغییری ثبت نشده است."))}</p>`;
  }

  // ── Task Detail & Edit Modal ─────────────────────────────────────────────
  async function openTaskDetail(taskId) {
    const slug = activeTenant();
    if (!slug) return;
    updateUrlParams({ tenant: slug, tab: "workboard", task: taskId });
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(taskId)}`, { cache: "no-store" });
      const data = await res.json();
      if (activeTenant() !== slug) return;
      if (!res.ok || data.status !== "SUCCESS") {
        toast(tx("Task not found.", "تسک مورد نظر یافت نشد."), "error");
        return;
      }
      const t = data.task;
      WB.activeTask = t;
      WB.activeTaskHistory = data.history || [];

      // Passive active-context sync to external tracker (silent, non-blocking)
      sendToHita({
        tenant_slug: slug,
        task_id: t.task_id,
        source_type: "seo_task_viewed",
        title: t.title,
        related_url: (t.related_urls || [])[0] || "",
        source_finding: t.source_finding || "",
        page_url: buildDeepLink(slug, "workboard", t.task_id),
      }, true);

      const modal = document.getElementById("wbTaskDetailModal");
      if (!modal) return;
      document.getElementById("wbDetailId").textContent = `${t.task_id} · ${tx("Score", "Score")}: ${fmtDec(Number(t.score || 0), 1)}`;
      document.getElementById("wbDetailTitle").value = t.title || "";
      document.getElementById("wbDetailDesc").value = t.description || "";
      document.getElementById("wbDetailStatus").value = (t.status || "BACKLOG").toUpperCase();
      document.getElementById("wbDetailPriority").value = (t.priority || "MEDIUM").toUpperCase();
      document.getElementById("wbDetailCategory").value = t.category || "TECHNICAL_SEO";
      document.getElementById("wbDetailOwner").value = t.owner || "UNASSIGNED";
      document.getElementById("wbDetailDueDate").value = t.due_date || "";
      document.getElementById("wbDetailImpact").value = t.impact || 3;
      document.getElementById("wbDetailEffort").value = t.effort || 3;
      document.getElementById("wbDetailConfidence").value = t.confidence || 4;
      document.getElementById("wbDetailUrgency").value = t.urgency || 3;
      document.getElementById("wbDetailUrls").value = (t.related_urls || []).join("\n");
      document.getElementById("wbDetailKeywords").value = (t.related_keywords || []).join(", ");
      document.getElementById("wbDetailFinding").value = t.source_finding || "";
      document.getElementById("wbDetailNotes").value = t.completion_notes || "";

      renderTaskDetailHistory(WB.activeTaskHistory);
      modal.classList.add("open");
    } catch (e) {
      toast(
        tx("Failed to load task details: {msg}", "خطا در خواندن جزئیات تسک: {msg}", { msg: e.message }),
        "error"
      );
    }
  }
  window.openTaskDetail = openTaskDetail;

  window.handoffTaskToHita = async function (taskId) {
    const slug = activeTenant();
    let t = WB.activeTask && WB.activeTask.task_id === taskId ? WB.activeTask : null;
    if (!t && WB.lastData && Array.isArray(WB.lastData.tasks)) {
      t = WB.lastData.tasks.find(x => x.task_id === taskId) || null;
    }
    await sendToHita({
      tenant_slug: slug,
      task_id: taskId,
      source_type: "seo_task",
      title: t ? t.title : taskId,
      description: t ? (t.description || "") : "",
      source_finding: t ? (t.source_finding || "") : "",
      related_url: t && t.related_urls && t.related_urls[0] ? t.related_urls[0] : "",
      related_keywords: t ? (t.related_keywords || []) : [],
      page_url: buildDeepLink(slug, "workboard", taskId),
      selected_context: t ? `${t.title} [${t.status} | ${t.priority} | Score=${t.score}]` : taskId,
    }, false);
  };

  async function saveTaskDetail() {
    if (!WB.activeTask) return;
    const slug = activeTenant();
    if (!slug) return;
    const tid = WB.activeTask.task_id;
    const urls = (document.getElementById("wbDetailUrls").value || "").split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    const kws = (document.getElementById("wbDetailKeywords").value || "").split(",").map(s => s.trim()).filter(Boolean);

    const payload = {
      title: document.getElementById("wbDetailTitle").value.trim(),
      description: document.getElementById("wbDetailDesc").value.trim(),
      status: document.getElementById("wbDetailStatus").value,
      priority: document.getElementById("wbDetailPriority").value,
      category: document.getElementById("wbDetailCategory").value.trim(),
      owner: document.getElementById("wbDetailOwner").value.trim() || "UNASSIGNED",
      due_date: document.getElementById("wbDetailDueDate").value.trim() || null,
      impact: Number(document.getElementById("wbDetailImpact").value || 3),
      effort: Number(document.getElementById("wbDetailEffort").value || 3),
      confidence: Number(document.getElementById("wbDetailConfidence").value || 4),
      urgency: Number(document.getElementById("wbDetailUrgency").value || 3),
      related_urls: urls,
      related_keywords: kws,
      source_finding: document.getElementById("wbDetailFinding").value.trim(),
      completion_notes: document.getElementById("wbDetailNotes").value.trim(),
      force_status: true,
      actor: "HUMAN_OPERATOR_WEB_UI",
    };

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(tid)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        toast(
          tx("Save failed: {err}", "خطا در ذخیره: {err}", { err: data.detail || res.status }),
          "error"
        );
        return;
      }
      toast(tx("✅ Task changes saved.", "✅ تغییرات تسک ذخیره شد."), "success");
      document.getElementById("wbTaskDetailModal").classList.remove("open");
      updateUrlParams({ tenant: slug, tab: "workboard", task: null }, true);
      loadWorkboardV2(false);
    } catch (e) {
      toast(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }), "error");
    }
  }

  async function submitCreateTask() {
    const slug = activeTenant();
    if (!slug) return;
    const title = (document.getElementById("wbNewTitle").value || "").trim();
    if (title.length < 2) {
      toast(tx("Please enter a task title.", "لطفاً عنوان تسک را وارد کنید."), "warning");
      return;
    }
    const payload = {
      title,
      description: (document.getElementById("wbNewDesc").value || "").trim(),
      category: (document.getElementById("wbNewCategory").value || "TECHNICAL_SEO").trim(),
      priority: document.getElementById("wbNewPriority").value || "MEDIUM",
      owner: (document.getElementById("wbNewOwner").value || "UNASSIGNED").trim(),
      due_date: (document.getElementById("wbNewDueDate").value || "").trim() || null,
      impact: Number(document.getElementById("wbNewImpact").value || 3),
      effort: Number(document.getElementById("wbNewEffort").value || 3),
      confidence: Number(document.getElementById("wbNewConfidence").value || 4),
      urgency: Number(document.getElementById("wbNewUrgency").value || 3),
      related_urls: (document.getElementById("wbNewUrls").value || "").split(/\r?\n/).map(s => s.trim()).filter(Boolean),
      related_keywords: (document.getElementById("wbNewKeywords").value || "").split(",").map(s => s.trim()).filter(Boolean),
      actor: "HUMAN_OPERATOR_WEB_UI",
    };

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        toast(
          tx("Failed to create task: {err}", "خطا در ایجاد تسک: {err}", { err: data.detail || res.status }),
          "error"
        );
        return;
      }
      toast(
        tx("✅ New task ({id}) created.", "✅ تسک جدید ({id}) ساخته شد.", { id: data.task?.task_id || "" }),
        "success"
      );
      document.getElementById("wbCreateTaskModal").classList.remove("open");
      document.getElementById("wbNewTitle").value = "";
      document.getElementById("wbNewDesc").value = "";
      loadWorkboardV2(true);
    } catch (e) {
      toast(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }), "error");
    }
  }

  async function applyBulkUpdate() {
    if (!WB.selectedIds.size) return;
    const slug = activeTenant();
    if (!slug) return;
    const payload = {
      task_ids: Array.from(WB.selectedIds),
      status: document.getElementById("wbBulkStatus").value || null,
      priority: document.getElementById("wbBulkPriority").value || null,
      owner: (document.getElementById("wbBulkOwner").value || "").trim() || null,
      due_date: (document.getElementById("wbBulkDue").value || "").trim() || null,
      actor: "HUMAN_OPERATOR_WEB_UI",
    };
    if (!payload.status && !payload.priority && !payload.owner && !payload.due_date) {
      toast(
        tx("Select at least one field for bulk update.", "حداقل یک فیلد برای تغییر گروهی انتخاب کنید."),
        "warning"
      );
      return;
    }
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/bulk`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        toast(tx("Error: {msg}", "خطا: {msg}", { msg: data.detail || res.status }), "error");
        return;
      }
      const updatedNum = Number(data.updated_count || 0);
      toast(
        updatedNum === 1
          ? tx("✅ Updated {count} selected task.", "✅ {count} تسک انتخاب‌شده به‌روزرسانی شد.", { count: fmtNum(updatedNum) })
          : tx("✅ Updated {count} selected tasks.", "✅ {count} تسک انتخاب‌شده به‌روزرسانی شد.", { count: fmtNum(updatedNum) }),
        "success"
      );
      WB.selectedIds.clear();
      renderBulkToolbar();
      loadWorkboardV2(false);
    } catch (e) {
      toast(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }), "error");
    }
  }

  // ── All-Clients Executive Overview ───────────────────────────────────────
  function renderAllClientsOverview(data) {
    const wrap = document.getElementById("allClientsContainer");
    if (!wrap || !data) return;
    const clients = data.clients || [];
    const kpiEl = document.getElementById("allClientsStatsGrid");
    if (kpiEl) {
      kpiEl.innerHTML = `
        <div class="stat-card"><div class="stat-header"><span class="stat-title">${esc(tx("Active Clients", "کلاینت‌های فعال"))}</span><span>🏢</span></div><div class="stat-value">${esc(fmtNum(data.total_clients))}</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-title">${esc(tx("Total SEO Tasks", "کل تسک‌های سئو"))}</span><span>📋</span></div><div class="stat-value">${esc(fmtNum(data.total_tasks_all_clients))}</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-title">${esc(tx("In Progress", "در حال انجام"))}</span><span>⚡</span></div><div class="stat-value" style="color:#60a5fa;">${esc(fmtNum(data.total_in_progress))}</div></div>
        <div class="stat-card"><div class="stat-header"><span class="stat-title">${esc(tx("Overdue / Anomalies", "عقب‌افتاده / آنومالی"))}</span><span>⚠️</span></div><div class="stat-value" style="color:var(--accent-danger);">${esc(fmtNum(data.total_overdue))} / ${esc(fmtNum(data.total_anomalies))}</div></div>
      `;
    }
    if (!clients.length) {
      wrap.innerHTML = `<p style="padding:20px; color:var(--text-muted);">${esc(tx("No production clients found.", "کلاینت Production یافت نشد."))}</p>`;
      return;
    }
    wrap.innerHTML = `
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${esc(tx("Client / Domain", "کلاینت / دامنه"))}</th>
              <th>${esc(tx("Total Tasks", "کل تسک‌ها"))}</th>
              <th>${esc(tx("Backlog", "Backlog"))}</th>
              <th>${esc(tx("In Progress", "در حال انجام"))}</th>
              <th>${esc(tx("Completed", "تکمیل‌شده"))}</th>
              <th>${esc(tx("Overdue", "عقب‌افتاده"))}</th>
              <th>${esc(tx("Open Anomalies", "آنومالی باز"))}</th>
              <th>${esc(tx("Latest Report", "آخرین گزارش"))}</th>
              <th>${esc(tx("Actions", "عملیات"))}</th>
            </tr>
          </thead>
          <tbody>
            ${clients.map(c => `
              <tr>
                <td><strong>${esc(c.brand_name)}</strong><div style="font-size:0.75rem; color:var(--text-muted);">${esc(c.tenant_slug)} · ${esc(c.primary_domain || "—")}</div></td>
                <td><strong>${esc(fmtNum(c.total_tasks))}</strong></td>
                <td>${esc(fmtNum(c.backlog_count))}</td>
                <td style="color:#60a5fa;">${esc(fmtNum(c.in_progress_count))}</td>
                <td style="color:var(--accent-success);">${esc(fmtNum(c.completed_count))}</td>
                <td style="color:${c.overdue_tasks ? "var(--accent-danger)" : "inherit"};">${esc(fmtNum(c.overdue_tasks))}</td>
                <td>${esc(fmtNum(c.active_anomalies_count))}</td>
                <td>${esc(c.latest_report || "—")}</td>
                <td>
                  <button class="btn btn-primary btn-sm" onclick="window._jumpToClientWorkboard('${esc(c.tenant_slug)}')">${esc(tx("Open Workboard", "باز کردن Workboard"))}</button>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  async function loadAllClientsOverview() {
    const wrap = document.getElementById("allClientsContainer");
    if (!wrap) return;
    wrap.innerHTML = `<p style="padding:20px; color:var(--text-muted);">${esc(tx("Loading all clients overview...", "در حال بارگذاری وضعیت تمام کلاینت‌ها..."))}</p>`;
    try {
      const res = await fetch("/api/v1/tasks/all-clients", { cache: "no-store" });
      const data = await res.json();
      WB.lastAllClientsData = data;
      renderAllClientsOverview(data);
    } catch (e) {
      WB.lastAllClientsData = null;
      wrap.innerHTML = `<p style="color:var(--accent-danger);">${esc(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }))}</p>`;
    }
  }
  window.loadAllClientsOverview = loadAllClientsOverview;

  window._jumpToClientWorkboard = function (slug) {
    resetTenantState(slug);
    const sel = document.getElementById("tenantSelect");
    if (sel) {
      sel.value = slug;
      sel.dispatchEvent(new Event("change"));
    }
    if (window.State) window.State.activeTenant = slug;
    activateTab("workboard", true);
  };

  // ── Real Backend Views (SEO Overview, Logs, AI Operations, System Health) ─
  function renderRealSeoOverview(d, slug) {
    const el = document.getElementById("seoOverviewBody");
    if (!el || !d) return;
    const m = d.metrics || {};
    el.innerHTML = `
      <div class="stats-grid" style="margin-bottom:16px;">
        <div class="stat-card"><div class="stat-title">${esc(tx("Keyword Mappings", "مپینگ کلمات کلیدی"))}</div><div class="stat-value">${esc(fmtNum(m.total_keyword_mappings?.value ?? 0))}</div><div class="stat-meta">${esc(tx("Unassigned: {count}", "بدون صفحه: {count}", { count: fmtNum(m.unassigned_mappings?.value ?? 0) }))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Technical Findings", "یافته‌های فنی"))}</div><div class="stat-value">${esc(fmtNum(m.technical_findings_count?.value ?? 0))}</div><div class="stat-meta">${esc(tx("Indexability: {count}", "ایندکس‌پذیری: {count}", { count: fmtNum(m.indexability_issues_count?.value ?? 0) }))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Active Anomalies", "آنومالی‌های فعال"))}</div><div class="stat-value" style="color:var(--accent-warning);">${esc(fmtNum(m.active_anomalies_count?.value ?? 0))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Overdue Tasks", "تسک‌های عقب‌افتاده"))}</div><div class="stat-value" style="color:var(--accent-danger);">${esc(fmtNum(m.overdue_tasks_count?.value ?? 0))}</div></div>
      </div>
      <div class="panel">
        <div class="panel-header"><h3>${esc(tx("Highest-Score Tasks", "تسک‌های با بالاترین Score"))}</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>${esc(tx("ID", "شناسه"))}</th><th>${esc(tx("Title", "عنوان"))}</th><th>${esc(tx("Status", "وضعیت"))}</th><th>${esc(tx("Score", "Score"))}</th><th>${esc(tx("Actions", "عملیات"))}</th></tr></thead>
            <tbody>
              ${(d.critical_tasks || []).map(t => `
                <tr>
                  <td><code>${esc(t.task_id)}</code></td>
                  <td>${esc(t.title)}</td>
                  <td>${esc(getStatusLabel(t.status))}</td>
                  <td><strong>${esc(fmtDec(Number(t.score || 0), 1))}</strong></td>
                  <td><button class="btn btn-secondary btn-sm" onclick="window._jumpToTask('${esc(slug)}','${esc(t.task_id)}')">${esc(tx("View", "مشاهده"))}</button></td>
                </tr>
              `).join("") || `<tr><td colspan="5" style="text-align:center;">${esc(tx("No records found", "موردی ثبت نشده"))}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  async function loadRealSeoOverview() {
    const el = document.getElementById("seoOverviewBody");
    if (!el) return;
    const slug = activeTenant();
    if (!slug) return;
    const reqId = WB.requestSeq;
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/overview`, { cache: "no-store" });
      const d = await res.json();
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      if (!res.ok) {
        WB.lastSeoOverviewData = null;
        el.innerHTML = `<p>${esc(tx("No data available ({status})", "داده موجود نیست ({status})", { status: res.status }))}</p>`;
        return;
      }
      WB.lastSeoOverviewData = { data: d, slug };
      renderRealSeoOverview(d, slug);
    } catch (e) {
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastSeoOverviewData = null;
      el.innerHTML = `<p>${esc(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }))}</p>`;
    }
  }

  window._jumpToTask = function (slug, taskId) {
    activateTab("workboard", false);
    setTimeout(() => openTaskDetail(taskId), 200);
  };

  function renderRealLogsView(ch, au) {
    const el = document.getElementById("logsViewBody");
    if (!el || !ch || !au) return;
    el.innerHTML = `
      <div class="panel" style="margin-bottom:16px;">
        <div class="panel-header"><h3>${esc(tx("Task & Entity Change History ({count})", "تاریخچه تغییرات تسک‌ها و اشیا ({count})", { count: fmtNum(ch.total || 0) }))}</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>${esc(tx("Time", "زمان"))}</th><th>${esc(tx("Event Type", "نوع رویداد"))}</th><th>${esc(tx("ID", "شناسه"))}</th><th>${esc(tx("Actor", "عامل"))}</th><th>${esc(tx("Details", "جزئیات"))}</th></tr></thead>
            <tbody>
              ${(ch.changes || []).slice(0, 25).map(c => `
                <tr>
                  <td>${esc(fmtDateTime(c.timestamp))}</td>
                  <td><code>${esc(c.event_type)}</code></td>
                  <td><code>${esc(c.object_id)}</code></td>
                  <td>${esc(c.actor)}</td>
                  <td style="font-size:0.78rem;">${esc(JSON.stringify(c.new_value || {})).slice(0, 140)}</td>
                </tr>
              `).join("") || `<tr><td colspan="5" style="text-align:center;">${esc(tx("No events recorded", "رویدادی ثبت نشده"))}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-header"><h3>${esc(tx("System Audit Log ({count})", "لاگ ممیزی سیستم ({count})", { count: fmtNum(au.total || 0) }))}</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>${esc(tx("Time", "زمان"))}</th><th>${esc(tx("Action", "عملیات"))}</th><th>${esc(tx("Actor", "عامل"))}</th><th>${esc(tx("Status", "وضعیت"))}</th></tr></thead>
            <tbody>
              ${(au.logs || []).slice(0, 25).map(l => `
                <tr><td>${esc(fmtDateTime(l.timestamp))}</td><td><code>${esc(l.action)}</code></td><td>${esc(l.actor)}</td><td>${esc(l.status)}</td></tr>
              `).join("") || `<tr><td colspan="4" style="text-align:center;">${esc(tx("No records found", "موردی ثبت نشده"))}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  async function loadRealLogsView() {
    const el = document.getElementById("logsViewBody");
    if (!el) return;
    const slug = activeTenant();
    if (!slug) return;
    const reqId = WB.requestSeq;
    try {
      const [chRes, auRes] = await Promise.all([
        fetch(`/api/v1/logs/changes?tenant_slug=${encodeURIComponent(slug)}&limit=40`),
        fetch(`/api/v1/logs/audit?tenant_slug=${encodeURIComponent(slug)}&limit=40`),
      ]);
      const ch = await chRes.json();
      const au = await auRes.json();
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastLogsData = { ch, au };
      renderRealLogsView(ch, au);
    } catch (e) {
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastLogsData = null;
      el.innerHTML = `<p>${esc(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }))}</p>`;
    }
  }

  function renderRealAiOpsView(d) {
    const el = document.getElementById("aiOpsViewBody");
    if (!el || !d) return;
    const s = d.summary || {};
    el.innerHTML = `
      <div class="stats-grid" style="margin-bottom:16px;">
        <div class="stat-card"><div class="stat-title">${esc(tx("Total Logged Operations", "کل عملیات ثبت‌شده"))}</div><div class="stat-value">${esc(fmtNum(s.total_logged_operations || 0))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Successful", "موفق"))}</div><div class="stat-value" style="color:var(--accent-success);">${esc(fmtNum(s.successful_operations || 0))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Failed", "ناموفق"))}</div><div class="stat-value" style="color:var(--accent-danger);">${esc(fmtNum(s.failed_operations || 0))}</div></div>
      </div>
      <div class="panel">
        <div class="panel-header"><h3>${esc(tx("Agent & MCP Tool Operations Log", "گزارش عملیات ایجنت‌ها و ابزارهای MCP"))}</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>${esc(tx("Time", "زمان"))}</th><th>${esc(tx("Actor", "عامل"))}</th><th>${esc(tx("Action", "عملیات"))}</th><th>${esc(tx("Status", "وضعیت"))}</th></tr></thead>
            <tbody>
              ${(d.operations || []).slice(0, 30).map(o => `
                <tr><td>${esc(fmtDateTime(o.timestamp))}</td><td>${esc(o.actor)}</td><td><code>${esc(o.action)}</code></td><td>${esc(o.status)}</td></tr>
              `).join("") || `<tr><td colspan="4" style="text-align:center;">${esc(tx("No operations recorded", "عملیاتی ثبت نشده"))}</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  async function loadRealAiOpsView() {
    const el = document.getElementById("aiOpsViewBody");
    if (!el) return;
    const slug = activeTenant();
    if (!slug) return;
    const reqId = WB.requestSeq;
    try {
      const res = await fetch(`/api/v1/ai-operations?tenant_slug=${encodeURIComponent(slug)}&limit=50`);
      const d = await res.json();
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastAiOpsData = d;
      renderRealAiOpsView(d);
    } catch (e) {
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastAiOpsData = null;
      el.innerHTML = `<p>${esc(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }))}</p>`;
    }
  }

  function renderRealSystemHealthView(d, slug) {
    const el = document.getElementById("systemHealthViewBody");
    if (!el || !d) return;
    const gdb = d.global_database || {};
    const tdb = d.tenant_database || {};
    const guards = d.security_guards || {};
    const totalSkills = d.skills_summary?.total_skills;
    el.innerHTML = `
      <div class="stats-grid" style="margin-bottom:16px;">
        <div class="stat-card"><div class="stat-title">${esc(tx("Global Database", "دیتابیس مرکزی"))}</div><div class="stat-value">${esc(gdb.journal_mode || "—")}</div><div class="stat-meta">${esc(tx("{tables} tables · {kb} KB", "{tables} جدول · {kb} KB", { tables: fmtNum(gdb.tables_count || 0), kb: fmtNum(Math.round((gdb.size_bytes || 0) / 1024)) }))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Client Database ({slug})", "دیتابیس کلاینت ({slug})", { slug }))}</div><div class="stat-value">${esc(tdb.exists ? tx("Connected", "متصل") : tx("Missing", "ندارد"))}</div><div class="stat-meta">${esc(tx("Tasks: {tasks} · Keywords: {keywords}", "تسک‌ها: {tasks} · کلمات: {keywords}", { tasks: fmtNum(tdb.row_counts?.seo_tasks ?? 0), keywords: fmtNum(tdb.row_counts?.keywords_bank ?? 0) }))}</div></div>
        <div class="stat-card"><div class="stat-title">${esc(tx("Installed Skills", "مهارت‌های نصب‌شده"))}</div><div class="stat-value">${esc(totalSkills !== undefined && totalSkills !== null ? fmtNum(totalSkills) : "—")}</div><div class="stat-meta">Immutable Guard: ${esc(guards.immutable_skills_guard?.status || "—")}</div></div>
        <div class="stat-card"><div class="stat-title">Pre-Tool Hook</div><div class="stat-value" style="font-size:1rem;">${esc(guards.pre_tool_guard?.status || "—")}</div></div>
      </div>
    `;
  }

  async function loadRealSystemHealthView() {
    const el = document.getElementById("systemHealthViewBody");
    if (!el) return;
    const slug = activeTenant();
    if (!slug) return;
    const reqId = WB.requestSeq;
    try {
      const res = await fetch(`/api/v1/system-health?tenant_slug=${encodeURIComponent(slug)}`);
      const d = await res.json();
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastSystemHealthData = { data: d, slug };
      renderRealSystemHealthView(d, slug);
    } catch (e) {
      if (reqId !== WB.requestSeq || activeTenant() !== slug) return;
      WB.lastSystemHealthData = null;
      el.innerHTML = `<p>${esc(tx("Error: {msg}", "خطا: {msg}", { msg: e.message }))}</p>`;
    }
  }

  function syncTechHitaButtonLabel() {
    const btn = document.getElementById("techHitaHandoffBtn");
    if (btn) {
      btn.textContent = tx(
        "🎙️ Send Technical Findings to External Tracker",
        "🎙️ ارسال مشکلات فنی به ابزار مدیریت کار"
      );
    }
  }

  function rerenderLocalizedUI() {
    syncTechHitaButtonLabel();
    if (WB.lastData) {
      renderWorkboardHeaderAndStats(WB.lastData);
      populateFacetSelects(WB.lastData.facets || {});
      renderBulkToolbar();
      if (WB.viewMode === "kanban") {
        renderKanbanView(WB.lastData);
      } else {
        renderListView(WB.lastData);
      }
      renderPagination(WB.lastData);
    }
    if (WB.activeTask) {
      const modal = document.getElementById("wbTaskDetailModal");
      if (modal && modal.classList.contains("open")) {
        const idEl = document.getElementById("wbDetailId");
        if (idEl) {
          idEl.textContent = `${WB.activeTask.task_id} · ${tx("Score", "Score")}: ${fmtDec(Number(WB.activeTask.score || 0), 1)}`;
        }
        renderTaskDetailHistory(WB.activeTaskHistory || []);
      }
    }
    if (WB.lastAllClientsData) renderAllClientsOverview(WB.lastAllClientsData);
    if (WB.lastSeoOverviewData) renderRealSeoOverview(WB.lastSeoOverviewData.data, WB.lastSeoOverviewData.slug);
    if (WB.lastLogsData) renderRealLogsView(WB.lastLogsData.ch, WB.lastLogsData.au);
    if (WB.lastAiOpsData) renderRealAiOpsView(WB.lastAiOpsData);
    if (WB.lastSystemHealthData) renderRealSystemHealthView(WB.lastSystemHealthData.data, WB.lastSystemHealthData.slug);
  }

  // ── Unified Tab Switcher + Deep-Link Hydration ───────────────────────────
  function activateTab(tabName, pushUrl = true) {
    document.querySelectorAll(".nav-item").forEach(n => {
      n.classList.toggle("active", n.getAttribute("data-tab") === tabName);
    });
    document.querySelectorAll(".view-section").forEach(sec => {
      sec.classList.toggle("active", sec.id === `view-${tabName}`);
    });
    if (window.State) window.State.activeTab = tabName;
    if (pushUrl) updateUrlParams({ tenant: activeTenant(), tab: tabName, task: null });

    if (tabName === "workboard") loadWorkboardV2(false);
    else if (tabName === "all_clients") loadAllClientsOverview();
    else if (tabName === "seo_overview") loadRealSeoOverview();
    else if (tabName === "logs") loadRealLogsView();
    else if (tabName === "ai_operations") loadRealAiOpsView();
    else if (tabName === "system_health") loadRealSystemHealthView();
  }

  function wireControls() {
    // Intercept nav clicks for new tabs + workboard + URL state sync
    document.querySelectorAll(".nav-item").forEach(item => {
      item.addEventListener("click", () => {
        const tab = item.getAttribute("data-tab");
        if (!tab) return;
        updateUrlParams({ tenant: activeTenant(), tab, task: null });
        if (["workboard", "all_clients", "seo_overview", "logs", "ai_operations", "system_health"].includes(tab)) {
          setTimeout(() => activateTab(tab, false), 15);
        }
      });
    });

    // Tenant change resets cached state and reloads active v2 view
    const tenantSel = document.getElementById("tenantSelect");
    if (tenantSel) {
      tenantSel.addEventListener("change", () => {
        resetTenantState(tenantSel.value);
        const curTab = (window.State && window.State.activeTab) || "dashboard";
        updateUrlParams({ tenant: tenantSel.value, tab: curTab, task: null });
        if (["workboard", "seo_overview", "logs", "ai_operations", "system_health"].includes(curTab)) {
          setTimeout(() => activateTab(curTab, false), 30);
        }
      });
    }

    // View mode toggle (List / Kanban)
    const btnList = document.getElementById("wbModeListBtn");
    const btnKanban = document.getElementById("wbModeKanbanBtn");
    if (btnList) btnList.addEventListener("click", () => {
      WB.viewMode = "list";
      btnList.classList.add("btn-primary"); btnList.classList.remove("btn-secondary");
      if (btnKanban) { btnKanban.classList.remove("btn-primary"); btnKanban.classList.add("btn-secondary"); }
      if (WB.lastData) renderListView(WB.lastData); else loadWorkboardV2(false);
    });
    if (btnKanban) btnKanban.addEventListener("click", () => {
      WB.viewMode = "kanban";
      btnKanban.classList.add("btn-primary"); btnKanban.classList.remove("btn-secondary");
      if (btnList) { btnList.classList.remove("btn-primary"); btnList.classList.add("btn-secondary"); }
      if (WB.lastData) renderKanbanView(WB.lastData); else loadWorkboardV2(false);
    });

    // Filters
    let searchTimer = null;
    const searchEl = document.getElementById("wbSearchInput");
    if (searchEl) searchEl.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { WB.search = searchEl.value.trim(); loadWorkboardV2(true); }, 250);
    });
    const bindSelect = (id, key) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("change", () => { WB[key] = el.value; loadWorkboardV2(true); });
    };
    bindSelect("wbFilterStatus", "status");
    bindSelect("wbFilterPriority", "priority");
    bindSelect("wbFilterCategory", "category");
    bindSelect("wbFilterOwner", "owner");
    bindSelect("wbSortBy", "sortBy");
    const pageSizeEl = document.getElementById("wbPageSize");
    if (pageSizeEl) pageSizeEl.addEventListener("change", () => { WB.pageSize = Number(pageSizeEl.value || 50); loadWorkboardV2(true); });
    const ovEl = document.getElementById("wbFilterOverdue");
    if (ovEl) ovEl.addEventListener("change", () => { WB.overdueOnly = ovEl.checked; loadWorkboardV2(true); });

    const selAll = document.getElementById("wbSelectAll");
    if (selAll) selAll.addEventListener("change", () => {
      document.querySelectorAll(".wb-chk").forEach(cb => {
        cb.checked = selAll.checked;
        const tid = cb.getAttribute("data-tid");
        if (selAll.checked) WB.selectedIds.add(tid); else WB.selectedIds.delete(tid);
      });
      renderBulkToolbar();
    });

    // Buttons & Modals
    const bindClick = (id, fn) => { const el = document.getElementById(id); if (el) el.addEventListener("click", fn); };
    bindClick("wbBtnNewTask", () => document.getElementById("wbCreateTaskModal")?.classList.add("open"));
    bindClick("wbBtnSubmitNew", submitCreateTask);
    bindClick("wbBtnSaveDetail", saveTaskDetail);
    bindClick("wbBtnDetailHita", () => WB.activeTask && window.handoffTaskToHita(WB.activeTask.task_id));
    bindClick("wbBtnCopyDeepLink", () => {
      if (!WB.activeTask) return;
      const link = buildDeepLink(activeTenant(), "workboard", WB.activeTask.task_id);
      navigator.clipboard?.writeText(link).catch(() => {});
      toast(tx("🔗 Direct link copied: {link}", "🔗 لینک مستقیم کپی شد: {link}", { link }), "success");
    });
    bindClick("wbBtnBulkApply", applyBulkUpdate);
    bindClick("wbBtnBulkClear", () => { WB.selectedIds.clear(); renderBulkToolbar(); loadWorkboardV2(false); });

    // Close handlers for new modals
    document.querySelectorAll("#wbCreateTaskModal [data-close], #wbTaskDetailModal [data-close]").forEach(btn => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-close");
        if (targetId) document.getElementById(targetId)?.classList.remove("open");
        if (targetId === "wbTaskDetailModal") updateUrlParams({ tenant: activeTenant(), tab: "workboard", task: null }, true);
      });
    });

    // Add external tracker handoff button into Technical Findings header
    const techHeader = document.querySelector("#view-technical .view-header");
    if (techHeader && !document.getElementById("techHitaHandoffBtn")) {
      const btn = document.createElement("button");
      btn.id = "techHitaHandoffBtn";
      btn.className = "btn btn-primary btn-sm";
      btn.addEventListener("click", () => {
        const slug = activeTenant();
        sendToHita({
          tenant_slug: slug,
          source_type: "technical_findings",
          selected_context: tx(
            "Review technical & crawl findings for project {slug}",
            "بررسی مشکلات فنی و Crawl پروژه {slug}",
            { slug }
          ),
          page_url: buildDeepLink(slug, "technical"),
        }, false);
      });
      techHeader.appendChild(btn);
      syncTechHitaButtonLabel();
    }

    // Override legacy loadWorkboard so refreshBtn & app.js always use v2
    window.loadWorkboard = () => loadWorkboardV2(false);

    // Live language switching without page reload
    if (window.SerpTectI18n && typeof window.SerpTectI18n.onLangChange === "function") {
      window.SerpTectI18n.onLangChange(() => {
        rerenderLocalizedUI();
      });
    } else {
      window.addEventListener("serptect:langchange", () => {
        rerenderLocalizedUI();
      });
    }

    // Apply URL deep-link on initial page load (after app.js fetches tenants)
    const applyInitialDeepLink = () => {
      const qs = new URLSearchParams(window.location.search);
      const qTenant = qs.get("tenant");
      const qTab = qs.get("tab");
      const qTask = qs.get("task");
      if (qTenant) {
        const sel = document.getElementById("tenantSelect");
        if (sel && Array.from(sel.options).some(o => o.value === qTenant)) {
          if (WB.lastTenantSlug && WB.lastTenantSlug !== qTenant) {
            resetTenantState(qTenant);
          }
          sel.value = qTenant;
          if (window.State) window.State.activeTenant = qTenant;
        }
      }
      if (qTab) {
        activateTab(qTab, false);
      }
      if (qTask) {
        setTimeout(() => openTaskDetail(qTask), 450);
      }
    };

    setTimeout(applyInitialDeepLink, 650);

    // Browser Back / Forward support
    window.addEventListener("popstate", () => {
      const qs = new URLSearchParams(window.location.search);
      const qTenant = qs.get("tenant");
      const qTab = qs.get("tab") || "dashboard";
      const qTask = qs.get("task");
      if (qTenant && window.State) {
        if (WB.lastTenantSlug !== qTenant) {
          resetTenantState(qTenant);
        }
        window.State.activeTenant = qTenant;
        const sel = document.getElementById("tenantSelect");
        if (sel) sel.value = qTenant;
      }
      activateTab(qTab, false);
      if (qTask) setTimeout(() => openTaskDetail(qTask), 250);
      else document.getElementById("wbTaskDetailModal")?.classList.remove("open");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireControls);
  } else {
    wireControls();
  }
})();
