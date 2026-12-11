/**
 * SerpTect — Search Console Analytics Controller
 * Interactive RTL SVG Charts, Expandable Sidebar Navigation, SQLite Cache Sync,
 * Period Comparison, HHI Cannibalization, Weekday Z-Score Anomalies & Explorer.
 */

(function () {
  "use strict";

  const GscState = {
    activeSub: "overview",
    days: 14,
    country: "ALL",
    device: "ALL",
    brandFilter: "ALL",
    perfTab: "queries",
    perfSearch: "",
    perfLimit: 100,
    changesTab: "overview",
    changesDropFilter: "ALL",
    insightsFilter: "all",
    explorerType: "query",
    explorerQuery: "",
    lastTenant: null,
    syncInProgress: false,
    cachedPayloads: {},
  };

  function esc(str) {
    if (typeof window.escapeHtml === "function") return window.escapeHtml(str);
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function faNum(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "۰";
    return Number(v).toLocaleString("fa-IR");
  }

  function faDec(v, decimals = 1) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "۰";
    return Number(v).toLocaleString("fa-IR", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function faSyncTime(isoStr) {
    if (!isoStr) return "نامشخص";
    try {
      const d = new Date(isoStr);
      return (
        d.toLocaleDateString("fa-IR") +
        " ساعت " +
        d.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" })
      );
    } catch {
      return isoStr;
    }
  }

  function toast(msg, type = "success") {
    if (typeof window.showToast === "function") window.showToast(msg, type);
  }

  function getTenant() {
    return (window.State && window.State.activeTenant) || "demo_tenant";
  }

  function dropCauseFa(code) {
    switch (code) {
      case "LOW_IMPRESSIONS":
        return "کاهش نمایش";
      case "LOW_CTR":
        return "افت نرخ کلیک";
      case "POSITION_DROP":
        return "افت جایگاه";
      default:
        return "نامشخص";
    }
  }

  function priorityBadgeFa(prio) {
    const p = String(prio || "LOW").toUpperCase();
    if (p === "HIGH") return '<span class="gsc-prio high">بالا</span>';
    if (p === "MEDIUM") return '<span class="gsc-prio medium">متوسط</span>';
    return '<span class="gsc-prio low">کم</span>';
  }

  // =========================================================================
  // Sidebar Expandable Group & Sub-Navigation
  // =========================================================================

  window.initGscSidebarNavigation = function () {
    const toggleBtn = document.getElementById("navGscToggle");
    const submenu = document.getElementById("navGscSubmenu");
    if (!toggleBtn || !submenu) return;

    toggleBtn.addEventListener("click", (e) => {
      e.preventDefault();
      const container = document.querySelector(".app-container") || document.body;
      const isCollapsedDesktop =
        window.innerWidth >= 1024 && container.classList.contains("sidebar-collapsed");

      if (isCollapsedDesktop) {
        if (typeof window.toggleSidebar === "function") {
          window.toggleSidebar();
        }
        setSubmenuExpanded(true);
        openGscView(GscState.activeSub || "overview");
        return;
      }

      const isExpanded = toggleBtn.getAttribute("aria-expanded") === "true";
      const isInGsc = window.State && window.State.activeTab === "search_console";

      if (!isExpanded) {
        setSubmenuExpanded(true);
        openGscView(GscState.activeSub || "overview");
        if (window.closeMobileSidebar) window.closeMobileSidebar();
      } else if (!isInGsc) {
        openGscView(GscState.activeSub || "overview");
        if (window.closeMobileSidebar) window.closeMobileSidebar();
      } else {
        setSubmenuExpanded(false);
      }
    });

    submenu.querySelectorAll(".nav-subitem").forEach((item) => {
      item.addEventListener("click", (e) => {
        e.preventDefault();
        const sub = item.dataset.gscSub || "overview";
        setSubmenuExpanded(true);
        openGscView(sub);
        if (window.closeMobileSidebar) window.closeMobileSidebar();
      });
    });

    // Period pills
    document.querySelectorAll(".gsc-period-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = parseInt(btn.dataset.days || "14", 10);
        GscState.days = d;
        document.querySelectorAll(".gsc-period-pill").forEach((b) => {
          b.classList.toggle("active", parseInt(b.dataset.days, 10) === d);
        });
        GscState.cachedPayloads = {};
        loadGscCurrentSub();
      });
    });

    // Quick Explorer bar at top
    const quickForm = document.getElementById("gscQuickExploreForm");
    const quickInput = document.getElementById("gscQuickExploreInput");
    if (quickForm && quickInput) {
      quickForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const val = quickInput.value.trim();
        if (!val) {
          openGscView("explorer");
          return;
        }
        const isUrl = val.startsWith("http") || val.startsWith("/");
        window.openGscExplorer(isUrl ? "url" : "query", val);
      });
    }

    // Sync button
    const syncBtn = document.getElementById("gscSyncNowBtn");
    if (syncBtn) {
      syncBtn.addEventListener("click", () => syncGscLive(true));
    }

    // Delegated Explorer drilldown (XSS & quote-safe)
    const stage = document.getElementById("gscContentStage");
    if (stage) {
      stage.addEventListener("click", (e) => {
        const target = e.target.closest("[data-explore-val]");
        if (!target) return;
        e.preventDefault();
        window.openGscExplorer(target.dataset.exploreType || "query", target.dataset.exploreVal || "");
      });
    }
  };

  function setSubmenuExpanded(expanded) {
    const toggleBtn = document.getElementById("navGscToggle");
    const submenu = document.getElementById("navGscSubmenu");
    if (!toggleBtn || !submenu) return;
    toggleBtn.setAttribute("aria-expanded", expanded ? "true" : "false");
    submenu.hidden = !expanded;
  }

  const GSC_SUB_TITLES = {
    overview: "سرچ کنسول — نمای کلی",
    performance: "سرچ کنسول — عملکرد کامل سایت",
    changes: "سرچ کنسول — تغییرات و ناهنجاری‌ها",
    insights: "سرچ کنسول — فرصت‌های رشد",
    index_health: "سرچ کنسول — سلامت ایندکس",
    explorer: "سرچ کنسول — کاوشگر کلمه و صفحه",
  };

  function syncGscNavActiveState(isGscActive) {
    const toggleBtn = document.getElementById("navGscToggle");
    const submenu = document.getElementById("navGscSubmenu");
    if (toggleBtn) {
      toggleBtn.classList.toggle("has-active-child", Boolean(isGscActive));
    }
    if (submenu) {
      submenu.querySelectorAll(".nav-subitem").forEach((el) => {
        el.classList.toggle("active", Boolean(isGscActive) && el.dataset.gscSub === GscState.activeSub);
      });
    }
    const heading = document.getElementById("gscMainHeading");
    if (heading && isGscActive) {
      heading.textContent = GSC_SUB_TITLES[GscState.activeSub] || "تحلیل سرچ کنسول گوگل";
    }
  }

  window.syncGscNavActiveState = syncGscNavActiveState;

  window.refreshGscSidebarStatus = async function () {
    try {
      const t = getTenant();
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/overview?days=${GscState.days}&sync_if_empty=false`);
      if (!res.ok) return;
      const data = await res.json();
      setStatusHeader(data);
      const insBadge = document.getElementById("gscInsightsBadge");
      const cnt = data?.insights_preview?.total_count || 0;
      if (insBadge) {
        if (cnt > 0) {
          insBadge.textContent = faNum(cnt);
          insBadge.style.display = "inline-flex";
        } else {
          insBadge.style.display = "none";
        }
      }
    } catch {}
  };

  function openGscView(sub) {
    GscState.activeSub = sub || "overview";
    setSubmenuExpanded(true);
    if (!window.State || window.State.activeTab !== "search_console") {
      if (typeof window.switchTab === "function") {
        window.switchTab("search_console");
        return;
      }
    }
    syncGscNavActiveState(true);
    loadGscCurrentSub();
  }

  window.openGscSection = function (sub) {
    GscState.activeSub = sub || "overview";
    setSubmenuExpanded(true);
    if (typeof window.switchTab === "function") {
      window.switchTab("search_console");
    }
  };

  window.openGscExplorer = function (targetType, queryStr) {
    GscState.explorerType = targetType === "url" ? "url" : "query";
    GscState.explorerQuery = String(queryStr || "").trim();
    const quickInput = document.getElementById("gscQuickExploreInput");
    if (quickInput && GscState.explorerQuery) quickInput.value = GscState.explorerQuery;
    openGscView("explorer");
  };

  window.loadSearchConsoleView = function () {
    syncGscNavActiveState(true);
    loadGscCurrentSub();
  };

  // =========================================================================
  // SVG Charts Engine (Sparklines + Dual-Line Interactive Comparison)
  // =========================================================================

  function renderGscSparkline(values, colorVar, gradId) {
    const pts = Array.isArray(values) && values.length > 1 ? values : [0, 0];
    const min = Math.min(...pts);
    const max = Math.max(...pts);
    const span = max - min || 1;
    const w = 180;
    const h = 42;
    const padY = 4;

    const coords = pts.map((v, idx) => {
      const x = (idx / Math.max(pts.length - 1, 1)) * w;
      const y = h - padY - ((v - min) / span) * (h - padY * 2);
      return [Number(x.toFixed(1)), Number(y.toFixed(1))];
    });

    const linePath = coords.map((p, i) => `${i === 0 ? "M" : "L"}${p[0]},${p[1]}`).join(" ");
    const areaPath = `${linePath} L${w},${h} L0,${h} Z`;
    const last = coords[coords.length - 1];

    return `
      <svg class="gsc-sparkline" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="var(${colorVar})" stop-opacity="0.22"></stop>
            <stop offset="100%" stop-color="var(${colorVar})" stop-opacity="0.01"></stop>
          </linearGradient>
        </defs>
        <path d="${areaPath}" fill="url(#${gradId})"></path>
        <path d="${linePath}" fill="none" stroke="var(${colorVar})" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path>
        <circle cx="${last[0]}" cy="${last[1]}" r="2.8" fill="var(${colorVar})"></circle>
      </svg>
    `;
  }

  function mountDualTrendChart(containerEl, series, opts) {
    if (!containerEl) return;
    if (!Array.isArray(series) || series.length === 0) {
      containerEl.innerHTML = `<div class="gsc-empty-mini">داده‌ای برای رسم نمودار در این بازه موجود نیست.</div>`;
      return;
    }

    const metric = opts.metric || "clicks";
    const currKey = metric === "impressions" ? "impressions" : "clicks";
    const priorKey = metric === "impressions" ? "prior_impressions" : "prior_clicks";
    const colorVar = opts.colorVar || "--accent-emerald";
    const unitLabel = opts.unitLabel || "کلیک";
    const gradId = `gscChartGrad_${metric}_${Math.random().toString(36).slice(2, 7)}`;

    const W = 760;
    const H = 248;
    const padL = 46;
    const padR = 16;
    const padT = 18;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const allVals = [];
    series.forEach((d) => {
      allVals.push(Number(d[currKey] || 0), Number(d[priorKey] || 0));
    });
    const rawMax = Math.max(...allVals, 4);
    const yMax = Math.ceil(rawMax * 1.12);
    const yMin = 0;
    const ySpan = yMax - yMin || 1;

    const xFor = (i) => {
      if (series.length === 1) return padL + plotW / 2;
      return padL + (i / (series.length - 1)) * plotW;
    };
    const yFor = (val) => padT + plotH - ((Number(val || 0) - yMin) / ySpan) * plotH;

    const currPts = series.map((d, i) => [xFor(i), yFor(d[currKey])]);
    const priorPts = series.map((d, i) => [xFor(i), yFor(d[priorKey])]);

    const currLine = currPts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const priorLine = priorPts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const currArea = `${currLine} L${currPts[currPts.length - 1][0].toFixed(1)},${(padT + plotH).toFixed(1)} L${currPts[0][0].toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

    // Y Gridlines (4 levels)
    const yTicks = [0, 0.33, 0.66, 1].map((t) => Math.round(yMin + ySpan * t));
    const yGridSvg = yTicks
      .map((val) => {
        const y = yFor(val).toFixed(1);
        const label = val >= 1000 ? faDec(val / 1000, 1) + "K" : faNum(val);
        return `
          <line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--border-color)" stroke-dasharray="3 3" stroke-width="1"></line>
          <text x="${padL - 8}" y="${Number(y) + 4}" text-anchor="end" fill="var(--text-dim)" font-size="11" class="gsc-svg-num">${label}</text>
        `;
      })
      .join("");

    // X Ticks (up to 6 evenly spaced labels)
    const maxLabels = Math.min(series.length, 6);
    const tickIndices = new Set([0, series.length - 1]);
    if (maxLabels > 2) {
      for (let k = 1; k < maxLabels - 1; k++) {
        tickIndices.add(Math.round((k * (series.length - 1)) / (maxLabels - 1)));
      }
    }
    const xTicksSvg = Array.from(tickIndices)
      .sort((a, b) => a - b)
      .map((idx) => {
        const x = xFor(idx).toFixed(1);
        const anchor = idx === 0 ? "start" : idx === series.length - 1 ? "end" : "middle";
        return `<text x="${x}" y="${H - 10}" text-anchor="${anchor}" fill="var(--text-dim)" font-size="11">${esc(series[idx].jalali_date || series[idx].date)}</text>`;
      })
      .join("");

    containerEl.innerHTML = `
      <div class="gsc-chart-stage" dir="ltr">
        <svg class="gsc-trend-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.ariaLabel || unitLabel)}">
          <defs>
            <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="var(${colorVar})" stop-opacity="0.22"></stop>
              <stop offset="100%" stop-color="var(${colorVar})" stop-opacity="0.01"></stop>
            </linearGradient>
          </defs>
          ${yGridSvg}
          ${xTicksSvg}
          <path d="${priorLine}" fill="none" stroke="var(--text-dim)" stroke-width="1.75" stroke-dasharray="5 5" opacity="0.8"></path>
          <path d="${currArea}" fill="url(#${gradId})"></path>
          <path d="${currLine}" fill="none" stroke="var(${colorVar})" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"></path>
          <line class="gsc-crosshair" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="var(--border-strong)" stroke-width="1" stroke-dasharray="3 3" style="display:none;"></line>
          <circle class="gsc-dot-prior" cx="0" cy="0" r="4" fill="var(--bg-card)" stroke="var(--text-dim)" stroke-width="2" style="display:none;"></circle>
          <circle class="gsc-dot-curr" cx="0" cy="0" r="5" fill="var(--bg-card)" stroke="var(${colorVar})" stroke-width="2.5" style="display:none;"></circle>
          <rect class="gsc-hit-layer" x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="transparent" style="cursor:crosshair;"></rect>
        </svg>
        <div class="gsc-chart-tooltip" dir="rtl" style="display:none;"></div>
      </div>
    `;

    const stage = containerEl.querySelector(".gsc-chart-stage");
    const svg = containerEl.querySelector(".gsc-trend-svg");
    const hit = containerEl.querySelector(".gsc-hit-layer");
    const crosshair = containerEl.querySelector(".gsc-crosshair");
    const dotCurr = containerEl.querySelector(".gsc-dot-curr");
    const dotPrior = containerEl.querySelector(".gsc-dot-prior");
    const tip = containerEl.querySelector(".gsc-chart-tooltip");

    const showAt = (clientX) => {
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      const svgX = ((clientX - rect.left) / rect.width) * W;
      const ratio = Math.max(0, Math.min(1, (svgX - padL) / Math.max(plotW, 1)));
      const idx = Math.round(ratio * (series.length - 1));
      const d = series[idx];
      if (!d) return;

      const cx = currPts[idx][0];
      const cy = currPts[idx][1];
      const py = priorPts[idx][1];

      crosshair.setAttribute("x1", cx);
      crosshair.setAttribute("x2", cx);
      crosshair.style.display = "";

      dotCurr.setAttribute("cx", cx);
      dotCurr.setAttribute("cy", cy);
      dotCurr.style.display = "";

      dotPrior.setAttribute("cx", cx);
      dotPrior.setAttribute("cy", py);
      dotPrior.style.display = "";

      const cVal = Number(d[currKey] || 0);
      const pVal = Number(d[priorKey] || 0);
      const diff = cVal - pVal;
      const diffPct = pVal > 0 ? Math.round((diff / pVal) * 100) : cVal > 0 ? 100 : 0;
      const diffSign = diff > 0 ? "+" : "";
      const diffCls = diff > 0 ? "up" : diff < 0 ? "down" : "flat";

      tip.innerHTML = `
        <div class="gsc-tip-row">
          <span class="gsc-tip-dot" style="background:var(${colorVar});"></span>
          <span class="gsc-tip-date">${esc(d.jalali_full || d.jalali_date)}</span>
          <strong class="gsc-tip-val">${faNum(cVal)} ${unitLabel}</strong>
        </div>
        ${
          d.prior_jalali_date
            ? `<div class="gsc-tip-row muted">
                <span class="gsc-tip-dot dashed"></span>
                <span class="gsc-tip-date">دوره قبل (${esc(d.prior_jalali_date)})</span>
                <strong class="gsc-tip-val">${faNum(pVal)} ${unitLabel}</strong>
              </div>`
            : ""
        }
        <div class="gsc-tip-delta ${diffCls}">تغییر: ${diffSign}${faNum(diff)} (${diffSign}${faNum(diffPct)}٪)</div>
      `;
      tip.style.display = "block";

      const stageRect = stage.getBoundingClientRect();
      const pxX = (cx / W) * stageRect.width;
      const tipW = tip.offsetWidth || 190;
      let leftPos = pxX + 12;
      if (leftPos + tipW > stageRect.width - 8) {
        leftPos = Math.max(8, pxX - tipW - 12);
      }
      tip.style.left = `${leftPos}px`;
      tip.style.top = `10px`;
    };

    const hideTip = () => {
      crosshair.style.display = "none";
      dotCurr.style.display = "none";
      dotPrior.style.display = "none";
      tip.style.display = "none";
    };

    hit.addEventListener("mousemove", (e) => showAt(e.clientX));
    hit.addEventListener("touchstart", (e) => {
      if (e.touches && e.touches[0]) showAt(e.touches[0].clientX);
    }, { passive: true });
    hit.addEventListener("touchmove", (e) => {
      if (e.touches && e.touches[0]) showAt(e.touches[0].clientX);
    }, { passive: true });
    svg.addEventListener("mouseleave", hideTip);
  }

  // =========================================================================
  // Data Loader & Sub-View Router
  // =========================================================================

  function setStatusHeader(data) {
    const badge = document.getElementById("gscHeaderConnBadge");
    const propLabel = document.getElementById("gscHeaderPropUrl");
    const freshEl = document.getElementById("gscHeaderFreshness");
    const dot = document.getElementById("navGscConnDot");

    const connected = Boolean(data && data.connected);
    if (dot) {
      dot.classList.toggle("connected", connected);
      dot.classList.toggle("offline", !connected);
    }
    if (badge) {
      badge.textContent = connected ? "سرچ کنسول وصل است" : "نیازمند اتصال";
      badge.className = `badge-status ${connected ? "active" : "pending"}`;
    }
    if (propLabel) {
      const pUrl = (data && data.property && (data.property.site_url || data.property.property_id)) || "";
      propLabel.innerHTML = pUrl ? `<bdi dir="ltr">${esc(pUrl)}</bdi>` : "";
    }
    if (freshEl) {
      const p = (data && data.period) || {};
      if (p.data_through_jalali) {
        freshEl.textContent = `داده تا ${p.data_through_jalali} • آخرین همگام‌سازی: ${faSyncTime(p.last_synced_at)}`;
      } else {
        freshEl.textContent = "بر پایه داده رسمی سرچ کنسول";
      }
    }
  }

  async function fetchGscJson(url) {
    const res = await fetch(url);
    const data = await res.json().catch(() => ({}));
    if (res.status === 404 && data && data.detail === "Not Found") {
      return { connected: false, status: "SERVER_RESTART_REQUIRED" };
    }
    if (!res.ok) {
      return { connected: false, status: "API_ERROR", detail: data.detail || `HTTP ${res.status}` };
    }
    return data;
  }

  function renderDisconnectedState(container, data) {
    const prop = (data && data.property) || {};
    const status = (data && data.status) || "UNCONFIGURED";
    const isEmptyCache = status === "EMPTY_CACHE";
    const isRestart = status === "SERVER_RESTART_REQUIRED";
    const title = isRestart
      ? "سرور وب نیاز به راه‌اندازی مجدد دارد"
      : isEmptyCache
      ? "هنوز داده‌ای در کش سرچ کنسول ذخیره نشده است"
      : status === "FIXTURE_TENANT"
      ? "پروژه آزمایشی آفلاین (بدون اتصال سرچ کنسول)"
      : "اتصال سرچ کنسول برای این پروژه هنوز پیکربندی نشده است";
    const desc = isRestart
      ? "مسیرهای جدید سرچ کنسول به بک‌اند اضافه شده‌اند اما فرآیند فعلی سرور روی پورت ۸۰۰۰ قدیمی است. سرور وب را ببندید و دوباره اجرا کنید."
      : isEmptyCache
      ? "پراپرتی سرچ کنسول متصل است؛ برای دریافت تاریخچه روزانه، کلمات کلیدی و صفحات از گوگل، دکمه زیر را بزنید."
      : "هیچ داده جعلی ساخته نمی‌شود (Zero Fabrication). برای نمایش گزارش‌های سرچ کنسول، ایمیل Service Account را با دسترسی فقط‌خواندنی در Google Search Console اضافه کنید یا یک پروژه متصل انتخاب کنید.";

    container.innerHTML = `
      <div class="panel gsc-state-panel">
        <div class="gsc-state-icon" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="11" cy="11" r="8"></circle>
            <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
          </svg>
        </div>
        <h3>${title}</h3>
        <p>${desc}</p>
        ${
          prop.site_url
            ? `<div class="gsc-state-meta">دامنه پروژه: <bdi dir="ltr">${esc(prop.site_url)}</bdi></div>`
            : ""
        }
        ${
          isRestart
            ? `<button type="button" class="btn btn-primary" onclick="window.loadSearchConsoleView()">بررسی مجدد اتصال</button>`
            : isEmptyCache
            ? `<button type="button" class="btn btn-primary" onclick="window.syncGscLive(true)">دریافت اولین اسنپ‌شات از سرچ کنسول</button>`
            : `<button type="button" class="btn btn-secondary" onclick="window.switchTab('settings_hub')">بررسی تنظیمات اتصال</button>`
        }
      </div>
    `;
  }

  async function syncGscLive(force = true) {
    if (GscState.syncInProgress) return;
    GscState.syncInProgress = true;
    const btn = document.getElementById("gscSyncNowBtn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "در حال همگام‌سازی...";
    }
    try {
      const t = getTenant();
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          days: GscState.days,
          country: GscState.country,
          device: GscState.device,
          force: force,
        }),
      });
      const data = await res.json();
      if (data.status === "SYNCED" || data.status === "CACHED") {
        toast("داده‌های سرچ کنسول با موفقیت به‌روزرسانی شد.");
        GscState.cachedPayloads = {};
        loadGscCurrentSub();
      } else {
        toast(data.error || data.message || "همگام‌سازی انجام نشد.", "error");
      }
    } catch (err) {
      toast("خطا در ارتباط با سرور هنگام همگام‌سازی سرچ کنسول.", "error");
    } finally {
      GscState.syncInProgress = false;
      if (btn) {
        btn.disabled = false;
        btn.textContent = "همگام‌سازی زنده";
      }
    }
  }
  window.syncGscLive = syncGscLive;

  async function loadGscCurrentSub() {
    const t = getTenant();
    if (GscState.lastTenant !== t) {
      GscState.lastTenant = t;
      GscState.cachedPayloads = {};
    }

    const body = document.getElementById("gscContentStage");
    if (!body) return;

    body.innerHTML = `
      <div class="gsc-skeleton-grid">
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
      </div>
      <div class="gsc-skeleton-panel">در حال بارگذاری داده‌های سرچ کنسول...</div>
    `;

    try {
      switch (GscState.activeSub) {
        case "performance":
          await loadGscPerformance(t, body);
          break;
        case "changes":
          await loadGscChanges(t, body);
          break;
        case "insights":
          await loadGscInsights(t, body);
          break;
        case "index_health":
          await loadGscIndexHealth(t, body);
          break;
        case "explorer":
          await loadGscExplorer(t, body);
          break;
        case "overview":
        default:
          await loadGscOverview(t, body);
          break;
      }
    } catch (err) {
      console.error("GSC load error:", err);
      body.innerHTML = `
        <div class="panel gsc-state-panel">
          <h3>خطا در دریافت داده‌های سرچ کنسول</h3>
          <p>در بارگذاری این بخش مشکلی پیش آمد. لطفاً دوباره تلاش کنید.</p>
          <button type="button" class="btn btn-primary btn-sm" onclick="window.loadSearchConsoleView()">تلاش مجدد</button>
        </div>
      `;
    }
  }

  // =========================================================================
  // 1. OVERVIEW VIEW
  // =========================================================================

  async function loadGscOverview(t, container) {
    const url = `/api/v1/projects/${encodeURIComponent(t)}/gsc/overview?days=${GscState.days}&country=${encodeURIComponent(GscState.country)}&device=${encodeURIComponent(GscState.device)}`;
    const data = await fetchGscJson(url);
    setStatusHeader(data);

    if (data.status !== "SUCCESS") {
      renderDisconnectedState(container, data);
      return;
    }

    const k = data.kpis || {};
    const p = data.period || {};
    const pos = data.position_distribution || {};
    const ch = data.changes_summary || {};
    const ins = data.insights_preview || {};

    // Update Insights badge in sidebar
    const insBadge = document.getElementById("gscInsightsBadge");
    if (insBadge) {
      if ((ins.total_count || 0) > 0) {
        insBadge.textContent = faNum(ins.total_count);
        insBadge.style.display = "inline-flex";
      } else {
        insBadge.style.display = "none";
      }
    }

    const deltaBadge = (val, invertGood = false, suffix = "٪", isSteps = false) => {
      const n = Number(val || 0);
      const isGood = invertGood ? n > 0 : n >= 0;
      const cls = n === 0 ? "flat" : isGood ? "up" : "down";
      const arrow = n > 0 ? "↑" : n < 0 ? "↓" : "";
      const text = isSteps
        ? `${faDec(Math.abs(n), 1)} پله ${n >= 0 ? "بهتر" : "بدتر"} از دوره‌ی قبل`
        : `${faDec(Math.abs(n), 1)}${suffix} ${n >= 0 ? "بهتر" : "بدتر"} از دوره‌ی قبل`;
      return `<div class="gsc-kpi-delta ${cls}"><span>${arrow} ${text}</span></div>`;
    };

    const buckets = pos.buckets || [];
    const totalQ = Math.max(pos.total_queries || 1, 1);

    container.innerHTML = `
      <!-- 4 Sparkline KPI Cards -->
      <div class="gsc-kpi-grid">
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">کلیک</span>
            <span class="gsc-kpi-period">${faNum(p.days)} روز اخیر</span>
          </div>
          <div class="gsc-kpi-value">${faNum(k.clicks?.value)}</div>
          ${deltaBadge(k.clicks?.delta_pct)}
          ${renderGscSparkline(k.clicks?.sparkline, (k.clicks?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpClicks")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">نمایش</span>
            <span class="gsc-kpi-period">${faNum(p.days)} روز اخیر</span>
          </div>
          <div class="gsc-kpi-value">${faNum(k.impressions?.value)}</div>
          ${deltaBadge(k.impressions?.delta_pct)}
          ${renderGscSparkline(k.impressions?.sparkline, (k.impressions?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpImp")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">نرخ کلیک (CTR)</span>
            <span class="gsc-kpi-period">${faNum(p.days)} روز اخیر</span>
          </div>
          <div class="gsc-kpi-value">${faDec(k.ctr?.value, 1)}٪</div>
          ${deltaBadge(k.ctr?.delta_pct)}
          ${renderGscSparkline(k.ctr?.sparkline, (k.ctr?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpCtr")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">میانگین جایگاه</span>
            <span class="gsc-kpi-period">${faNum(p.days)} روز اخیر</span>
          </div>
          <div class="gsc-kpi-value">${faDec(k.position?.value, 1)}</div>
          ${deltaBadge(k.position?.delta_steps, true, "", true)}
          ${renderGscSparkline(k.position?.sparkline, (k.position?.delta_steps || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpPos")}
        </div>
      </div>

      <!-- Trend Chart + Position Distribution -->
      <div class="gsc-split-grid">
        <div class="panel gsc-trend-panel">
          <div class="panel-header">
            <div>
              <h3>روند کلیک‌ها</h3>
              <span class="gsc-sub-caption">${faNum(p.days)} روز اخیر (${esc(p.jalali_from)} تا ${esc(p.jalali_to)})</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">عملکرد کامل سایت ←</button>
          </div>
          <p class="gsc-narrative">${esc(data.trend?.summary_sentence_fa || "")}</p>
          <div class="gsc-chart-legend">
            <span><i class="gsc-leg-line solid"></i> دوره‌ی جاری (${esc(p.jalali_from)} تا ${esc(p.jalali_to)})</span>
            <span><i class="gsc-leg-line dashed"></i> دوره‌ی قبل (${esc(p.prior_jalali_from)} تا ${esc(p.prior_jalali_to)})</span>
          </div>
          <div id="gscOverviewClickChart"></div>
        </div>

        <div class="panel gsc-pos-panel">
          <div class="panel-header">
            <div>
              <h3>جایگاه عبارت‌ها</h3>
              <span class="gsc-sub-caption">${faNum(pos.total_queries || 0)} عبارت فعال</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">همه‌ی کلمات ←</button>
          </div>
          <p class="gsc-pos-lead">
            <strong>${faDec(pos.first_page_pct || 0, 0)}٪</strong> از ${faNum(pos.total_queries || 0)} عبارت در صفحه‌ی اول گوگل (جایگاه ۱ تا ۱۰) قرار دارند.
          </p>
          <div class="gsc-pos-bar" aria-label="نمودار توزیع جایگاه کلمات">
            ${buckets
              .map(
                (b) =>
                  `<span class="gsc-pos-seg tone-${b.tone}" style="width:${Math.max((b.count / totalQ) * 100, b.count > 0 ? 4 : 0).toFixed(1)}%" title="${esc(b.label)}: ${faNum(b.count)}"></span>`
              )
              .join("")}
          </div>
          <div class="gsc-pos-list">
            ${buckets
              .map(
                (b) => `
              <div class="gsc-pos-row">
                <span class="gsc-pos-name"><i class="gsc-dot tone-${b.tone}"></i>${esc(b.label)}</span>
                <span class="gsc-pos-count">${faNum(b.count)}</span>
                <span class="gsc-pos-pct">${faDec(b.pct, 0)}٪</span>
              </div>
            `
              )
              .join("")}
          </div>
          <button type="button" class="gsc-callout-box" onclick="window.openGscSection('insights')">
            <span>
              <strong>${faNum(buckets[2]?.count || 0)} عبارت</strong> در جایگاه ۱۱ تا ۲۰ هستند و با بهبود محتوای صفحه‌ی مربوطه می‌توانند وارد صفحه‌ی اول شوند.
            </span>
            <span class="gsc-callout-cta">فرصت‌های رشد ←</span>
          </button>
        </div>
      </div>

      <!-- Changes Summary + Insights Preview -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <div>
              <h3>تغییرات (${faNum(p.days)} روز اخیر در برابر قبل)</h3>
              <span class="gsc-sub-caption">خالص تغییرات: <strong dir="ltr">${ch.net_clicks >= 0 ? "+" : ""}${faNum(ch.net_clicks)}</strong> کلیک</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('changes')">نمای کلی تغییرات ←</button>
          </div>
          <div class="gsc-mini-stats-4">
            <div class="gsc-mini-box up">
              <div class="gsc-mini-val">+${faNum(ch.pages_growth_clicks)}</div>
              <div class="gsc-mini-lbl">${faNum(ch.pages_growth_count)} صفحه با رشد</div>
            </div>
            <div class="gsc-mini-box down">
              <div class="gsc-mini-val">${faNum(ch.pages_drop_clicks)}</div>
              <div class="gsc-mini-lbl">${faNum(ch.pages_drop_count)} صفحه با افت</div>
            </div>
            <div class="gsc-mini-box info">
              <div class="gsc-mini-val">${faNum(ch.pages_new_count)}</div>
              <div class="gsc-mini-lbl">صفحه جدید دیده‌شده</div>
            </div>
            <div class="gsc-mini-box warn">
              <div class="gsc-mini-val">${faNum(ch.anomalies_count)}</div>
              <div class="gsc-mini-lbl">ناهنجاری آماری Z-Score</div>
            </div>
          </div>
          <div class="gsc-changes-hints">
            ${
              ch.top_dropping_page
                ? `<div class="gsc-hint-row"><span>بیشترین افت:</span> <button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(ch.top_dropping_page.key)}"><bdi dir="ltr">${esc(ch.top_dropping_page.short_key)}</bdi></button> <span class="gsc-delta-neg">(${faNum(ch.top_dropping_page.clicks_delta)} کلیک)</span></div>`
                : ""
            }
            ${
              ch.top_growing_page
                ? `<div class="gsc-hint-row"><span>بیشترین رشد:</span> <button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(ch.top_growing_page.key)}"><bdi dir="ltr">${esc(ch.top_growing_page.short_key)}</bdi></button> <span class="gsc-delta-pos">(+${faNum(ch.top_growing_page.clicks_delta)} کلیک)</span></div>`
                : ""
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <div>
              <h3>کارهای پیشنهادی</h3>
              <span class="gsc-sub-caption">${faNum(ins.total_count)} کار • تخمین کلیک قابل‌کسب ≈ ${faNum(ins.estimated_monthly_gain)} در ماه</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('insights')">همه‌ی فرصت‌ها ←</button>
          </div>
          <div class="gsc-insight-mini-list">
            ${
              (ins.items || []).length
                ? ins.items
                    .map(
                      (it) => `
                  <div class="gsc-insight-mini-item">
                    <div class="gsc-insight-mini-top">
                      ${priorityBadgeFa(it.priority)}
                      <span class="gsc-insight-type">${esc(it.type_label)}</span>
                      ${it.estimated_monthly_gain ? `<span class="gsc-gain-tag">≈ +${faNum(it.estimated_monthly_gain)} کلیک/ماه</span>` : ""}
                    </div>
                    <div class="gsc-insight-mini-desc">${esc(it.title)}</div>
                    <div class="gsc-insight-mini-actions">
                      ${
                        it.query
                          ? `<button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(it.query)}">بررسی «${esc(it.query)}» در کاوشگر ←</button>`
                          : `<button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(it.page)}">بررسی صفحه در کاوشگر ←</button>`
                      }
                    </div>
                  </div>
                `
                    )
                    .join("")
                : `<div class="gsc-empty-mini">در این بازه کار پیشنهادی فوری شناسایی نشد.</div>`
            }
          </div>
        </div>
      </div>

      <!-- Top Queries & Top Pages -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <h3>پرکلیک‌ترین عبارت‌ها</h3>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">مشاهده کامل ←</button>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>عبارت جست‌وجو</th><th>کلیک</th><th>نمایش</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${(data.top_queries || [])
                  .map(
                    (q) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(q.query)}">${esc(q.query)}</button></td>
                    <td class="gsc-num">${faNum(q.clicks)}</td>
                    <td class="gsc-num">${faNum(q.impressions)}</td>
                    <td class="gsc-num">${faDec(q.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <h3>پرکلیک‌ترین صفحه‌ها</h3>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">مشاهده کامل ←</button>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>صفحه</th><th>کلیک</th><th>نمایش</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${(data.top_pages || [])
                  .map(
                    (pg) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(pg.url)}"><bdi dir="ltr">${esc(pg.short_url)}</bdi></button></td>
                    <td class="gsc-num">${faNum(pg.clicks)}</td>
                    <td class="gsc-num">${faNum(pg.impressions)}</td>
                    <td class="gsc-num">${faDec(pg.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    mountDualTrendChart(document.getElementById("gscOverviewClickChart"), data.trend?.series || [], {
      metric: "clicks",
      colorVar: "--accent-emerald",
      unitLabel: "کلیک",
      ariaLabel: "نمودار مقایسه روند کلیک‌های دوره جاری در برابر دوره قبل",
    });
  }

  // =========================================================================
  // 2. PERFORMANCE VIEW
  // =========================================================================

  async function loadGscPerformance(t, container) {
    const url = `/api/v1/projects/${encodeURIComponent(t)}/gsc/performance?days=${GscState.days}&country=${encodeURIComponent(GscState.country)}&device=${encodeURIComponent(GscState.device)}&brand_filter=${encodeURIComponent(GscState.brandFilter)}&search=${encodeURIComponent(GscState.perfSearch)}&limit=${GscState.perfLimit}`;
    const data = await fetchGscJson(url);
    setStatusHeader(data);

    if (data.status !== "SUCCESS") {
      renderDisconnectedState(container, data);
      return;
    }

    const k = data.kpis || {};
    const f = data.filters || {};
    const bs = data.brand_split || {};
    const lost28 = data.estimated_lost_clicks_28d || {};

    container.innerHTML = `
      <!-- Filter Bar -->
      <div class="panel gsc-filter-bar">
        <div class="gsc-filter-group">
          <label for="gscPerfCountry">کشور:</label>
          <select id="gscPerfCountry" class="select-filter">
            <option value="ALL" ${GscState.country === "ALL" ? "selected" : ""}>همه‌ی کشورها</option>
            ${(f.available_countries || [])
              .map(
                (c) => `<option value="${esc(c.code)}" ${GscState.country === c.code ? "selected" : ""}>${esc(c.label)} (${faNum(c.clicks)})</option>`
              )
              .join("")}
          </select>
        </div>

        <div class="gsc-filter-group">
          <label for="gscPerfDevice">دستگاه:</label>
          <select id="gscPerfDevice" class="select-filter">
            <option value="ALL" ${GscState.device === "ALL" ? "selected" : ""}>همه‌ی دستگاه‌ها</option>
            <option value="MOBILE" ${GscState.device === "MOBILE" ? "selected" : ""}>موبایل</option>
            <option value="DESKTOP" ${GscState.device === "DESKTOP" ? "selected" : ""}>دسکتاپ</option>
            <option value="TABLET" ${GscState.device === "TABLET" ? "selected" : ""}>تبلت</option>
          </select>
        </div>

        <div class="gsc-filter-group">
          <label for="gscPerfBrand">تفکیک برند:</label>
          <select id="gscPerfBrand" class="select-filter">
            <option value="ALL" ${GscState.brandFilter === "ALL" ? "selected" : ""}>همه کوئری‌ها</option>
            <option value="NON_BRANDED" ${GscState.brandFilter === "NON_BRANDED" ? "selected" : ""}>فقط غیربرند (${faNum(bs.non_branded_clicks || 0)} کلیک)</option>
            <option value="BRANDED" ${GscState.brandFilter === "BRANDED" ? "selected" : ""}>فقط برند (${faNum(bs.branded_clicks || 0)} کلیک)</option>
          </select>
        </div>

        <div class="gsc-filter-group grow">
          <input type="text" id="gscPerfSearch" class="search-input" dir="auto" value="${esc(GscState.perfSearch)}" placeholder="فیلتر کلمه یا آدرس صفحه...">
          <button type="button" class="btn btn-primary btn-sm" id="gscPerfApplyBtn">اعمال</button>
        </div>
      </div>

      <!-- 5 KPIs including Potential Lost Traffic -->
      <div class="gsc-kpi-grid five">
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">کل کلیک‌ها</div>
          <div class="gsc-kpi-value">${faNum(k.clicks?.value)}</div>
          <div class="gsc-kpi-delta ${(k.clicks?.delta_pct || 0) >= 0 ? "up" : "down"}">${faDec(Math.abs(k.clicks?.delta_pct || 0), 1)}٪ ${(k.clicks?.delta_pct || 0) >= 0 ? "بیشتر" : "کمتر"} از قبل</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">کل نمایش‌ها</div>
          <div class="gsc-kpi-value">${faNum(k.impressions?.value)}</div>
          <div class="gsc-kpi-delta ${(k.impressions?.delta_pct || 0) >= 0 ? "up" : "down"}">${faDec(Math.abs(k.impressions?.delta_pct || 0), 1)}٪ ${(k.impressions?.delta_pct || 0) >= 0 ? "بیشتر" : "کمتر"} از قبل</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">میانگین CTR</div>
          <div class="gsc-kpi-value">${faDec(k.ctr?.value, 1)}٪</div>
          <div class="gsc-kpi-delta ${(k.ctr?.delta_pct || 0) >= 0 ? "up" : "down"}">${faDec(Math.abs(k.ctr?.delta_pct || 0), 1)}٪ نسبت به قبل</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">میانگین جایگاه</div>
          <div class="gsc-kpi-value">${faDec(k.position?.value, 1)}</div>
          <div class="gsc-kpi-delta ${(k.position?.delta_steps || 0) >= 0 ? "up" : "down"}">${faDec(Math.abs(k.position?.delta_steps || 0), 1)} پله ${(k.position?.delta_steps || 0) >= 0 ? "بهتر" : "بدتر"}</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">ترافیک بالقوه ازدست‌رفته</span>
            <span class="provenance-tag hypothesis">MODEL_HYPOTHESIS</span>
          </div>
          <div class="gsc-kpi-value">≈ ${faNum(lost28.value || 0)}</div>
          <div class="gsc-kpi-period">تخمین کلیک در ۲۸ روز با بهبود CTR</div>
        </div>
      </div>

      <!-- Dual Clicks & Impressions Charts -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <h3>روند کلیک در برابر دوره‌ی قبل</h3>
            <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
          </div>
          <div id="gscPerfClicksChart"></div>
        </div>
        <div class="panel">
          <div class="panel-header">
            <h3>روند نمایش در برابر دوره‌ی قبل</h3>
            <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
          </div>
          <div id="gscPerfImpChart"></div>
        </div>
      </div>

      <!-- Full Queries & Pages Tables (No 100-row cap!) -->
      <div class="panel">
        <div class="panel-header">
          <div class="subtab-bar" style="margin-bottom:0;">
            <button type="button" class="subtab-btn ${GscState.perfTab === "queries" ? "active" : ""}" id="gscPerfTabQueries">همه‌ی عبارت‌ها (${faNum(data.queries_total)})</button>
            <button type="button" class="subtab-btn ${GscState.perfTab === "pages" ? "active" : ""}" id="gscPerfTabPages">همه‌ی صفحه‌ها (${faNum(data.pages_total)})</button>
          </div>
          <div class="gsc-filter-group">
            <label for="gscPerfLimit">تعداد ردیف:</label>
            <select id="gscPerfLimit" class="select-filter">
              ${[25, 50, 100, 500, 5000]
                .map((n) => `<option value="${n}" ${GscState.perfLimit === n ? "selected" : ""}>${n === 5000 ? "همه" : faNum(n) + " ردیف"}</option>`)
                .join("")}
            </select>
          </div>
        </div>
        <div class="table-responsive" id="gscPerfTableWrap"></div>
      </div>
    `;

    mountDualTrendChart(document.getElementById("gscPerfClicksChart"), data.trend?.series || [], {
      metric: "clicks",
      colorVar: "--accent-emerald",
      unitLabel: "کلیک",
    });
    mountDualTrendChart(document.getElementById("gscPerfImpChart"), data.trend?.series || [], {
      metric: "impressions",
      colorVar: "--accent-primary",
      unitLabel: "نمایش",
    });

    const renderPerfTable = () => {
      const wrap = document.getElementById("gscPerfTableWrap");
      if (!wrap) return;
      if (GscState.perfTab === "queries") {
        const rows = data.queries || [];
        wrap.innerHTML = rows.length
          ? `<table class="data-table">
              <thead><tr><th>عبارت جست‌وجو</th><th>نوع</th><th>کلیک</th><th>نمایش</th><th>CTR</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${rows
                  .map(
                    (q) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(q.query)}">${esc(q.query)}</button></td>
                    <td><span class="gsc-tag ${q.is_branded ? "brand" : "nonbrand"}">${q.is_branded ? "برند" : "غیربرند"}</span></td>
                    <td class="gsc-num">${faNum(q.clicks)}</td>
                    <td class="gsc-num">${faNum(q.impressions)}</td>
                    <td class="gsc-num">${faDec(q.ctr_pct, 1)}٪</td>
                    <td class="gsc-num">${faDec(q.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>`
          : `<div class="gsc-empty-mini">عبارتی با این فیلتر یافت نشد.</div>`;
      } else {
        const rows = data.pages || [];
        wrap.innerHTML = rows.length
          ? `<table class="data-table">
              <thead><tr><th>آدرس صفحه</th><th>کلیک</th><th>نمایش</th><th>CTR</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${rows
                  .map(
                    (pg) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(pg.url)}"><bdi dir="ltr">${esc(pg.short_url)}</bdi></button></td>
                    <td class="gsc-num">${faNum(pg.clicks)}</td>
                    <td class="gsc-num">${faNum(pg.impressions)}</td>
                    <td class="gsc-num">${faDec(pg.ctr_pct, 1)}٪</td>
                    <td class="gsc-num">${faDec(pg.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>`
          : `<div class="gsc-empty-mini">صفحه‌ای با این فیلتر یافت نشد.</div>`;
      }
    };
    renderPerfTable();

    // Filter bindings
    const cSel = document.getElementById("gscPerfCountry");
    const dSel = document.getElementById("gscPerfDevice");
    const bSel = document.getElementById("gscPerfBrand");
    const lSel = document.getElementById("gscPerfLimit");
    const sInp = document.getElementById("gscPerfSearch");
    const applyBtn = document.getElementById("gscPerfApplyBtn");

    if (cSel) cSel.addEventListener("change", () => { GscState.country = cSel.value; loadGscCurrentSub(); });
    if (dSel) dSel.addEventListener("change", () => { GscState.device = dSel.value; loadGscCurrentSub(); });
    if (bSel) bSel.addEventListener("change", () => { GscState.brandFilter = bSel.value; loadGscCurrentSub(); });
    if (lSel) lSel.addEventListener("change", () => { GscState.perfLimit = parseInt(lSel.value, 10) || 100; loadGscCurrentSub(); });
    if (applyBtn && sInp) applyBtn.addEventListener("click", () => { GscState.perfSearch = sInp.value.trim(); loadGscCurrentSub(); });
    if (sInp) sInp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); GscState.perfSearch = sInp.value.trim(); loadGscCurrentSub(); } });

    const tabQ = document.getElementById("gscPerfTabQueries");
    const tabP = document.getElementById("gscPerfTabPages");
    if (tabQ) tabQ.addEventListener("click", () => { GscState.perfTab = "queries"; tabQ.classList.add("active"); tabP.classList.remove("active"); renderPerfTable(); });
    if (tabP) tabP.addEventListener("click", () => { GscState.perfTab = "pages"; tabP.classList.add("active"); tabQ.classList.remove("active"); renderPerfTable(); });
  }

  // =========================================================================
  // 3. CHANGES VIEW (Period Diff + Weekday Z-Score Anomalies + Content Decay)
  // =========================================================================

  async function loadGscChanges(t, container) {
    const url = `/api/v1/projects/${encodeURIComponent(t)}/gsc/changes?days=${GscState.days}&country=${encodeURIComponent(GscState.country)}&device=${encodeURIComponent(GscState.device)}`;
    const data = await fetchGscJson(url);
    setStatusHeader(data);

    if (data.status !== "SUCCESS") {
      renderDisconnectedState(container, data);
      return;
    }

    const ch = data.changes || {};
    const pg = ch.pages || {};
    const qr = ch.queries || {};
    const anomalies = ch.weekday_anomalies || [];
    const decay = ch.content_decay || [];

    const tabs = [
      { id: "overview", label: "نمای کلی تغییرات" },
      { id: "pages_diff", label: `صفحه‌ها: رشد و افت (${faNum((pg.growth_count || 0) + (pg.drop_count || 0))})` },
      { id: "pages_flow", label: `صفحه‌ها: جدید و گمشده (${faNum((pg.new_count || 0) + (pg.lost_count || 0))})` },
      { id: "queries_diff", label: `کلمه‌ها: رشد و افت (${faNum((qr.growth_count || 0) + (qr.drop_count || 0))})` },
      { id: "queries_flow", label: `کلمه‌ها: جدید و گمشده (${faNum((qr.new_count || 0) + (qr.lost_count || 0))})` },
    ];

    const renderDiffSection = (diffObj, isPage) => {
      const gainAbs = Math.max(diffObj.total_gain_clicks || 0, 0);
      const lossAbs = Math.abs(diffObj.total_loss_clicks || 0);
      const sumAbs = Math.max(gainAbs + lossAbs, 1);
      const gainPct = Math.round((gainAbs / sumAbs) * 100);
      const lossPct = 100 - gainPct;
      const causes = diffObj.drop_causes || {};

      const filteredDrops = (diffObj.drop || []).filter(
        (d) => GscState.changesDropFilter === "ALL" || d.drop_cause === GscState.changesDropFilter
      );

      return `
        <div class="gsc-kpi-grid">
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${isPage ? "صفحه‌های با رشد" : "کلمه‌های با رشد"}</div><div class="gsc-kpi-value up">+${faNum(diffObj.total_gain_clicks)} کلیک</div><div class="gsc-kpi-period">${faNum(diffObj.growth_count)} مورد</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${isPage ? "صفحه‌های با افت" : "کلمه‌های با افت"}</div><div class="gsc-kpi-value down">${faNum(diffObj.total_loss_clicks)} کلیک</div><div class="gsc-kpi-period">${faNum(diffObj.drop_count)} مورد</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">خالص تغییر کلیک</div><div class="gsc-kpi-value">${diffObj.net_clicks >= 0 ? "+" : ""}${faNum(diffObj.net_clicks)}</div><div class="gsc-kpi-period">رشد منهای افت</div></div>
          <div class="gsc-kpi-card">
            <div class="gsc-kpi-label">ترازوی رشد و افت</div>
            <div class="gsc-balance-bar"><span class="up" style="width:${gainPct}%"></span><span class="down" style="width:${lossPct}%"></span></div>
            <div class="gsc-kpi-period">+${faNum(gainAbs)} سبز · −${faNum(lossAbs)} قرمز</div>
          </div>
        </div>

        <div class="gsc-two-col-grid">
          <div class="panel">
            <div class="panel-header"><h3>بیشترین رشد (${faNum(diffObj.growth_count)})</h3></div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${isPage ? "صفحه" : "کلمه"}</th><th>کلیک (قبل ← اخیر)</th><th>نمایش</th><th>جایگاه</th><th>سهم</th></tr></thead>
                <tbody>
                  ${(diffObj.growth || []).slice(0, 50)
                    .map(
                      (r) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                      <td class="gsc-num">${faNum(r.clicks_prior)} ← <strong>${faNum(r.clicks_current)}</strong> <span class="gsc-delta-pos">(+${faNum(r.clicks_delta)})</span></td>
                      <td class="gsc-num">${faNum(r.impressions_prior)} ← ${faNum(r.impressions_current)}</td>
                      <td class="gsc-num">${faDec(r.position_prior, 1)} ← ${faDec(r.position_current, 1)}</td>
                      <td class="gsc-num">${faDec(r.share_of_change_pct, 0)}٪</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="5" style="text-align:center;">موردی نیست.</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="gsc-guide-note"><strong>یعنی چه؟</strong> این موارد کلیک بیشتری گرفته‌اند. <strong>چه کنم؟</strong> الگوی عنوان، محتوا و لینک داخلی آن‌ها را به صفحات مشابه منتقل کنید.</div>
          </div>

          <div class="panel">
            <div class="panel-header">
              <h3>بیشترین افت (${faNum(filteredDrops.length)})</h3>
              <div class="gsc-cause-pills">
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "ALL" ? "active" : ""}" data-drop-filter="ALL">همه</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "LOW_IMPRESSIONS" ? "active" : ""}" data-drop-filter="LOW_IMPRESSIONS">کاهش نمایش (${faNum(causes.LOW_IMPRESSIONS)})</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "LOW_CTR" ? "active" : ""}" data-drop-filter="LOW_CTR">افت CTR (${faNum(causes.LOW_CTR)})</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "POSITION_DROP" ? "active" : ""}" data-drop-filter="POSITION_DROP">افت جایگاه (${faNum(causes.POSITION_DROP)})</button>
              </div>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${isPage ? "صفحه" : "کلمه"}</th><th>علت احتمالی</th><th>کلیک (قبل ← اخیر)</th><th>جایگاه</th></tr></thead>
                <tbody>
                  ${filteredDrops.slice(0, 50)
                    .map(
                      (r) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                      <td><span class="gsc-cause-tag">${dropCauseFa(r.drop_cause)}</span></td>
                      <td class="gsc-num">${faNum(r.clicks_prior)} ← <strong>${faNum(r.clicks_current)}</strong> <span class="gsc-delta-neg">(${faNum(r.clicks_delta)})</span></td>
                      <td class="gsc-num">${faDec(r.position_prior, 1)} ← ${faDec(r.position_current, 1)}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="4" style="text-align:center;">افت معناداری با این فیلتر یافت نشد.</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="gsc-guide-note"><strong>یعنی چه؟</strong> اگر جایگاه ثابت است و نمایش کم شده، احتمالاً تغییر فصلی است؛ اگر جایگاه یا CTR افت کرده، تایتل و محتوا را به‌روزرسانی کنید.</div>
          </div>
        </div>
      `;
    };

    const renderFlowSection = (diffObj, isPage) => `
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header"><h3>${isPage ? "صفحه‌های جدید دیده‌شده" : "کلمه‌های جدید"} (${faNum(diffObj.new_count)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${isPage ? "صفحه" : "کلمه"}</th><th>کلیک</th><th>نمایش</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${(diffObj.new || []).slice(0, 50)
                  .map(
                    (r) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                    <td class="gsc-num">${faNum(r.clicks)}</td>
                    <td class="gsc-num">${faNum(r.impressions)}</td>
                    <td class="gsc-num">${faDec(r.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="4" style="text-align:center;">مورد جدیدی در این بازه ثبت نشد.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h3>${isPage ? "صفحه‌های گمشده (بدون نمایش)" : "کلمه‌های ازدست‌رفته"} (${faNum(diffObj.lost_count)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${isPage ? "صفحه" : "کلمه"}</th><th>کلیک دوره‌ی قبل</th><th>نمایش قبل</th><th>جایگاه قبل</th></tr></thead>
              <tbody>
                ${(diffObj.lost || []).slice(0, 50)
                  .map(
                    (r) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                    <td class="gsc-num">${faNum(r.prior_clicks)}</td>
                    <td class="gsc-num">${faNum(r.prior_impressions)}</td>
                    <td class="gsc-num">${faDec(r.prior_position, 1)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="4" style="text-align:center;">مورد گمشده‌ای پیدا نشد.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    let subBodyHtml = "";
    if (GscState.changesTab === "pages_diff") subBodyHtml = renderDiffSection(pg, true);
    else if (GscState.changesTab === "pages_flow") subBodyHtml = renderFlowSection(pg, true);
    else if (GscState.changesTab === "queries_diff") subBodyHtml = renderDiffSection(qr, false);
    else if (GscState.changesTab === "queries_flow") subBodyHtml = renderFlowSection(qr, false);
    else {
      subBodyHtml = `
        ${renderDiffSection(pg, true)}
        <div class="gsc-two-col-grid">
          <div class="panel">
            <div class="panel-header">
              <div>
                <h3>ناهنجاری‌های آماری روزانه (Weekday Z-Score)</h3>
                <span class="gsc-sub-caption">مقایسه هر روز با میانگین همان روز هفته برای حذف خطای نوسان آخر هفته</span>
              </div>
              <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>تاریخ</th><th>نوع</th><th>کلیک روز</th><th>میانگین همان روز هفته</th><th>Z-Score</th></tr></thead>
                <tbody>
                  ${anomalies
                    .map(
                      (a) => `
                    <tr>
                      <td>${esc(a.jalali_date || a.date)}</td>
                      <td><span class="badge-status ${a.anomaly_type === "SPIKE" ? "active" : "failed"}">${a.anomaly_type === "SPIKE" ? "جهش غیرعادی" : "افت معنادار"}</span></td>
                      <td class="gsc-num">${faNum(a.clicks)}</td>
                      <td class="gsc-num">${faDec(a.weekday_mean, 1)}</td>
                      <td class="gsc-num" dir="ltr">${a.z_score > 0 ? "+" : ""}${a.z_score}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="5" style="text-align:center;">ناهنجاری آماری خارج از الگوی عادی هفته مشاهده نشد.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>

          <div class="panel">
            <div class="panel-header">
              <div>
                <h3>فرسایش محتوا (Content Decay)</h3>
                <span class="gsc-sub-caption">صفحاتی که هم‌زمان بالای ۲۰٪ افت کلیک و افت جایگاه داشته‌اند</span>
              </div>
              <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>صفحه</th><th>افت کلیک</th><th>جایگاه (قبل ← اخیر)</th><th>شدت</th></tr></thead>
                <tbody>
                  ${decay
                    .map(
                      (c) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(c.url)}"><bdi dir="ltr">${esc(c.short_url)}</bdi></button></td>
                      <td class="gsc-num gsc-delta-neg">${faNum(c.click_loss)} (${faDec(c.drop_percentage, 0)}٪−)</td>
                      <td class="gsc-num">${faDec(c.prior_position, 1)} ← ${faDec(c.current_position, 1)}</td>
                      <td>${priorityBadgeFa(c.decay_severity === "CRITICAL" ? "HIGH" : "MEDIUM")}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="4" style="text-align:center;">صفحه‌ای با الگوی فرسایش هم‌زمان رتبه و کلیک شناسایی نشد.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    }

    container.innerHTML = `
      <div class="subtab-bar">
        ${tabs
          .map(
            (tb) => `<button type="button" class="subtab-btn gsc-changes-tab ${GscState.changesTab === tb.id ? "active" : ""}" data-ch-tab="${tb.id}">${tb.label}</button>`
          )
          .join("")}
      </div>
      ${subBodyHtml}
    `;

    container.querySelectorAll(".gsc-changes-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        GscState.changesTab = btn.dataset.chTab;
        loadGscChanges(t, container);
      });
    });
    container.querySelectorAll("[data-drop-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        GscState.changesDropFilter = btn.dataset.dropFilter;
        loadGscChanges(t, container);
      });
    });
  }

  // =========================================================================
  // 4. INSIGHTS / GROWTH OPPORTUNITIES (With HHI & 1-Click Task Creation)
  // =========================================================================

  async function createTaskFromGscInsight(item) {
    const t = getTenant();
    const category = item.type === "LOW_CTR" || item.type === "STRIKING_DISTANCE" ? "ON_PAGE_SEO" : "TECHNICAL_SEO";
    const prio = item.priority === "HIGH" ? "HIGH" : item.priority === "MEDIUM" ? "MEDIUM" : "LOW";
    const title = item.query
      ? `[سرچ کنسول] ${item.type_label}: «${item.query}»`
      : `[سرچ کنسول] ${item.type_label}: ${item.short_page || "بهبود صفحه"}`;

    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          category,
          description: item.title,
          priority: prio,
          impact: item.priority === "HIGH" ? 5 : 4,
          effort: 2,
          confidence: 4,
          urgency: item.priority === "HIGH" ? 4 : 3,
          related_keywords: item.query ? [item.query] : [],
          related_urls: item.page ? [item.page] : [],
          source_finding: `GSC_${item.type}`,
          actor: "GSC_WEB_UI_OPERATOR",
        }),
      });
      if (res.ok) {
        toast("تسک سئو با موفقیت در میز کار ثبت شد.");
      } else {
        const err = await res.json().catch(() => ({}));
        toast(err.detail || "خطا در ثبت تسک.", "error");
      }
    } catch {
      toast("خطای شبکه هنگام ثبت تسک.", "error");
    }
  }

  async function loadGscInsights(t, container) {
    const url = `/api/v1/projects/${encodeURIComponent(t)}/gsc/insights?days=${GscState.days}&country=${encodeURIComponent(GscState.country)}&device=${encodeURIComponent(GscState.device)}`;
    const data = await fetchGscJson(url);
    setStatusHeader(data);

    if (data.status !== "SUCCESS") {
      renderDisconnectedState(container, data);
      return;
    }

    const ins = data.insights || {};
    const c = ins.counts || {};
    const filterTabs = [
      { id: "all", label: `همه‌ی کارها (${faNum(c.all)})` },
      { id: "striking_distance", label: `نزدیک به صفحه اول (${faNum(c.striking_distance)})` },
      { id: "low_ctr", label: `نرخ کلیک پایین (${faNum(c.low_ctr)})` },
      { id: "cannibalization", label: `رقابت صفحه‌ها با HHI (${faNum(c.cannibalization)})` },
      { id: "click_drops", label: `افت کلیک (${faNum(c.click_drops)})` },
      { id: "burned_queries", label: `کلمات سوخته (${faNum(c.burned_queries)})` },
    ];

    const list =
      GscState.insightsFilter === "all"
        ? ins.items || []
        : (ins.groups && ins.groups[GscState.insightsFilter]) || [];

    container.innerHTML = `
      <div class="gsc-kpi-grid three">
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">کل کارهای پیشنهادی</div><div class="gsc-kpi-value">${faNum(ins.total_count)}</div><div class="gsc-kpi-period">اولویت بالا: ${faNum(ins.high_priority_count)} مورد</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-head"><span class="gsc-kpi-label">تخمین کلیک قابل‌کسب در ماه</span><span class="provenance-tag hypothesis">MODEL_HYPOTHESIS</span></div><div class="gsc-kpi-value">≈ +${faNum(ins.estimated_monthly_gain)}</div><div class="gsc-kpi-period">تخمین بر اساس منحنی استاندارد CTR (تضمین نیست)</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">تضاد صفحه‌ها (Cannibalization)</div><div class="gsc-kpi-value">${faNum(c.cannibalization)}</div><div class="gsc-kpi-period">سنجش‌شده با شاخص تمرکز ریاضی HHI</div></div>
      </div>

      <div class="subtab-bar">
        ${filterTabs
          .map(
            (ft) => `<button type="button" class="subtab-btn gsc-ins-filter ${GscState.insightsFilter === ft.id ? "active" : ""}" data-ins-filter="${ft.id}">${ft.label}</button>`
          )
          .join("")}
      </div>

      <div class="panel">
        <div class="table-responsive">
          <table class="data-table">
            <thead>
              <tr>
                <th>اولویت</th>
                <th>اقدام و شرح فرصت</th>
                <th>نوع</th>
                <th>تأثیر تخمینی / HHI</th>
                <th>عملیات</th>
              </tr>
            </thead>
            <tbody id="gscInsightsBody">
              ${
                list.length
                  ? list
                      .map(
                        (it, idx) => `
                <tr>
                  <td>${priorityBadgeFa(it.priority)}</td>
                  <td>
                    <div class="gsc-ins-title">${esc(it.title)}</div>
                    ${
                      it.type === "CANNIBALIZATION" && Array.isArray(it.pages)
                        ? `<div class="gsc-cannibal-pages">
                            ${it.pages
                              .slice(0, 3)
                              .map(
                                (pg) => `<span class="gsc-cannibal-chip"><bdi dir="ltr">${esc(pg.short_page)}</bdi> — سهم ${faDec(pg.impression_share, 0)}٪ (رتبه ${faDec(pg.position, 1)})</span>`
                              )
                              .join("")}
                          </div>`
                        : it.short_page
                        ? `<div class="gsc-ins-meta"><bdi dir="ltr">${esc(it.short_page)}</bdi></div>`
                        : ""
                    }
                  </td>
                  <td><span class="gsc-cause-tag">${esc(it.type_label)}</span></td>
                  <td class="gsc-num">
                    ${
                      it.type === "CANNIBALIZATION"
                        ? `<span title="شاخص هرفیندال-هیرشمن؛ عدد پایین‌تر یعنی رقابت شدیدتر">HHI: ${faNum(Math.round(it.hhi_index || 0))}</span>`
                        : it.estimated_monthly_gain
                        ? `≈ +${faNum(it.estimated_monthly_gain)} کلیک`
                        : "—"
                    }
                  </td>
                  <td>
                    <div class="gsc-row-actions">
                      <button type="button" class="btn btn-primary btn-xs gsc-btn-create-task" data-idx="${idx}">+ ثبت تسک</button>
                      <button type="button" class="btn btn-secondary btn-xs" data-explore-type='${it.query ? "query" : "url"}' data-explore-val="${esc(it.query || it.page)}">کاوشگر</button>
                    </div>
                  </td>
                </tr>
              `
                      )
                      .join("")
                  : `<tr><td colspan="5" style="text-align:center; padding:24px;">در این دسته‌بندی موردی یافت نشد.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelectorAll(".gsc-ins-filter").forEach((btn) => {
      btn.addEventListener("click", () => {
        GscState.insightsFilter = btn.dataset.insFilter;
        loadGscInsights(t, container);
      });
    });

    container.querySelectorAll(".gsc-btn-create-task").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.dataset.idx, 10);
        if (list[idx]) createTaskFromGscInsight(list[idx]);
      });
    });
  }

  // =========================================================================
  // 5. INDEX HEALTH VIEW
  // =========================================================================

  async function runSingleInspection(t, urlStr, container) {
    toast("در حال استعلام زنده از Google URL Inspection API...");
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/index-health/inspect`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: urlStr }),
      });
      const data = await res.json();
      if (data.status === "SUCCESS") {
        toast(`وضعیت صفحه بررسی شد: ${data.coverage_state || data.indexing_state}`);
        loadGscIndexHealth(t, container);
      } else {
        toast(data.error || "خطا در استعلام وضعیت ایندکس.", "error");
      }
    } catch {
      toast("خطای ارتباط در استعلام URL.", "error");
    }
  }

  async function loadGscIndexHealth(t, container) {
    const data = await fetchGscJson(`/api/v1/projects/${encodeURIComponent(t)}/gsc/index-health`);
    setStatusHeader(data);

    if (!data.connected) {
      renderDisconnectedState(container, data);
      return;
    }

    const s = data.summary || {};
    const sitemaps = data.sitemaps || [];
    const inspections = data.inspections || [];
    const candidates = data.candidate_urls || [];

    container.innerHTML = `
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3>استعلام زنده وضعیت ایندکس صفحه (URL Inspection API)</h3>
            <span class="gsc-sub-caption">بررسی مستقیم وضعیت ایندکس، کانونیکال گوگل و آخرین زمان خزش در گوگل</span>
          </div>
          <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
        </div>
        <form id="gscInspectForm" class="gsc-inline-form">
          <input type="text" id="gscInspectInput" class="search-input" dir="ltr" placeholder="https://example.com/page-path/ or /page-path/">
          <button type="submit" class="btn btn-primary btn-sm">استعلام زنده ایندکس</button>
        </form>
      </div>

      <div class="gsc-kpi-grid">
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">سایت‌مپ‌های ثبت‌شده</div><div class="gsc-kpi-value">${faNum(s.sitemaps_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">صفحات استعلام‌شده</div><div class="gsc-kpi-value">${faNum(s.inspected_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">ایندکس‌شده (تایید شده)</div><div class="gsc-kpi-value up">${faNum(s.indexed_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">دارای خطا / عدم ایندکس</div><div class="gsc-kpi-value down">${faNum(s.not_indexed_count)}</div></div>
      </div>

      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header"><h3>سایت‌مپ‌های سرچ کنسول</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>مسیر سایت‌مپ</th><th>خطا</th><th>هشدار</th><th>آخرین دریافت</th></tr></thead>
              <tbody>
                ${sitemaps
                  .map(
                    (sm) => `
                  <tr>
                    <td><bdi dir="ltr">${esc(sm.path)}</bdi></td>
                    <td class="gsc-num">${faNum(sm.errors)}</td>
                    <td class="gsc-num">${faNum(sm.warnings)}</td>
                    <td>${faSyncTime(sm.last_downloaded)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="4" style="text-align:center;">سایت‌مپی در سرچ کنسول ثبت نشده است.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h3>صفحات بررسی‌شده اخیر (${faNum(inspections.length)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>صفحه</th><th>وضعیت پوشش</th><th>کانونیکال</th><th>آخرین خزش</th></tr></thead>
              <tbody>
                ${inspections
                  .map(
                    (i) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(i.url)}"><bdi dir="ltr">${esc(i.url)}</bdi></button></td>
                    <td><span class="badge-status ${String(i.indexing_state).includes("PASS") ? "active" : "failed"}">${esc(i.coverage_state || i.indexing_state)}</span></td>
                    <td><bdi dir="ltr" style="font-size:0.78rem;">${esc(i.google_canonical || "-")}</bdi></td>
                    <td>${faSyncTime(i.last_crawl_time)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="4" style="text-align:center;">هنوز صفحه‌ای استعلام نشده است. از فرم بالا یا جدول زیر شروع کنید.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><h3>صفحات هدف معماری برای پایش ایندکس (${faNum(candidates.length)})</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>صفحه</th><th>کلمه کلیدی اصلی</th><th>نمایش</th><th>وضعیت</th><th>عملیات</th></tr></thead>
            <tbody>
              ${candidates.slice(0, 40)
                .map(
                  (c) => `
                <tr>
                  <td><bdi dir="ltr">${esc(c.short_url)}</bdi></td>
                  <td>${esc(c.primary_keyword)}</td>
                  <td class="gsc-num">${faNum(c.gsc_impressions)}</td>
                  <td><span class="badge-status ${c.inspected ? "active" : "pending"}">${esc(c.coverage_state)}</span></td>
                  <td><button type="button" class="btn btn-secondary btn-xs gsc-btn-inspect-url" data-url="${esc(c.url)}">استعلام زنده</button></td>
                </tr>
              `
                )
                .join("") || `<tr><td colspan="5" style="text-align:center;">صفحه‌ای در صف پایش نیست.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    const form = document.getElementById("gscInspectForm");
    const inp = document.getElementById("gscInspectInput");
    if (form && inp) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const u = inp.value.trim();
        if (!u) return;
        runSingleInspection(t, u, container);
      });
    }

    container.querySelectorAll(".gsc-btn-inspect-url").forEach((btn) => {
      btn.addEventListener("click", () => runSingleInspection(t, btn.dataset.url, container));
    });
  }

  // =========================================================================
  // 6. EXPLORER VIEW
  // =========================================================================

  async function loadGscExplorer(t, container) {
    const url = `/api/v1/projects/${encodeURIComponent(t)}/gsc/explorer?target_type=${encodeURIComponent(GscState.explorerType)}&q=${encodeURIComponent(GscState.explorerQuery)}&days=${GscState.days}`;
    const data = await fetchGscJson(url);
    setStatusHeader(data);

    if (data.status !== "SUCCESS") {
      renderDisconnectedState(container, data);
      return;
    }

    const qStr = data.query || "";
    const sum = data.summary || {};
    const hhi = data.hhi || null;
    const insp = data.inspection || null;
    const related = data.related_items || [];
    const sug = data.suggestions || {};

    container.innerHTML = `
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3>کاوشگر دقیق کلمه، صفحه و پوشه</h3>
            <span class="gsc-sub-caption">بررسی جزئیات یک عبارت یا آدرس خاص همراه با روند روزانه و رقابت صفحه‌ها (HHI)</span>
          </div>
          <div class="subtab-bar" style="margin-bottom:0;">
            <button type="button" class="subtab-btn ${GscState.explorerType === "query" ? "active" : ""}" id="gscExpTypeQuery">کلمه کلیدی</button>
            <button type="button" class="subtab-btn ${GscState.explorerType === "url" ? "active" : ""}" id="gscExpTypeUrl">آدرس صفحه / پوشه</button>
          </div>
        </div>
        <form id="gscExpForm" class="gsc-inline-form">
          <input type="text" id="gscExpInput" class="search-input" dir="auto" value="${esc(qStr)}" placeholder="${GscState.explorerType === "query" ? "عبارت جست‌وجو را بنویسید (مثلاً: تعمیر بخور سرد)..." : "آدرس صفحه یا بخشی از URL را بنویسید (مثلاً: /تعمیر-بخور-سرد-و-گرم/)..."}">
          <button type="submit" class="btn btn-primary btn-sm">تحلیل در کاوشگر</button>
        </form>
        ${
          !qStr && (sug.queries?.length || sug.pages?.length)
            ? `<div class="gsc-sug-chips">
                <span>پیشنهادهای سریع:</span>
                ${(GscState.explorerType === "query" ? sug.queries : sug.pages || [])
                  .slice(0, 8)
                  .map(
                    (s) => `<button type="button" class="gsc-chip-btn" data-explore-type='${GscState.explorerType}' data-explore-val="${esc(s)}">${GscState.explorerType === "url" ? `<bdi dir="ltr">${esc(s)}</bdi>` : esc(s)}</button>`
                  )
                  .join("")}
              </div>`
            : ""
        }
      </div>

      ${
        qStr
          ? `
        <div class="gsc-kpi-grid">
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">کلیک در بازه</div><div class="gsc-kpi-value">${faNum(sum.clicks)}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">نمایش در بازه</div><div class="gsc-kpi-value">${faNum(sum.impressions)}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">نرخ کلیک (CTR)</div><div class="gsc-kpi-value">${faDec(sum.ctr_pct, 1)}٪</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">میانگین جایگاه</div><div class="gsc-kpi-value">${faDec(sum.avg_position, 1)}</div></div>
        </div>

        ${
          (data.daily_series || []).length
            ? `<div class="panel">
                <div class="panel-header"><h3>روند روزانه برای «${esc(qStr)}»</h3></div>
                <div id="gscExpDailyChart"></div>
              </div>`
            : ""
        }

        ${
          hhi
            ? `<div class="panel">
                <div class="panel-header">
                  <div>
                    <h3>تحلیل رقابت صفحه‌ها برای این عبارت (شاخص تمرکز HHI)</h3>
                    <span class="gsc-sub-caption">شاخص HHI: ${faNum(Math.round(hhi.hhi_index))} از ۱۰,۰۰۰ • تعداد صفحات رتبه‌دار: ${faNum(hhi.pages_competing_count)}</span>
                  </div>
                  <span class="badge-status ${hhi.risk_level === "LOW_RISK_DOMINANT_PAGE" ? "active" : "failed"}">${esc(hhi.risk_level)}</span>
                </div>
              </div>`
            : ""
        }

        ${
          data.target_type === "url" && data.resolved_url
            ? `<div class="panel">
                <div class="panel-header">
                  <div>
                    <h3>وضعیت ایندکس صفحه</h3>
                    <div style="font-size:0.82rem; color:var(--text-muted);"><bdi dir="ltr">${esc(data.resolved_url)}</bdi></div>
                  </div>
                  <button type="button" class="btn btn-secondary btn-xs" id="gscExpInspectBtn">استعلام زنده ایندکس</button>
                </div>
                ${
                  insp
                    ? `<div class="gsc-mini-stats-4">
                        <div class="gsc-mini-box info"><div class="gsc-mini-val" style="font-size:0.95rem;">${esc(insp.coverage_state)}</div><div class="gsc-mini-lbl">وضعیت پوشش</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.85rem;"><bdi dir="ltr">${esc(insp.google_canonical || "-")}</bdi></div><div class="gsc-mini-lbl">کانونیکال گوگل</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.9rem;">${esc(insp.crawled_as || "-")}</div><div class="gsc-mini-lbl">نوع خزش</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.85rem;">${faSyncTime(insp.last_crawl_time)}</div><div class="gsc-mini-lbl">آخرین خزش</div></div>
                      </div>`
                    : `<div class="gsc-empty-mini">این صفحه هنوز استعلام زنده نشده است؛ برای بررسی وضعیت ایندکس دکمه بالا را بزنید.</div>`
                }
              </div>`
            : ""
        }

        <div class="panel">
          <div class="panel-header">
            <h3>${data.target_type === "query" ? "صفحات نمایش‌داده‌شده برای این کلمه" : "عبارت‌های رتبه‌دار این صفحه"} (${faNum(related.length)})</h3>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${data.target_type === "query" ? "صفحه" : "عبارت"}</th><th>کلیک</th><th>نمایش</th><th>CTR</th><th>جایگاه</th></tr></thead>
              <tbody>
                ${related
                  .map(
                    (r) => `
                  <tr>
                    <td>
                      ${
                        data.target_type === "query"
                          ? `<button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(r.page)}"><bdi dir="ltr">${esc(r.short_page)}</bdi></button>`
                          : `<button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(r.query)}">${esc(r.query)}</button>`
                      }
                    </td>
                    <td class="gsc-num">${faNum(r.clicks)}</td>
                    <td class="gsc-num">${faNum(r.impressions)}</td>
                    <td class="gsc-num">${faDec(r.ctr_pct, 1)}٪</td>
                    <td class="gsc-num">${faDec(r.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="5" style="text-align:center;">موردی یافت نشد.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `
          : ""
      }
    `;

    if (qStr && (data.daily_series || []).length) {
      mountDualTrendChart(document.getElementById("gscExpDailyChart"), data.daily_series, {
        metric: "clicks",
        colorVar: "--accent-primary",
        unitLabel: "کلیک",
      });
    }

    const expForm = document.getElementById("gscExpForm");
    const expInput = document.getElementById("gscExpInput");
    const tQ = document.getElementById("gscExpTypeQuery");
    const tU = document.getElementById("gscExpTypeUrl");
    if (tQ) tQ.addEventListener("click", () => { GscState.explorerType = "query"; loadGscExplorer(t, container); });
    if (tU) tU.addEventListener("click", () => { GscState.explorerType = "url"; loadGscExplorer(t, container); });
    if (expForm && expInput) {
      expForm.addEventListener("submit", (e) => {
        e.preventDefault();
        GscState.explorerQuery = expInput.value.trim();
        loadGscExplorer(t, container);
      });
    }
    const expInspectBtn = document.getElementById("gscExpInspectBtn");
    if (expInspectBtn && data.resolved_url) {
      expInspectBtn.addEventListener("click", () => runSingleInspection(t, data.resolved_url, container));
    }
  }
})();
