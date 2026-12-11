/* ==========================================================================
   SerpTect — Workboard v2, All-Clients Overview, Deep-Linking & HITA Handoff
   Modular companion script loaded after app.js (preserves all existing views).
   ========================================================================== */
(function () {
  "use strict";

  const HITA_LOCAL_API = "http://127.0.0.1:8760";

  const STATUS_META = {
    BACKLOG:     { label: "صف شروع (Backlog)",    color: "#94a3b8", col: "backlog" },
    READY:       { label: "آماده اجرا (Ready)",   color: "#38bdf8", col: "ready" },
    IN_PROGRESS: { label: "در حال اقدام",         color: "#60a5fa", col: "in_progress" },
    IN_REVIEW:   { label: "در حال بازبینی",       color: "#f59e0b", col: "in_review" },
    BLOCKED:     { label: "مسدود (Blocked)",      color: "#ef4444", col: "blocked" },
    COMPLETED:   { label: "تکمیل شده",            color: "#10b981", col: "completed" },
    CANCELLED:   { label: "لغو / بایگانی",       color: "#64748b", col: "cancelled" },
  };

  const PRIO_BADGE = {
    CRITICAL: { label: "فوری (Critical)", cls: "prio-critical" },
    HIGH:     { label: "بالا (High)",     cls: "prio-high" },
    MEDIUM:   { label: "متوسط (Medium)",  cls: "prio-medium" },
    LOW:      { label: "پایین (Low)",     cls: "prio-low" },
  };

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
    lastData: null,
    activeTask: null,
  };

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
    return (sel && sel.value) || "demo_tenant";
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

  // ── HITA Context Handoff & Passive Active-Context Sync ───────────────────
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
          toast("✅ موضوع به HITA ارسال شد و آماده گفتگو یا ارجاع به Antigravity است.", "success");
        } else {
          toast(`⚠️ پاسخ HITA: ${data.error || res.status}`, "warning");
        }
      }
      return data;
    } catch (err) {
      if (!silent) {
        toast("⚠️ HITA AI روی پورت 8760 در دسترس نیست (مطمئن شوید برنامه HITA روشن است).", "warning");
      }
      return { ok: false, error: String(err) };
    }
  }
  window.sendToHita = sendToHita;

  // ── Workboard v2 Loader ──────────────────────────────────────────────────
  async function loadWorkboardV2(resetPage = false) {
    if (resetPage) WB.page = 1;
    const slug = activeTenant();
    if (!slug) return;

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
      if (data.status !== "SUCCESS") {
        toast("خطا در دریافت تسک‌های پروژه", "error");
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
      toast(`خطا در ارتباط با API تسک‌ها: ${e.message}`, "error");
    }
  }
  window.loadWorkboardV2 = loadWorkboardV2;

  function renderWorkboardHeaderAndStats(data) {
    const sc = data.status_counts || {};
    const pill = document.getElementById("workboardSummaryPill");
    if (pill) {
      pill.textContent = `پیشرفت: ${data.completion_percentage}% (${sc.COMPLETED || 0} از ${data.total_tasks} تسک)`;
    }
    const grid = document.getElementById("workboardStatsGrid");
    if (!grid) return;
    grid.innerHTML = `
      <div class="stat-card" onclick="window._wbQuickFilter('')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">کل تسک‌های کلاینت</span><span class="stat-icon">📋</span></div>
        <div class="stat-value">${data.total_tasks}</div>
        <div class="stat-meta">صفحه ${data.page} از ${data.total_pages} (فیلترشده: ${data.filtered_count})</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('BACKLOG')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">صف شروع (Backlog)</span><span class="stat-icon">🗂️</span></div>
        <div class="stat-value" style="color:#94a3b8;">${sc.BACKLOG || 0}</div>
        <div class="stat-meta">آماده اجرا (Ready): ${sc.READY || 0}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('IN_PROGRESS')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">در حال انجام</span><span class="stat-icon">⚡</span></div>
        <div class="stat-value" style="color:#60a5fa;">${sc.IN_PROGRESS || 0}</div>
        <div class="stat-meta">در بازبینی (In Review): ${sc.IN_REVIEW || 0}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('OVERDUE')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">عقب‌افتاده / مسدود</span><span class="stat-icon">⚠️</span></div>
        <div class="stat-value" style="color:var(--accent-danger);">${data.overdue_count || 0}</div>
        <div class="stat-meta">مسدود (Blocked): ${sc.BLOCKED || 0}</div>
      </div>
      <div class="stat-card" onclick="window._wbQuickFilter('COMPLETED')" style="cursor:pointer;">
        <div class="stat-header"><span class="stat-title">تکمیل شده</span><span class="stat-icon">✅</span></div>
        <div class="stat-value" style="color:var(--accent-success);">${sc.COMPLETED || 0}</div>
        <div class="stat-meta">لغو/بایگانی: ${sc.CANCELLED || 0}</div>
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
      catSel.innerHTML = `<option value="">همه دسته‌بندی‌ها (${cats.length})</option>` +
        cats.map(c => `<option value="${esc(c)}" ${c === cur ? "selected" : ""}>${esc(c)}</option>`).join("");
    }
    const ownSel = document.getElementById("wbFilterOwner");
    if (ownSel) {
      const curO = WB.owner;
      const owners = facets.owners || [];
      ownSel.innerHTML = `<option value="">همه مسئولین</option>` +
        owners.map(o => `<option value="${esc(o)}" ${o === curO ? "selected" : ""}>${esc(o)}</option>`).join("");
    }
  }

  function renderBulkToolbar() {
    const bar = document.getElementById("wbBulkBar");
    const cnt = document.getElementById("wbBulkCount");
    if (!bar) return;
    if (WB.selectedIds.size > 0) {
      bar.style.display = "flex";
      if (cnt) cnt.textContent = `${WB.selectedIds.size} تسک انتخاب‌شده`;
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
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:28px; color:var(--text-muted);">هیچ تسکی با این فیلتر یافت نشد.</td></tr>`;
      return;
    }

    tbody.innerHTML = tasks.map(t => {
      const checked = WB.selectedIds.has(t.task_id) ? "checked" : "";
      const stKey = (t.status || "BACKLOG").toUpperCase();
      const stMeta = STATUS_META[stKey] || STATUS_META.BACKLOG;
      const prKey = (t.priority || "MEDIUM").toUpperCase();
      const prMeta = PRIO_BADGE[prKey] || PRIO_BADGE.MEDIUM;
      const dueHtml = t.due_date
        ? `<span class="${t.is_overdue ? "wb-overdue-pill" : ""}">${esc(t.due_date)}${t.is_overdue ? " ⚠️" : ""}</span>`
        : `<span style="color:var(--text-muted);">—</span>`;
      const urlCount = (t.related_urls || []).length;
      const kwCount = (t.related_keywords || []).length;
      const metaChips = [
        urlCount ? `🔗 ${urlCount}` : "",
        kwCount ? `🔑 ${kwCount}` : "",
        (t.dependencies || []).length ? `⛓️ ${t.dependencies.length}` : "",
      ].filter(Boolean).join(" ");

      return `
        <tr class="wb-row ${t.is_overdue ? "wb-row-overdue" : ""}">
          <td><input type="checkbox" class="wb-chk" data-tid="${esc(t.task_id)}" ${checked}></td>
          <td>
            <div class="wb-title-link" onclick="window.openTaskDetail('${esc(t.task_id)}')">${esc(t.title)}</div>
            <div class="wb-sub-meta"><code>${esc(t.task_id)}</code> ${metaChips ? `· ${metaChips}` : ""}</div>
          </td>
          <td><span class="wb-cat-chip">${esc(t.category)}</span></td>
          <td><span class="wb-prio-badge ${prMeta.cls}">${prMeta.label}</span></td>
          <td><strong>${Number(t.score || 0).toFixed(1)}</strong></td>
          <td>
            <select class="wb-inline-status" data-tid="${esc(t.task_id)}" style="border-color:${stMeta.color};">
              ${Object.entries(STATUS_META).map(([k, v]) => `<option value="${k}" ${k === stKey ? "selected" : ""}>${v.label}</option>`).join("")}
            </select>
          </td>
          <td>${esc(t.owner || "UNASSIGNED")}</td>
          <td>${dueHtml}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" onclick="window.openTaskDetail('${esc(t.task_id)}')" title="جزئیات و ویرایش">جزئیات</button>
            <button class="btn btn-primary btn-sm" onclick="window.handoffTaskToHita('${esc(t.task_id)}')" title="ارسال به HITA">ارسال به HITA</button>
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
      if (countEl) countEl.textContent = String(sc[st] || 0);
      if (!cardsEl) return;
      const items = grouped[st] || [];
      if (!items.length) {
        cardsEl.innerHTML = `<p style="color:var(--text-muted); font-size:0.8rem; text-align:center; padding:16px 0;">در این صفحه تسکی نیست (کل: ${sc[st] || 0})</p>`;
        return;
      }
      cardsEl.innerHTML = items.map(t => {
        const prMeta = PRIO_BADGE[(t.priority || "MEDIUM").toUpperCase()] || PRIO_BADGE.MEDIUM;
        return `
          <div class="kanban-card ${t.is_overdue ? "wb-card-overdue" : ""}" onclick="window.openTaskDetail('${esc(t.task_id)}')">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:6px;">
              <span class="wb-prio-badge ${prMeta.cls}">${esc(t.priority)}</span>
              <span style="font-size:0.75rem; color:var(--text-muted);">Score: <strong>${Number(t.score || 0).toFixed(1)}</strong></span>
            </div>
            <div class="kanban-card-title">${esc(t.title)}</div>
            <div style="font-size:0.74rem; color:var(--text-muted); margin-top:6px; display:flex; justify-content:space-between;">
              <span>${esc(t.category)}</span>
              <span>${esc(t.due_date || "بدون ددلاین")}</span>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px; gap:6px;" onclick="event.stopPropagation();">
              <span style="font-size:0.72rem; color:#94a3b8;">👤 ${esc(t.owner || "UNASSIGNED")}</span>
              <button class="btn btn-primary btn-sm" style="padding:2px 8px; font-size:0.72rem;" onclick="window.handoffTaskToHita('${esc(t.task_id)}')">ارسال به HITA</button>
            </div>
          </div>
        `;
      }).join("");
    });
  }

  function renderPagination(data) {
    const el = document.getElementById("wbPagination");
    if (!el) return;
    el.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" ${data.page <= 1 ? "disabled" : ""} onclick="window._wbGoPage(${data.page - 1})">صفحه قبلی</button>
        <span style="font-size:0.84rem;">صفحه <strong>${data.page}</strong> از <strong>${data.total_pages}</strong> — نمایش ${data.tasks.length} از ${data.filtered_count} تسک (کل پروژه: ${data.total_tasks})</span>
        <button class="btn btn-secondary btn-sm" ${data.page >= data.total_pages ? "disabled" : ""} onclick="window._wbGoPage(${data.page + 1})">صفحه بعدی</button>
      </div>
    `;
  }

  window._wbGoPage = function (p) {
    WB.page = Math.max(1, p);
    loadWorkboardV2(false);
  };

  async function quickUpdateTaskStatus(taskId, newStatus) {
    const slug = activeTenant();
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(taskId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus, force_status: true, actor: "HUMAN_OPERATOR_WEB_UI" }),
      });
      const data = await res.json();
      if (!res.ok) {
        toast(`خطا در تغییر وضعیت: ${data.detail || res.status}`, "error");
        return;
      }
      toast(`وضعیت تسک ${taskId} به ${STATUS_META[newStatus]?.label || newStatus} تغییر کرد.`, "success");
      loadWorkboardV2(false);
    } catch (e) {
      toast(`خطای شبکه: ${e.message}`, "error");
    }
  }

  // ── Task Detail & Edit Modal ─────────────────────────────────────────────
  async function openTaskDetail(taskId) {
    const slug = activeTenant();
    updateUrlParams({ tenant: slug, tab: "workboard", task: taskId });
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/tasks/${encodeURIComponent(taskId)}`, { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || data.status !== "SUCCESS") {
        toast("تسک مورد نظر یافت نشد.", "error");
        return;
      }
      const t = data.task;
      WB.activeTask = t;

      // Passive active-context sync to HITA (silent, non-blocking)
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
      document.getElementById("wbDetailId").textContent = `${t.task_id} · Score: ${Number(t.score || 0).toFixed(1)}`;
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

      const histEl = document.getElementById("wbDetailHistory");
      const hist = data.history || [];
      if (histEl) {
        histEl.innerHTML = hist.length
          ? hist.map(h => `<div class="wb-hist-item"><strong>${esc(h.event_type)}</strong> · ${esc((h.timestamp || "").slice(0, 19))} · ${esc(h.actor)}<div style="font-size:0.75rem; color:var(--text-muted);">${esc(JSON.stringify(h.new_value || {}))}</div></div>`).join("")
          : `<p style="color:var(--text-muted); font-size:0.8rem;">هنوز تاریخچه تغییری ثبت نشده است.</p>`;
      }
      modal.classList.add("open");
    } catch (e) {
      toast(`خطا در خواندن جزئیات تسک: ${e.message}`, "error");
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
        toast(`خطا در ذخیره: ${data.detail || res.status}`, "error");
        return;
      }
      toast("✅ تغییرات تسک ذخیره شد.", "success");
      document.getElementById("wbTaskDetailModal").classList.remove("open");
      updateUrlParams({ tenant: slug, tab: "workboard", task: null }, true);
      loadWorkboardV2(false);
    } catch (e) {
      toast(`خطا: ${e.message}`, "error");
    }
  }

  async function submitCreateTask() {
    const slug = activeTenant();
    const title = (document.getElementById("wbNewTitle").value || "").trim();
    if (title.length < 2) {
      toast("لطفاً عنوان تسک را وارد کنید.", "warning");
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
        toast(`خطا در ایجاد تسک: ${data.detail || res.status}`, "error");
        return;
      }
      toast(`✅ تسک جدید (${data.task?.task_id}) ساخته شد.`, "success");
      document.getElementById("wbCreateTaskModal").classList.remove("open");
      document.getElementById("wbNewTitle").value = "";
      document.getElementById("wbNewDesc").value = "";
      loadWorkboardV2(true);
    } catch (e) {
      toast(`خطا: ${e.message}`, "error");
    }
  }

  async function applyBulkUpdate() {
    if (!WB.selectedIds.size) return;
    const slug = activeTenant();
    const payload = {
      task_ids: Array.from(WB.selectedIds),
      status: document.getElementById("wbBulkStatus").value || null,
      priority: document.getElementById("wbBulkPriority").value || null,
      owner: (document.getElementById("wbBulkOwner").value || "").trim() || null,
      due_date: (document.getElementById("wbBulkDue").value || "").trim() || null,
      actor: "HUMAN_OPERATOR_WEB_UI",
    };
    if (!payload.status && !payload.priority && !payload.owner && !payload.due_date) {
      toast("حداقل یک فیلد برای تغییر گروهی انتخاب کنید.", "warning");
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
        toast(`خطا: ${data.detail || res.status}`, "error");
        return;
      }
      toast(`✅ ${data.updated_count} تسک انتخاب‌شده به‌روزرسانی شد.`, "success");
      WB.selectedIds.clear();
      renderBulkToolbar();
      loadWorkboardV2(false);
    } catch (e) {
      toast(`خطا: ${e.message}`, "error");
    }
  }

  // ── All-Clients Executive Overview ───────────────────────────────────────
  async function loadAllClientsOverview() {
    const wrap = document.getElementById("allClientsContainer");
    if (!wrap) return;
    wrap.innerHTML = `<p style="padding:20px; color:var(--text-muted);">در حال بارگذاری وضعیت تمام کلاینت‌ها...</p>`;
    try {
      const res = await fetch("/api/v1/tasks/all-clients", { cache: "no-store" });
      const data = await res.json();
      const clients = data.clients || [];
      const kpiEl = document.getElementById("allClientsStatsGrid");
      if (kpiEl) {
        kpiEl.innerHTML = `
          <div class="stat-card"><div class="stat-header"><span class="stat-title">کلاینت‌های فعال</span><span>🏢</span></div><div class="stat-value">${data.total_clients}</div></div>
          <div class="stat-card"><div class="stat-header"><span class="stat-title">کل تسک‌های سئو</span><span>📋</span></div><div class="stat-value">${data.total_tasks_all_clients}</div></div>
          <div class="stat-card"><div class="stat-header"><span class="stat-title">در حال انجام</span><span>⚡</span></div><div class="stat-value" style="color:#60a5fa;">${data.total_in_progress}</div></div>
          <div class="stat-card"><div class="stat-header"><span class="stat-title">عقب‌افتاده / آنومالی</span><span>⚠️</span></div><div class="stat-value" style="color:var(--accent-danger);">${data.total_overdue} / ${data.total_anomalies}</div></div>
        `;
      }
      if (!clients.length) {
        wrap.innerHTML = `<p style="padding:20px; color:var(--text-muted);">کلاینت Production یافت نشد.</p>`;
        return;
      }
      wrap.innerHTML = `
        <div class="table-responsive">
          <table class="data-table">
            <thead>
              <tr>
                <th>کلاینت / دامنه</th>
                <th>کل تسک‌ها</th>
                <th>Backlog</th>
                <th>در حال انجام</th>
                <th>تکمیل‌شده</th>
                <th>عقب‌افتاده</th>
                <th>آنومالی باز</th>
                <th>آخرین گزارش</th>
                <th>عملیات</th>
              </tr>
            </thead>
            <tbody>
              ${clients.map(c => `
                <tr>
                  <td><strong>${esc(c.brand_name)}</strong><div style="font-size:0.75rem; color:var(--text-muted);">${esc(c.tenant_slug)} · ${esc(c.primary_domain || "—")}</div></td>
                  <td><strong>${c.total_tasks}</strong></td>
                  <td>${c.backlog_count}</td>
                  <td style="color:#60a5fa;">${c.in_progress_count}</td>
                  <td style="color:var(--accent-success);">${c.completed_count}</td>
                  <td style="color:${c.overdue_tasks ? "var(--accent-danger)" : "inherit"};">${c.overdue_tasks}</td>
                  <td>${c.active_anomalies_count}</td>
                  <td>${esc(c.latest_report || "—")}</td>
                  <td>
                    <button class="btn btn-primary btn-sm" onclick="window._jumpToClientWorkboard('${esc(c.tenant_slug)}')">باز کردن Workboard</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (e) {
      wrap.innerHTML = `<p style="color:var(--accent-danger);">خطا: ${esc(e.message)}</p>`;
    }
  }
  window.loadAllClientsOverview = loadAllClientsOverview;

  window._jumpToClientWorkboard = function (slug) {
    const sel = document.getElementById("tenantSelect");
    if (sel) {
      sel.value = slug;
      sel.dispatchEvent(new Event("change"));
    }
    if (window.State) window.State.activeTenant = slug;
    activateTab("workboard", true);
  };

  // ── Real Backend Views (SEO Overview, Logs, AI Operations, System Health) ─
  async function loadRealSeoOverview() {
    const el = document.getElementById("seoOverviewBody");
    if (!el) return;
    const slug = activeTenant();
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}/overview`, { cache: "no-store" });
      const d = await res.json();
      if (!res.ok) { el.innerHTML = `<p>داده موجود نیست (${res.status})</p>`; return; }
      const m = d.metrics || {};
      el.innerHTML = `
        <div class="stats-grid" style="margin-bottom:16px;">
          <div class="stat-card"><div class="stat-title">مپینگ کلمات کلیدی</div><div class="stat-value">${m.total_keyword_mappings?.value ?? 0}</div><div class="stat-meta">بدون صفحه: ${m.unassigned_mappings?.value ?? 0}</div></div>
          <div class="stat-card"><div class="stat-title">یافته‌های فنی</div><div class="stat-value">${m.technical_findings_count?.value ?? 0}</div><div class="stat-meta">ایندکس‌پذیری: ${m.indexability_issues_count?.value ?? 0}</div></div>
          <div class="stat-card"><div class="stat-title">آنومالی‌های فعال</div><div class="stat-value" style="color:var(--accent-warning);">${m.active_anomalies_count?.value ?? 0}</div></div>
          <div class="stat-card"><div class="stat-title">تسک‌های عقب‌افتاده</div><div class="stat-value" style="color:var(--accent-danger);">${m.overdue_tasks_count?.value ?? 0}</div></div>
        </div>
        <div class="panel">
          <div class="panel-header"><h3>تسک‌های با بالاترین Score</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>شناسه</th><th>عنوان</th><th>وضعیت</th><th>Score</th><th>عملیات</th></tr></thead>
              <tbody>
                ${(d.critical_tasks || []).map(t => `
                  <tr>
                    <td><code>${esc(t.task_id)}</code></td>
                    <td>${esc(t.title)}</td>
                    <td>${esc(t.status)}</td>
                    <td><strong>${Number(t.score || 0).toFixed(1)}</strong></td>
                    <td><button class="btn btn-secondary btn-sm" onclick="window._jumpToTask('${esc(slug)}','${esc(t.task_id)}')">مشاهده</button></td>
                  </tr>
                `).join("") || `<tr><td colspan="5" style="text-align:center;">موردی ثبت نشده</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (e) { el.innerHTML = `<p>خطا: ${esc(e.message)}</p>`; }
  }

  window._jumpToTask = function (slug, taskId) {
    activateTab("workboard", false);
    setTimeout(() => openTaskDetail(taskId), 200);
  };

  async function loadRealLogsView() {
    const el = document.getElementById("logsViewBody");
    if (!el) return;
    const slug = activeTenant();
    try {
      const [chRes, auRes] = await Promise.all([
        fetch(`/api/v1/logs/changes?tenant_slug=${encodeURIComponent(slug)}&limit=40`),
        fetch(`/api/v1/logs/audit?tenant_slug=${encodeURIComponent(slug)}&limit=40`),
      ]);
      const ch = await chRes.json();
      const au = await auRes.json();
      el.innerHTML = `
        <div class="panel" style="margin-bottom:16px;">
          <div class="panel-header"><h3>تاریخچه تغییرات تسک‌ها و اشیا (${ch.total || 0})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>زمان</th><th>نوع رویداد</th><th>شناسه</th><th>عامل</th><th>جزئیات</th></tr></thead>
              <tbody>
                ${(ch.changes || []).slice(0, 25).map(c => `
                  <tr>
                    <td>${esc((c.timestamp || "").slice(0, 19))}</td>
                    <td><code>${esc(c.event_type)}</code></td>
                    <td><code>${esc(c.object_id)}</code></td>
                    <td>${esc(c.actor)}</td>
                    <td style="font-size:0.78rem;">${esc(JSON.stringify(c.new_value || {})).slice(0, 140)}</td>
                  </tr>
                `).join("") || `<tr><td colspan="5" style="text-align:center;">رویدادی ثبت نشده</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-header"><h3>لاگ ممیزی سیستم (${au.total || 0})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>زمان</th><th>عملیات</th><th>عامل</th><th>وضعیت</th></tr></thead>
              <tbody>
                ${(au.logs || []).slice(0, 25).map(l => `
                  <tr><td>${esc((l.timestamp || "").slice(0, 19))}</td><td><code>${esc(l.action)}</code></td><td>${esc(l.actor)}</td><td>${esc(l.status)}</td></tr>
                `).join("") || `<tr><td colspan="4" style="text-align:center;">موردی ثبت نشده</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (e) { el.innerHTML = `<p>خطا: ${esc(e.message)}</p>`; }
  }

  async function loadRealAiOpsView() {
    const el = document.getElementById("aiOpsViewBody");
    if (!el) return;
    const slug = activeTenant();
    try {
      const res = await fetch(`/api/v1/ai-operations?tenant_slug=${encodeURIComponent(slug)}&limit=50`);
      const d = await res.json();
      const s = d.summary || {};
      el.innerHTML = `
        <div class="stats-grid" style="margin-bottom:16px;">
          <div class="stat-card"><div class="stat-title">کل عملیات ثبت‌شده</div><div class="stat-value">${s.total_logged_operations || 0}</div></div>
          <div class="stat-card"><div class="stat-title">موفق</div><div class="stat-value" style="color:var(--accent-success);">${s.successful_operations || 0}</div></div>
          <div class="stat-card"><div class="stat-title">ناموفق</div><div class="stat-value" style="color:var(--accent-danger);">${s.failed_operations || 0}</div></div>
        </div>
        <div class="panel">
          <div class="panel-header"><h3>گزارش عملیات ایجنت‌ها و ابزارهای MCP</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>زمان</th><th>عامل</th><th>عملیات</th><th>وضعیت</th></tr></thead>
              <tbody>
                ${(d.operations || []).slice(0, 30).map(o => `
                  <tr><td>${esc((o.timestamp || "").slice(0, 19))}</td><td>${esc(o.actor)}</td><td><code>${esc(o.action)}</code></td><td>${esc(o.status)}</td></tr>
                `).join("") || `<tr><td colspan="4" style="text-align:center;">عملیاتی ثبت نشده</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (e) { el.innerHTML = `<p>خطا: ${esc(e.message)}</p>`; }
  }

  async function loadRealSystemHealthView() {
    const el = document.getElementById("systemHealthViewBody");
    if (!el) return;
    const slug = activeTenant();
    try {
      const res = await fetch(`/api/v1/system-health?tenant_slug=${encodeURIComponent(slug)}`);
      const d = await res.json();
      const gdb = d.global_database || {};
      const tdb = d.tenant_database || {};
      const guards = d.security_guards || {};
      el.innerHTML = `
        <div class="stats-grid" style="margin-bottom:16px;">
          <div class="stat-card"><div class="stat-title">دیتابیس مرکزی</div><div class="stat-value">${gdb.journal_mode || "—"}</div><div class="stat-meta">${gdb.tables_count || 0} جدول · ${Math.round((gdb.size_bytes || 0) / 1024)} KB</div></div>
          <div class="stat-card"><div class="stat-title">دیتابیس کلاینت (${esc(slug)})</div><div class="stat-value">${tdb.exists ? "متصل" : "ندارد"}</div><div class="stat-meta">تسک‌ها: ${tdb.row_counts?.seo_tasks ?? 0} · کلمات: ${tdb.row_counts?.keywords_bank ?? 0}</div></div>
          <div class="stat-card"><div class="stat-title">مهارت‌های نصب‌شده</div><div class="stat-value">${d.skills_summary?.total_skills ?? "—"}</div><div class="stat-meta">Immutable Guard: ${esc(guards.immutable_skills_guard?.status || "—")}</div></div>
          <div class="stat-card"><div class="stat-title">Pre-Tool Hook</div><div class="stat-value" style="font-size:1rem;">${esc(guards.pre_tool_guard?.status || "—")}</div></div>
        </div>
      `;
    } catch (e) { el.innerHTML = `<p>خطا: ${esc(e.message)}</p>`; }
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

    // Tenant change reloads active v2 view
    const tenantSel = document.getElementById("tenantSelect");
    if (tenantSel) {
      tenantSel.addEventListener("change", () => {
        WB.selectedIds.clear();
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
      toast(`🔗 لینک مستقیم کپی شد: ${link}`, "success");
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

    // Add "ارسال به HITA" button into Technical Findings header
    const techHeader = document.querySelector("#view-technical .view-header");
    if (techHeader && !document.getElementById("techHitaHandoffBtn")) {
      const btn = document.createElement("button");
      btn.id = "techHitaHandoffBtn";
      btn.className = "btn btn-primary btn-sm";
      btn.textContent = "🎙️ ارسال مشکلات فنی به HITA";
      btn.addEventListener("click", () => {
        const slug = activeTenant();
        sendToHita({
          tenant_slug: slug,
          source_type: "technical_findings",
          selected_context: `بررسی مشکلات فنی و Crawl پروژه ${slug}`,
          page_url: buildDeepLink(slug, "technical"),
        }, false);
      });
      techHeader.appendChild(btn);
    }

    // Override legacy loadWorkboard so refreshBtn & app.js always use v2
    window.loadWorkboard = () => loadWorkboardV2(false);

    // Apply URL deep-link on initial page load (after app.js fetches tenants)
    const applyInitialDeepLink = () => {
      const qs = new URLSearchParams(window.location.search);
      const qTenant = qs.get("tenant");
      const qTab = qs.get("tab");
      const qTask = qs.get("task");
      if (qTenant) {
        const sel = document.getElementById("tenantSelect");
        if (sel && Array.from(sel.options).some(o => o.value === qTenant)) {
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
