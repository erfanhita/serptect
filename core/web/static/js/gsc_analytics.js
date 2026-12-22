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
    lastHeaderData: null,
    lastInsightsCount: 0,
  };

  function tx(enText, faText, vars) {
    if (window.SerpTectI18n && typeof window.SerpTectI18n.tx === "function") {
      return window.SerpTectI18n.tx(enText, faText, vars);
    }
    let out = enText;
    if (vars && typeof out === "string") {
      out = out.replace(/\{([a-zA-Z0-9_]+)\}/g, (m, k) =>
        vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : m
      );
    }
    return out;
  }

  function isFa() {
    return Boolean(window.SerpTectI18n && window.SerpTectI18n.getLang() === "fa");
  }

  function getDir() {
    return window.SerpTectI18n ? window.SerpTectI18n.getDir() : "ltr";
  }

  function fmtDateLabel(gregorian, jalali) {
    if (isFa()) return jalali || gregorian || "";
    return gregorian || jalali || "";
  }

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
    if (v === null || v === undefined || Number.isNaN(Number(v))) {
      return window.SerpTectI18n ? window.SerpTectI18n.formatNumber(0) : "0";
    }
    return window.SerpTectI18n
      ? window.SerpTectI18n.formatNumber(Number(v))
      : Number(v).toLocaleString("en-US");
  }

  function faDec(v, decimals = 1) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) {
      return window.SerpTectI18n ? window.SerpTectI18n.formatNumber(0) : "0";
    }
    if (window.SerpTectI18n) {
      return window.SerpTectI18n.formatNumber(Number(v), {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      });
    }
    return Number(v).toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function faSyncTime(isoStr) {
    if (!isoStr) return tx("Unknown", "نامشخص");
    if (window.SerpTectI18n && typeof window.SerpTectI18n.formatDateTime === "function") {
      return window.SerpTectI18n.formatDateTime(isoStr);
    }
    try {
      const d = new Date(isoStr);
      return (
        d.toLocaleDateString("en-US") +
        " " +
        d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })
      );
    } catch {
      return isoStr;
    }
  }

  function toast(msg, type = "success") {
    if (typeof window.showToast === "function") window.showToast(msg, type);
  }

  function getTenant() {
    return (window.State && window.State.activeTenant) || "";
  }

  function resetGscState() {
    GscState.lastTenant = null;
    GscState.cachedPayloads = {};
    GscState.lastHeaderData = null;
    GscState.lastInsightsCount = 0;
    GscState.explorerQuery = "";
    const insBadge = document.getElementById("gscInsightsBadge");
    if (insBadge) {
      insBadge.textContent = "";
      insBadge.style.display = "none";
    }
    const dot = document.getElementById("navGscConnDot");
    if (dot) dot.className = "gsc-conn-dot";
  }
  window.resetGscState = resetGscState;

  function dropCauseFa(code) {
    switch (code) {
      case "LOW_IMPRESSIONS":
        return tx("Impression drop", "کاهش نمایش");
      case "LOW_CTR":
        return tx("CTR drop", "افت نرخ کلیک");
      case "POSITION_DROP":
        return tx("Position drop", "افت جایگاه");
      default:
        return tx("Unknown", "نامشخص");
    }
  }

  function priorityBadgeFa(prio) {
    const p = String(prio || "LOW").toUpperCase();
    if (p === "HIGH") return `<span class="gsc-prio high">${tx("High", "بالا")}</span>`;
    if (p === "MEDIUM") return `<span class="gsc-prio medium">${tx("Medium", "متوسط")}</span>`;
    return `<span class="gsc-prio low">${tx("Low", "کم")}</span>`;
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

    // Import GSC CSV / ZIP button & modal handlers
    const importBtn = document.getElementById("gscImportCsvBtn");
    const submitImportBtn = document.getElementById("gscImportSubmitBtn");
    if (importBtn) {
      importBtn.addEventListener("click", () => {
        const statusEl = document.getElementById("gscImportStatus");
        if (statusEl) statusEl.textContent = "";
        const m = document.getElementById("gscImportModal");
        if (m) m.classList.add("active");
      });
    }
    if (submitImportBtn) {
      submitImportBtn.addEventListener("click", handleGscCsvUpload);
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
    overview: { en: "Search Console — Overview", fa: "سرچ کنسول — نمای کلی" },
    performance: { en: "Search Console — Full Performance", fa: "سرچ کنسول — عملکرد کامل سایت" },
    changes: { en: "Search Console — Changes & Anomalies", fa: "سرچ کنسول — تغییرات و ناهنجاری‌ها" },
    insights: { en: "Search Console — Growth Opportunities", fa: "سرچ کنسول — فرصت‌های رشد" },
    index_health: { en: "Search Console — Index Health", fa: "سرچ کنسول — سلامت ایندکس" },
    explorer: { en: "Search Console — Query & Page Explorer", fa: "سرچ کنسول — کاوشگر کلمه و صفحه" },
  };

  function getGscSubTitle(sub) {
    const entry = GSC_SUB_TITLES[sub];
    if (entry) return tx(entry.en, entry.fa);
    return tx("Google Search Console Analytics", "تحلیل سرچ کنسول گوگل");
  }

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
      heading.textContent = getGscSubTitle(GscState.activeSub);
    }
  }

  window.syncGscNavActiveState = syncGscNavActiveState;

  window.refreshGscSidebarStatus = async function () {
    try {
      const t = getTenant();
      if (!t) {
        resetGscState();
        return;
      }
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/overview?days=${GscState.days}&sync_if_empty=false`);
      if (!res.ok) return;
      const data = await res.json();
      setStatusHeader(data);
      const insBadge = document.getElementById("gscInsightsBadge");
      const cnt = data?.insights_preview?.total_count || 0;
      GscState.lastInsightsCount = cnt;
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
      containerEl.innerHTML = `<div class="gsc-empty-mini">${tx("No chart data available for this period.", "داده‌ای برای رسم نمودار در این بازه موجود نیست.")}</div>`;
      return;
    }

    const metric = opts.metric || "clicks";
    const currKey = metric === "impressions" ? "impressions" : "clicks";
    const priorKey = metric === "impressions" ? "prior_impressions" : "prior_clicks";
    const colorVar = opts.colorVar || "--accent-emerald";
    const unitLabel = opts.unitLabel || tx("clicks", "کلیک");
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
        return `<text x="${x}" y="${H - 10}" text-anchor="${anchor}" fill="var(--text-dim)" font-size="11">${esc(fmtDateLabel(series[idx].date, series[idx].jalali_date))}</text>`;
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
        <div class="gsc-chart-tooltip" dir="${getDir()}" style="display:none;"></div>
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
          <span class="gsc-tip-date">${esc(fmtDateLabel(d.date, d.jalali_full || d.jalali_date))}</span>
          <strong class="gsc-tip-val">${faNum(cVal)} ${unitLabel}</strong>
        </div>
        ${
          d.prior_date || d.prior_jalali_date
            ? `<div class="gsc-tip-row muted">
                <span class="gsc-tip-dot dashed"></span>
                <span class="gsc-tip-date">${tx("Prior period ({date})", "دوره قبل ({date})", { date: esc(fmtDateLabel(d.prior_date, d.prior_jalali_date)) })}</span>
                <strong class="gsc-tip-val">${faNum(pVal)} ${unitLabel}</strong>
              </div>`
            : ""
        }
        <div class="gsc-tip-delta ${diffCls}">${tx("Change: {sign}{diff} ({sign}{pct}%)", "تغییر: {sign}{diff} ({sign}{pct}٪)", { sign: diffSign, diff: faNum(diff), pct: faNum(diffPct) })}</div>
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
    GscState.lastHeaderData = data;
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
      badge.textContent = connected
        ? tx("Search Console Connected", "سرچ کنسول وصل است")
        : tx("Connection Required", "نیازمند اتصال");
      badge.className = `badge-status ${connected ? "active" : "pending"}`;
    }
    if (propLabel) {
      const pUrl = (data && data.property && (data.property.site_url || data.property.property_id)) || "";
      propLabel.innerHTML = pUrl ? `<bdi dir="ltr">${esc(pUrl)}</bdi>` : "";
    }
    if (freshEl) {
      const p = (data && data.period) || {};
      const throughLabel = fmtDateLabel(p.data_through_date, p.data_through_jalali);
      if (throughLabel) {
        freshEl.textContent = tx(
          "Data through {date} • Last sync: {time}",
          "داده تا {date} • آخرین همگام‌سازی: {time}",
          { date: throughLabel, time: faSyncTime(p.last_synced_at) }
        );
      } else {
        freshEl.textContent = tx(
          "Powered by official Search Console data",
          "بر پایه داده رسمی سرچ کنسول"
        );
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
      ? tx("Web server restart required", "سرور وب نیاز به راه‌اندازی مجدد دارد")
      : isEmptyCache
      ? tx("No cached Search Console data yet", "هنوز داده‌ای در کش سرچ کنسول ذخیره نشده است")
      : status === "FIXTURE_TENANT"
      ? tx("Offline demo project (no Search Console connection)", "پروژه آزمایشی آفلاین (بدون اتصال سرچ کنسول)")
      : tx("Search Console is not configured for this project yet", "اتصال سرچ کنسول برای این پروژه هنوز پیکربندی نشده است");
    const desc = isRestart
      ? tx(
          "New Search Console routes were added to the backend, but the running server process on port 8000 is outdated. Stop and restart the web server.",
          "مسیرهای جدید سرچ کنسول به بک‌اند اضافه شده‌اند اما فرآیند فعلی سرور روی پورت ۸۰۰۰ قدیمی است. سرور وب را ببندید و دوباره اجرا کنید."
        )
      : isEmptyCache
      ? tx(
          "Your Search Console property is connected. Click below to fetch daily history, queries, and pages from Google.",
          "پراپرتی سرچ کنسول متصل است؛ برای دریافت تاریخچه روزانه، کلمات کلیدی و صفحات از گوگل، دکمه زیر را بزنید."
        )
      : tx(
          "No fabricated data is generated (Zero Fabrication). To view Search Console reports, add the Service Account email with Read-Only access in Google Search Console, or select a connected project.",
          "هیچ داده جعلی ساخته نمی‌شود (Zero Fabrication). برای نمایش گزارش‌های سرچ کنسول، ایمیل Service Account را با دسترسی فقط‌خواندنی در Google Search Console اضافه کنید یا یک پروژه متصل انتخاب کنید."
        );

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
            ? `<div class="gsc-state-meta">${tx("Project domain:", "دامنه پروژه:")} <bdi dir="ltr">${esc(prop.site_url)}</bdi></div>`
            : ""
        }
        ${
          isRestart
            ? `<button type="button" class="btn btn-primary" onclick="window.loadSearchConsoleView()">${tx("Retry Connection", "بررسی مجدد اتصال")}</button>`
            : isEmptyCache
            ? `<button type="button" class="btn btn-primary" onclick="window.syncGscLive(true)">${tx("Fetch Initial Snapshot", "دریافت اولین اسنپ‌شات از سرچ کنسول")}</button>`
            : `<button type="button" class="btn btn-secondary" onclick="window.switchTab('settings_hub')">${tx("Check Connection Settings", "بررسی تنظیمات اتصال")}</button>`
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
      btn.textContent = tx("Syncing...", "در حال همگام‌سازی...");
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
        toast(tx("Search Console data updated successfully.", "داده‌های سرچ کنسول با موفقیت به‌روزرسانی شد."));
        GscState.cachedPayloads = {};
        loadGscCurrentSub();
      } else {
        toast(data.error || data.message || tx("Sync failed.", "همگام‌سازی انجام نشد."), "error");
      }
    } catch (err) {
      toast(tx("Server connection error while syncing Search Console.", "خطا در ارتباط با سرور هنگام همگام‌سازی سرچ کنسول."), "error");
    } finally {
      GscState.syncInProgress = false;
      if (btn) {
        btn.disabled = false;
        btn.textContent = tx("Live Sync", "همگام‌سازی زنده");
      }
    }
  }
  window.syncGscLive = syncGscLive;

  async function loadGscCurrentSub() {
    const t = getTenant();
    const body = document.getElementById("gscContentStage");
    if (!t) {
      resetGscState();
      const impStage = document.getElementById("gscImportedStage");
      if (impStage) impStage.innerHTML = "";
      if (body) {
        body.innerHTML = `<div class="panel gsc-state-panel"><h3>${tx("No active project selected", "پروژه فعالی انتخاب نشده است")}</h3><p>${tx("Create or select a project to inspect Search Console analytics.", "برای مشاهده تحلیل سرچ کنسول، یک پروژه ایجاد یا انتخاب کنید.")}</p></div>`;
      }
      return;
    }
    loadGscImportedPanel();
    if (GscState.lastTenant !== t) {
      GscState.lastTenant = t;
      GscState.cachedPayloads = {};
      GscState.explorerQuery = "";
    }

    if (!body) return;

    body.innerHTML = `
      <div class="gsc-skeleton-grid">
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
        <div class="gsc-skeleton-card"></div>
      </div>
      <div class="gsc-skeleton-panel">${tx("Loading Search Console data...", "در حال بارگذاری داده‌های سرچ کنسول...")}</div>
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
          <h3>${tx("Failed to load Search Console data", "خطا در دریافت داده‌های سرچ کنسول")}</h3>
          <p>${tx("Something went wrong while loading this section. Please try again.", "در بارگذاری این بخش مشکلی پیش آمد. لطفاً دوباره تلاش کنید.")}</p>
          <button type="button" class="btn btn-primary btn-sm" onclick="window.loadSearchConsoleView()">${tx("Retry", "تلاش مجدد")}</button>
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
    GscState.lastInsightsCount = ins.total_count || 0;
    if (insBadge) {
      if ((ins.total_count || 0) > 0) {
        insBadge.textContent = faNum(ins.total_count);
        insBadge.style.display = "inline-flex";
      } else {
        insBadge.style.display = "none";
      }
    }

    const deltaBadge = (val, invertGood = false, isSteps = false) => {
      const n = Number(val || 0);
      const isGood = invertGood ? n > 0 : n >= 0;
      const cls = n === 0 ? "flat" : isGood ? "up" : "down";
      const arrow = n > 0 ? "↑" : n < 0 ? "↓" : "";
      const valStr = faDec(Math.abs(n), 1);
      const text = isSteps
        ? n >= 0
          ? tx("{val} positions better vs prior period", "{val} پله بهتر از دوره‌ی قبل", { val: valStr })
          : tx("{val} positions worse vs prior period", "{val} پله بدتر از دوره‌ی قبل", { val: valStr })
        : n >= 0
        ? tx("{val}% better vs prior period", "{val}٪ بهتر از دوره‌ی قبل", { val: valStr })
        : tx("{val}% worse vs prior period", "{val}٪ بدتر از دوره‌ی قبل", { val: valStr });
      return `<div class="gsc-kpi-delta ${cls}"><span>${arrow} ${text}</span></div>`;
    };

    const buckets = pos.buckets || [];
    const totalQ = Math.max(pos.total_queries || 1, 1);
    const currFrom = fmtDateLabel(p.date_from, p.jalali_from);
    const currTo = fmtDateLabel(p.date_to, p.jalali_to);
    const priorFrom = fmtDateLabel(p.prior_from, p.prior_jalali_from);
    const priorTo = fmtDateLabel(p.prior_to, p.prior_jalali_to);
    const lastDaysLabel = tx("Last {days} days", "{days} روز اخیر", { days: faNum(p.days) });

    container.innerHTML = `
      <!-- 4 Sparkline KPI Cards -->
      <div class="gsc-kpi-grid">
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">${tx("Clicks", "کلیک")}</span>
            <span class="gsc-kpi-period">${lastDaysLabel}</span>
          </div>
          <div class="gsc-kpi-value">${faNum(k.clicks?.value)}</div>
          ${deltaBadge(k.clicks?.delta_pct)}
          ${renderGscSparkline(k.clicks?.sparkline, (k.clicks?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpClicks")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">${tx("Impressions", "نمایش")}</span>
            <span class="gsc-kpi-period">${lastDaysLabel}</span>
          </div>
          <div class="gsc-kpi-value">${faNum(k.impressions?.value)}</div>
          ${deltaBadge(k.impressions?.delta_pct)}
          ${renderGscSparkline(k.impressions?.sparkline, (k.impressions?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpImp")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">${tx("Click-through Rate (CTR)", "نرخ کلیک (CTR)")}</span>
            <span class="gsc-kpi-period">${lastDaysLabel}</span>
          </div>
          <div class="gsc-kpi-value">${faDec(k.ctr?.value, 1)}${tx("%", "٪")}</div>
          ${deltaBadge(k.ctr?.delta_pct)}
          ${renderGscSparkline(k.ctr?.sparkline, (k.ctr?.delta_pct || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpCtr")}
        </div>

        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">${tx("Average Position", "میانگین جایگاه")}</span>
            <span class="gsc-kpi-period">${lastDaysLabel}</span>
          </div>
          <div class="gsc-kpi-value">${faDec(k.position?.value, 1)}</div>
          ${deltaBadge(k.position?.delta_steps, true, true)}
          ${renderGscSparkline(k.position?.sparkline, (k.position?.delta_steps || 0) >= 0 ? "--accent-emerald" : "--accent-rose", "gscSpPos")}
        </div>
      </div>

      <!-- Trend Chart + Position Distribution -->
      <div class="gsc-split-grid">
        <div class="panel gsc-trend-panel">
          <div class="panel-header">
            <div>
              <h3>${tx("Click Trend", "روند کلیک‌ها")}</h3>
              <span class="gsc-sub-caption">${tx("Last {days} days ({from} to {to})", "{days} روز اخیر ({from} تا {to})", { days: faNum(p.days), from: esc(currFrom), to: esc(currTo) })}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">${tx("Full Performance →", "عملکرد کامل سایت ←")}</button>
          </div>
          <p class="gsc-narrative">${esc(data.trend?.summary_sentence || data.trend?.summary_sentence_fa || "")}</p>
          <div class="gsc-chart-legend">
            <span><i class="gsc-leg-line solid"></i> ${tx("Current period ({from} to {to})", "دوره‌ی جاری ({from} تا {to})", { from: esc(currFrom), to: esc(currTo) })}</span>
            <span><i class="gsc-leg-line dashed"></i> ${tx("Prior period ({from} to {to})", "دوره‌ی قبل ({from} تا {to})", { from: esc(priorFrom), to: esc(priorTo) })}</span>
          </div>
          <div id="gscOverviewClickChart"></div>
        </div>

        <div class="panel gsc-pos-panel">
          <div class="panel-header">
            <div>
              <h3>${tx("Query Rankings", "جایگاه عبارت‌ها")}</h3>
              <span class="gsc-sub-caption">${tx("{count} active queries", "{count} عبارت فعال", { count: faNum(pos.total_queries || 0) })}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">${tx("All Queries →", "همه‌ی کلمات ←")}</button>
          </div>
          <p class="gsc-pos-lead">
            ${tx(
              "<strong>{pct}%</strong> of {total} queries rank on Google's first page (positions 1–10).",
              "<strong>{pct}٪</strong> از {total} عبارت در صفحه‌ی اول گوگل (جایگاه ۱ تا ۱۰) قرار دارند.",
              { pct: faDec(pos.first_page_pct || 0, 0), total: faNum(pos.total_queries || 0) }
            )}
          </p>
          <div class="gsc-pos-bar" aria-label="${tx("Query position distribution chart", "نمودار توزیع جایگاه کلمات")}">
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
                <span class="gsc-pos-pct">${faDec(b.pct, 0)}${tx("%", "٪")}</span>
              </div>
            `
              )
              .join("")}
          </div>
          <button type="button" class="gsc-callout-box" onclick="window.openGscSection('insights')">
            <span>
              ${tx(
                "<strong>{count} queries</strong> rank in positions 11–20 and can reach page 1 with targeted page optimizations.",
                "<strong>{count} عبارت</strong> در جایگاه ۱۱ تا ۲۰ هستند و با بهبود محتوای صفحه‌ی مربوطه می‌توانند وارد صفحه‌ی اول شوند.",
                { count: faNum(buckets[2]?.count || 0) }
              )}
            </span>
            <span class="gsc-callout-cta">${tx("Growth Opportunities →", "فرصت‌های رشد ←")}</span>
          </button>
        </div>
      </div>

      <!-- Changes Summary + Insights Preview -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <div>
              <h3>${tx("Changes (Last {days} days vs prior)", "تغییرات ({days} روز اخیر در برابر قبل)", { days: faNum(p.days) })}</h3>
              <span class="gsc-sub-caption">${tx("Net change:", "خالص تغییرات:")} <strong dir="ltr">${ch.net_clicks >= 0 ? "+" : ""}${faNum(ch.net_clicks)}</strong> ${tx("clicks", "کلیک")}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('changes')">${tx("Changes Overview →", "نمای کلی تغییرات ←")}</button>
          </div>
          <div class="gsc-mini-stats-4">
            <div class="gsc-mini-box up">
              <div class="gsc-mini-val">+${faNum(ch.pages_growth_clicks)}</div>
              <div class="gsc-mini-lbl">${tx("{count} growing pages", "{count} صفحه با رشد", { count: faNum(ch.pages_growth_count) })}</div>
            </div>
            <div class="gsc-mini-box down">
              <div class="gsc-mini-val">${faNum(ch.pages_drop_clicks)}</div>
              <div class="gsc-mini-lbl">${tx("{count} dropping pages", "{count} صفحه با افت", { count: faNum(ch.pages_drop_count) })}</div>
            </div>
            <div class="gsc-mini-box info">
              <div class="gsc-mini-val">${faNum(ch.pages_new_count)}</div>
              <div class="gsc-mini-lbl">${tx("Newly seen pages", "صفحه جدید دیده‌شده")}</div>
            </div>
            <div class="gsc-mini-box warn">
              <div class="gsc-mini-val">${faNum(ch.anomalies_count)}</div>
              <div class="gsc-mini-lbl">${tx("Z-Score anomalies", "ناهنجاری آماری Z-Score")}</div>
            </div>
          </div>
          <div class="gsc-changes-hints">
            ${
              ch.top_dropping_page
                ? `<div class="gsc-hint-row"><span>${tx("Biggest drop:", "بیشترین افت:")}</span> <button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(ch.top_dropping_page.key)}"><bdi dir="ltr">${esc(ch.top_dropping_page.short_key)}</bdi></button> <span class="gsc-delta-neg">(${faNum(ch.top_dropping_page.clicks_delta)} ${tx("clicks", "کلیک")})</span></div>`
                : ""
            }
            ${
              ch.top_growing_page
                ? `<div class="gsc-hint-row"><span>${tx("Biggest gain:", "بیشترین رشد:")}</span> <button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(ch.top_growing_page.key)}"><bdi dir="ltr">${esc(ch.top_growing_page.short_key)}</bdi></button> <span class="gsc-delta-pos">(+${faNum(ch.top_growing_page.clicks_delta)} ${tx("clicks", "کلیک")})</span></div>`
                : ""
            }
          </div>
        </div>

        <div class="panel">
          <div class="panel-header">
            <div>
              <h3>${tx("Recommended Actions", "کارهای پیشنهادی")}</h3>
              <span class="gsc-sub-caption">${tx("{count} actions • Est. upside ≈ {gain}/mo", "{count} کار • تخمین کلیک قابل‌کسب ≈ {gain} در ماه", { count: faNum(ins.total_count), gain: faNum(ins.estimated_monthly_gain) })}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('insights')">${tx("All Opportunities →", "همه‌ی فرصت‌ها ←")}</button>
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
                      ${it.estimated_monthly_gain ? `<span class="gsc-gain-tag">${tx("≈ +{gain} clicks/mo", "≈ +{gain} کلیک/ماه", { gain: faNum(it.estimated_monthly_gain) })}</span>` : ""}
                    </div>
                    <div class="gsc-insight-mini-desc">${esc(it.title)}</div>
                    <div class="gsc-insight-mini-actions">
                      ${
                        it.query
                          ? `<button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(it.query)}">${tx('Inspect "{q}" in Explorer →', "بررسی «{q}» در کاوشگر ←", { q: esc(it.query) })}</button>`
                          : `<button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(it.page)}">${tx("Inspect page in Explorer →", "بررسی صفحه در کاوشگر ←")}</button>`
                      }
                    </div>
                  </div>
                `
                    )
                    .join("")
                : `<div class="gsc-empty-mini">${tx("No urgent action items detected in this period.", "در این بازه کار پیشنهادی فوری شناسایی نشد.")}</div>`
            }
          </div>
        </div>
      </div>

      <!-- Top Queries & Top Pages -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <h3>${tx("Top Queries by Clicks", "پرکلیک‌ترین عبارت‌ها")}</h3>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">${tx("View All →", "مشاهده کامل ←")}</button>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${tx("Search Query", "عبارت جست‌وجو")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impressions", "نمایش")}</th><th>${tx("Position", "جایگاه")}</th></tr></thead>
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
            <h3>${tx("Top Pages by Clicks", "پرکلیک‌ترین صفحه‌ها")}</h3>
            <button type="button" class="btn btn-secondary btn-xs" onclick="window.openGscSection('performance')">${tx("View All →", "مشاهده کامل ←")}</button>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${tx("Page", "صفحه")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impressions", "نمایش")}</th><th>${tx("Position", "جایگاه")}</th></tr></thead>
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
      unitLabel: tx("clicks", "کلیک"),
      ariaLabel: tx("Comparison chart of current vs prior period clicks", "نمودار مقایسه روند کلیک‌های دوره جاری در برابر دوره قبل"),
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
          <label for="gscPerfCountry">${tx("Country:", "کشور:")}</label>
          <select id="gscPerfCountry" class="select-filter">
            <option value="ALL" ${GscState.country === "ALL" ? "selected" : ""}>${tx("All Countries", "همه‌ی کشورها")}</option>
            ${(f.available_countries || [])
              .map(
                (c) => `<option value="${esc(c.code)}" ${GscState.country === c.code ? "selected" : ""}>${esc(c.label)} (${faNum(c.clicks)})</option>`
              )
              .join("")}
          </select>
        </div>

        <div class="gsc-filter-group">
          <label for="gscPerfDevice">${tx("Client Device:", "دستگاه کاربر:")}</label>
          <select id="gscPerfDevice" class="select-filter">
            <option value="ALL" ${GscState.device === "ALL" ? "selected" : ""}>${tx("All Client Devices", "همه دستگاه‌ها (موبایل/دسکتاپ)")}</option>
            <option value="MOBILE" ${GscState.device === "MOBILE" ? "selected" : ""}>${tx("Mobile", "موبایل")}</option>
            <option value="DESKTOP" ${GscState.device === "DESKTOP" ? "selected" : ""}>${tx("Desktop", "دسکتاپ")}</option>
            <option value="TABLET" ${GscState.device === "TABLET" ? "selected" : ""}>${tx("Tablet", "تبلت")}</option>
          </select>
        </div>

        <div class="gsc-filter-group">
          <label for="gscPerfBrand">${tx("Brand Split:", "تفکیک برند:")}</label>
          <select id="gscPerfBrand" class="select-filter">
            <option value="ALL" ${GscState.brandFilter === "ALL" ? "selected" : ""}>${tx("All Queries", "همه کوئری‌ها")}</option>
            <option value="NON_BRANDED" ${GscState.brandFilter === "NON_BRANDED" ? "selected" : ""}>${tx("Non-branded only ({count} clicks)", "فقط غیربرند ({count} کلیک)", { count: faNum(bs.non_branded_clicks || 0) })}</option>
            <option value="BRANDED" ${GscState.brandFilter === "BRANDED" ? "selected" : ""}>${tx("Branded only ({count} clicks)", "فقط برند ({count} کلیک)", { count: faNum(bs.branded_clicks || 0) })}</option>
          </select>
        </div>

        <div class="gsc-filter-group grow">
          <input type="text" id="gscPerfSearch" class="search-input" dir="auto" value="${esc(GscState.perfSearch)}" placeholder="${tx("Filter query or page URL...", "فیلتر کلمه یا آدرس صفحه...")}">
          <button type="button" class="btn btn-primary btn-sm" id="gscPerfApplyBtn">${tx("Apply", "اعمال")}</button>
        </div>
      </div>

      <!-- 5 KPIs including Potential Lost Traffic -->
      <div class="gsc-kpi-grid five">
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">${tx("Total Clicks", "کل کلیک‌ها")}</div>
          <div class="gsc-kpi-value">${faNum(k.clicks?.value)}</div>
          <div class="gsc-kpi-delta ${(k.clicks?.delta_pct || 0) >= 0 ? "up" : "down"}">${(k.clicks?.delta_pct || 0) >= 0 ? tx("{val}% higher vs prior", "{val}٪ بیشتر از قبل", { val: faDec(Math.abs(k.clicks?.delta_pct || 0), 1) }) : tx("{val}% lower vs prior", "{val}٪ کمتر از قبل", { val: faDec(Math.abs(k.clicks?.delta_pct || 0), 1) })}</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">${tx("Total Impressions", "کل نمایش‌ها")}</div>
          <div class="gsc-kpi-value">${faNum(k.impressions?.value)}</div>
          <div class="gsc-kpi-delta ${(k.impressions?.delta_pct || 0) >= 0 ? "up" : "down"}">${(k.impressions?.delta_pct || 0) >= 0 ? tx("{val}% higher vs prior", "{val}٪ بیشتر از قبل", { val: faDec(Math.abs(k.impressions?.delta_pct || 0), 1) }) : tx("{val}% lower vs prior", "{val}٪ کمتر از قبل", { val: faDec(Math.abs(k.impressions?.delta_pct || 0), 1) })}</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">${tx("Average CTR", "میانگین CTR")}</div>
          <div class="gsc-kpi-value">${faDec(k.ctr?.value, 1)}${tx("%", "٪")}</div>
          <div class="gsc-kpi-delta ${(k.ctr?.delta_pct || 0) >= 0 ? "up" : "down"}">${tx("{val}% vs prior", "{val}٪ نسبت به قبل", { val: faDec(Math.abs(k.ctr?.delta_pct || 0), 1) })}</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-label">${tx("Average Position", "میانگین جایگاه")}</div>
          <div class="gsc-kpi-value">${faDec(k.position?.value, 1)}</div>
          <div class="gsc-kpi-delta ${(k.position?.delta_steps || 0) >= 0 ? "up" : "down"}">${(k.position?.delta_steps || 0) >= 0 ? tx("{val} positions better", "{val} پله بهتر", { val: faDec(Math.abs(k.position?.delta_steps || 0), 1) }) : tx("{val} positions worse", "{val} پله بدتر", { val: faDec(Math.abs(k.position?.delta_steps || 0), 1) })}</div>
        </div>
        <div class="gsc-kpi-card">
          <div class="gsc-kpi-head">
            <span class="gsc-kpi-label">${tx("Potential Lost Traffic", "ترافیک بالقوه ازدست‌رفته")}</span>
            <span class="provenance-tag hypothesis">MODEL_HYPOTHESIS</span>
          </div>
          <div class="gsc-kpi-value">≈ ${faNum(lost28.value || 0)}</div>
          <div class="gsc-kpi-period">${tx("Est. 28-day clicks from CTR optimization", "تخمین کلیک در ۲۸ روز با بهبود CTR")}</div>
        </div>
      </div>

      <!-- Dual Clicks & Impressions Charts -->
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header">
            <h3>${tx("Clicks Trend vs Prior Period", "روند کلیک در برابر دوره‌ی قبل")}</h3>
            <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
          </div>
          <div id="gscPerfClicksChart"></div>
        </div>
        <div class="panel">
          <div class="panel-header">
            <h3>${tx("Impressions Trend vs Prior Period", "روند نمایش در برابر دوره‌ی قبل")}</h3>
            <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
          </div>
          <div id="gscPerfImpChart"></div>
        </div>
      </div>

      <!-- Full Queries & Pages Tables (No 100-row cap!) -->
      <div class="panel">
        <div class="panel-header">
          <div class="subtab-bar" style="margin-bottom:0;">
            <button type="button" class="subtab-btn ${GscState.perfTab === "queries" ? "active" : ""}" id="gscPerfTabQueries">${tx("All Queries ({count})", "همه‌ی عبارت‌ها ({count})", { count: faNum(data.queries_total) })}</button>
            <button type="button" class="subtab-btn ${GscState.perfTab === "pages" ? "active" : ""}" id="gscPerfTabPages">${tx("All Pages ({count})", "همه‌ی صفحه‌ها ({count})", { count: faNum(data.pages_total) })}</button>
          </div>
          <div class="gsc-filter-group">
            <label for="gscPerfLimit">${tx("Rows:", "تعداد ردیف:")}</label>
            <select id="gscPerfLimit" class="select-filter">
              ${[25, 50, 100, 500, 5000]
                .map((n) => `<option value="${n}" ${GscState.perfLimit === n ? "selected" : ""}>${n === 5000 ? tx("All", "همه") : tx("{n} rows", "{n} ردیف", { n: faNum(n) })}</option>`)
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
      unitLabel: tx("clicks", "کلیک"),
    });
    mountDualTrendChart(document.getElementById("gscPerfImpChart"), data.trend?.series || [], {
      metric: "impressions",
      colorVar: "--accent-primary",
      unitLabel: tx("impressions", "نمایش"),
    });

    const renderPerfTable = () => {
      const wrap = document.getElementById("gscPerfTableWrap");
      if (!wrap) return;
      if (GscState.perfTab === "queries") {
        const rows = data.queries || [];
        wrap.innerHTML = rows.length
          ? `<table class="data-table">
              <thead><tr><th>${tx("Search Query", "عبارت جست‌وجو")}</th><th>${tx("Type", "نوع")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impressions", "نمایش")}</th><th>CTR</th><th>${tx("Position", "جایگاه")}</th></tr></thead>
              <tbody>
                ${rows
                  .map(
                    (q) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='query' data-explore-val="${esc(q.query)}">${esc(q.query)}</button></td>
                    <td><span class="gsc-tag ${q.is_branded ? "brand" : "nonbrand"}">${q.is_branded ? tx("Branded", "برند") : tx("Non-branded", "غیربرند")}</span></td>
                    <td class="gsc-num">${faNum(q.clicks)}</td>
                    <td class="gsc-num">${faNum(q.impressions)}</td>
                    <td class="gsc-num">${faDec(q.ctr_pct, 1)}${tx("%", "٪")}</td>
                    <td class="gsc-num">${faDec(q.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>`
          : `<div class="gsc-empty-mini">${tx("No queries match this filter.", "عبارتی با این فیلتر یافت نشد.")}</div>`;
      } else {
        const rows = data.pages || [];
        wrap.innerHTML = rows.length
          ? `<table class="data-table">
              <thead><tr><th>${tx("Page URL", "آدرس صفحه")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impressions", "نمایش")}</th><th>CTR</th><th>${tx("Position", "جایگاه")}</th></tr></thead>
              <tbody>
                ${rows
                  .map(
                    (pg) => `
                  <tr>
                    <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(pg.url)}"><bdi dir="ltr">${esc(pg.short_url)}</bdi></button></td>
                    <td class="gsc-num">${faNum(pg.clicks)}</td>
                    <td class="gsc-num">${faNum(pg.impressions)}</td>
                    <td class="gsc-num">${faDec(pg.ctr_pct, 1)}${tx("%", "٪")}</td>
                    <td class="gsc-num">${faDec(pg.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>`
          : `<div class="gsc-empty-mini">${tx("No pages match this filter.", "صفحه‌ای با این فیلتر یافت نشد.")}</div>`;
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
      { id: "overview", label: tx("Changes Overview", "نمای کلی تغییرات") },
      { id: "pages_diff", label: `${tx("Pages: Growth & Drop", "صفحه‌ها: رشد و افت")} (${faNum((pg.growth_count || 0) + (pg.drop_count || 0))})` },
      { id: "pages_flow", label: `${tx("Pages: New & Lost", "صفحه‌ها: جدید و گمشده")} (${faNum((pg.new_count || 0) + (pg.lost_count || 0))})` },
      { id: "queries_diff", label: `${tx("Queries: Growth & Drop", "کلمه‌ها: رشد و افت")} (${faNum((qr.growth_count || 0) + (qr.drop_count || 0))})` },
      { id: "queries_flow", label: `${tx("Queries: New & Lost", "کلمه‌ها: جدید و گمشده")} (${faNum((qr.new_count || 0) + (qr.lost_count || 0))})` },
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
      const pctSym = tx("%", "٪");
      const arrowSym = tx("→", "←");

      return `
        <div class="gsc-kpi-grid">
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${isPage ? tx("Growing Pages", "صفحه‌های با رشد") : tx("Growing Queries", "کلمه‌های با رشد")}</div><div class="gsc-kpi-value up">+${faNum(diffObj.total_gain_clicks)} ${tx("clicks", "کلیک")}</div><div class="gsc-kpi-period">${tx("{count} items", "{count} مورد", { count: faNum(diffObj.growth_count) })}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${isPage ? tx("Declining Pages", "صفحه‌های با افت") : tx("Declining Queries", "کلمه‌های با افت")}</div><div class="gsc-kpi-value down">${faNum(diffObj.total_loss_clicks)} ${tx("clicks", "کلیک")}</div><div class="gsc-kpi-period">${tx("{count} items", "{count} مورد", { count: faNum(diffObj.drop_count) })}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Net Click Change", "خالص تغییر کلیک")}</div><div class="gsc-kpi-value">${diffObj.net_clicks >= 0 ? "+" : ""}${faNum(diffObj.net_clicks)}</div><div class="gsc-kpi-period">${tx("Gains minus losses", "رشد منهای افت")}</div></div>
          <div class="gsc-kpi-card">
            <div class="gsc-kpi-label">${tx("Gain vs. Loss Balance", "ترازوی رشد و افت")}</div>
            <div class="gsc-balance-bar"><span class="up" style="width:${gainPct}%"></span><span class="down" style="width:${lossPct}%"></span></div>
            <div class="gsc-kpi-period">${tx("+{gain} gain · -{loss} loss", "+{gain} سبز · −{loss} قرمز", { gain: faNum(gainAbs), loss: faNum(lossAbs) })}</div>
          </div>
        </div>

        <div class="gsc-two-col-grid">
          <div class="panel">
            <div class="panel-header"><h3>${tx("Top Gainers ({count})", "بیشترین رشد ({count})", { count: faNum(diffObj.growth_count) })}</h3></div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${isPage ? tx("Page", "صفحه") : tx("Query", "کلمه")}</th><th>${tx("Clicks (Prior → Current)", "کلیک (قبل ← اخیر)")}</th><th>${tx("Impr.", "نمایش")}</th><th>${tx("Pos.", "جایگاه")}</th><th>${tx("Share", "سهم")}</th></tr></thead>
                <tbody>
                  ${(diffObj.growth || []).slice(0, 50)
                    .map(
                      (r) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                      <td class="gsc-num">${faNum(r.clicks_prior)} ${arrowSym} <strong>${faNum(r.clicks_current)}</strong> <span class="gsc-delta-pos">(+${faNum(r.clicks_delta)})</span></td>
                      <td class="gsc-num">${faNum(r.impressions_prior)} ${arrowSym} ${faNum(r.impressions_current)}</td>
                      <td class="gsc-num">${faDec(r.position_prior, 1)} ${arrowSym} ${faDec(r.position_current, 1)}</td>
                      <td class="gsc-num">${faDec(r.share_of_change_pct, 0)}${pctSym}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="5" style="text-align:center;">${tx("No items found.", "موردی نیست.")}</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="gsc-guide-note">${tx("<strong>What it means:</strong> These items gained clicks. <strong>Next step:</strong> Replicate their title structure, depth, and internal links on similar pages.", "<strong>یعنی چه؟</strong> این موارد کلیک بیشتری گرفته‌اند. <strong>چه کنم؟</strong> الگوی عنوان، محتوا و لینک داخلی آن‌ها را به صفحات مشابه منتقل کنید.")}</div>
          </div>

          <div class="panel">
            <div class="panel-header">
              <h3>${tx("Top Drops ({count})", "بیشترین افت ({count})", { count: faNum(filteredDrops.length) })}</h3>
              <div class="gsc-cause-pills">
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "ALL" ? "active" : ""}" data-drop-filter="ALL">${tx("All", "همه")}</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "LOW_IMPRESSIONS" ? "active" : ""}" data-drop-filter="LOW_IMPRESSIONS">${tx("Impression Drop", "کاهش نمایش")} (${faNum(causes.LOW_IMPRESSIONS)})</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "LOW_CTR" ? "active" : ""}" data-drop-filter="LOW_CTR">${tx("CTR Drop", "افت CTR")} (${faNum(causes.LOW_CTR)})</button>
                <button type="button" class="pill-filter ${GscState.changesDropFilter === "POSITION_DROP" ? "active" : ""}" data-drop-filter="POSITION_DROP">${tx("Position Drop", "افت جایگاه")} (${faNum(causes.POSITION_DROP)})</button>
              </div>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${isPage ? tx("Page", "صفحه") : tx("Query", "کلمه")}</th><th>${tx("Likely Cause", "علت احتمالی")}</th><th>${tx("Clicks (Prior → Current)", "کلیک (قبل ← اخیر)")}</th><th>${tx("Pos.", "جایگاه")}</th></tr></thead>
                <tbody>
                  ${filteredDrops.slice(0, 50)
                    .map(
                      (r) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='${isPage ? "url" : "query"}' data-explore-val="${esc(r.key)}">${isPage ? `<bdi dir="ltr">${esc(r.short_key)}</bdi>` : esc(r.short_key)}</button></td>
                      <td><span class="gsc-cause-tag">${dropCauseFa(r.drop_cause)}</span></td>
                      <td class="gsc-num">${faNum(r.clicks_prior)} ${arrowSym} <strong>${faNum(r.clicks_current)}</strong> <span class="gsc-delta-neg">(${faNum(r.clicks_delta)})</span></td>
                      <td class="gsc-num">${faDec(r.position_prior, 1)} ${arrowSym} ${faDec(r.position_current, 1)}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No significant drops match this filter.", "افت معناداری با این فیلتر یافت نشد.")}</td></tr>`}
                </tbody>
              </table>
            </div>
            <div class="gsc-guide-note">${tx("<strong>What it means:</strong> Stable position with fewer impressions points to seasonality; falling position or CTR calls for title/content updates.", "<strong>یعنی چه؟</strong> اگر جایگاه ثابت است و نمایش کم شده، احتمالاً تغییر فصلی است؛ اگر جایگاه یا CTR افت کرده، تایتل و محتوا را به‌روزرسانی کنید.")}</div>
          </div>
        </div>
      `;
    };

    const renderFlowSection = (diffObj, isPage) => `
      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header"><h3>${isPage ? tx("New Pages Discovered", "صفحه‌های جدید دیده‌شده") : tx("New Queries", "کلمه‌های جدید")} (${faNum(diffObj.new_count)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${isPage ? tx("Page", "صفحه") : tx("Query", "کلمه")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impr.", "نمایش")}</th><th>${tx("Pos.", "جایگاه")}</th></tr></thead>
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
                  .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No new entries recorded in this period.", "مورد جدیدی در این بازه ثبت نشد.")}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h3>${isPage ? tx("Lost Pages (Zero Impressions)", "صفحه‌های گمشده (بدون نمایش)") : tx("Lost Queries", "کلمه‌های ازدست‌رفته")} (${faNum(diffObj.lost_count)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${isPage ? tx("Page", "صفحه") : tx("Query", "کلمه")}</th><th>${tx("Prior Clicks", "کلیک دوره‌ی قبل")}</th><th>${tx("Prior Impr.", "نمایش قبل")}</th><th>${tx("Prior Pos.", "جایگاه قبل")}</th></tr></thead>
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
                  .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No lost entries found.", "مورد گمشده‌ای پیدا نشد.")}</td></tr>`}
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
      const pctSym = tx("%", "٪");
      const arrowSym = tx("→", "←");
      subBodyHtml = `
        ${renderDiffSection(pg, true)}
        <div class="gsc-two-col-grid">
          <div class="panel">
            <div class="panel-header">
              <div>
                <h3>${tx("Daily Statistical Anomalies (Weekday Z-Score)", "ناهنجاری‌های آماری روزانه (Weekday Z-Score)")}</h3>
                <span class="gsc-sub-caption">${tx("Compares each day against its same-weekday average to remove weekend seasonality noise", "مقایسه هر روز با میانگین همان روز هفته برای حذف خطای نوسان آخر هفته")}</span>
              </div>
              <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${tx("Date", "تاریخ")}</th><th>${tx("Type", "نوع")}</th><th>${tx("Day Clicks", "کلیک روز")}</th><th>${tx("Weekday Mean", "میانگین همان روز هفته")}</th><th>Z-Score</th></tr></thead>
                <tbody>
                  ${anomalies
                    .map(
                      (a) => `
                    <tr>
                      <td>${esc(fmtDateLabel(a.date, a.jalali_date))}</td>
                      <td><span class="badge-status ${a.anomaly_type === "SPIKE" ? "active" : "failed"}">${a.anomaly_type === "SPIKE" ? tx("Unusual Spike", "جهش غیرعادی") : tx("Significant Drop", "افت معنادار")}</span></td>
                      <td class="gsc-num">${faNum(a.clicks)}</td>
                      <td class="gsc-num">${faDec(a.weekday_mean, 1)}</td>
                      <td class="gsc-num" dir="ltr">${a.z_score > 0 ? "+" : ""}${a.z_score}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="5" style="text-align:center;">${tx("No statistical anomalies outside normal weekly patterns.", "ناهنجاری آماری خارج از الگوی عادی هفته مشاهده نشد.")}</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>

          <div class="panel">
            <div class="panel-header">
              <div>
                <h3>${tx("Content Decay", "فرسایش محتوا (Content Decay)")}</h3>
                <span class="gsc-sub-caption">${tx("Pages experiencing both >20% click drop and position loss", "صفحاتی که هم‌زمان بالای ۲۰٪ افت کلیک و افت جایگاه داشته‌اند")}</span>
              </div>
              <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
            </div>
            <div class="table-responsive">
              <table class="data-table">
                <thead><tr><th>${tx("Page", "صفحه")}</th><th>${tx("Click Loss", "افت کلیک")}</th><th>${tx("Pos. (Prior → Current)", "جایگاه (قبل ← اخیر)")}</th><th>${tx("Severity", "شدت")}</th></tr></thead>
                <tbody>
                  ${decay
                    .map(
                      (c) => `
                    <tr>
                      <td><button type="button" class="gsc-link-btn" data-explore-type='url' data-explore-val="${esc(c.url)}"><bdi dir="ltr">${esc(c.short_url)}</bdi></button></td>
                      <td class="gsc-num gsc-delta-neg">${faNum(c.click_loss)} (-${faDec(c.drop_percentage, 0)}${pctSym})</td>
                      <td class="gsc-num">${faDec(c.prior_position, 1)} ${arrowSym} ${faDec(c.current_position, 1)}</td>
                      <td>${priorityBadgeFa(c.decay_severity === "CRITICAL" ? "HIGH" : "MEDIUM")}</td>
                    </tr>
                  `
                    )
                    .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No pages detected with simultaneous rank and click decay.", "صفحه‌ای با الگوی فرسایش هم‌زمان رتبه و کلیک شناسایی نشد.")}</td></tr>`}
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
    const prefix = tx("[GSC]", "[سرچ کنسول]");
    const title = item.query
      ? `${prefix} ${item.type_label}: "${item.query}"`
      : `${prefix} ${item.type_label}: ${item.short_page || tx("Page improvement", "بهبود صفحه")}`;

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
        toast(tx("SEO task added to workboard.", "تسک سئو با موفقیت در میز کار ثبت شد."));
      } else {
        const err = await res.json().catch(() => ({}));
        toast(err.detail || tx("Failed to create task.", "خطا در ثبت تسک."), "error");
      }
    } catch {
      toast(tx("Network error while creating task.", "خطای شبکه هنگام ثبت تسک."), "error");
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
    const pctSym = tx("%", "٪");
    const filterTabs = [
      { id: "all", label: `${tx("All Opportunities", "همه‌ی کارها")} (${faNum(c.all)})` },
      { id: "striking_distance", label: `${tx("Striking Distance", "نزدیک به صفحه اول")} (${faNum(c.striking_distance)})` },
      { id: "low_ctr", label: `${tx("Low CTR", "نرخ کلیک پایین")} (${faNum(c.low_ctr)})` },
      { id: "cannibalization", label: `${tx("HHI Cannibalization", "رقابت صفحه‌ها با HHI")} (${faNum(c.cannibalization)})` },
      { id: "click_drops", label: `${tx("Click Drops", "افت کلیک")} (${faNum(c.click_drops)})` },
      { id: "burned_queries", label: `${tx("Burned Queries", "کلمات سوخته")} (${faNum(c.burned_queries)})` },
    ];

    const list =
      GscState.insightsFilter === "all"
        ? ins.items || []
        : (ins.groups && ins.groups[GscState.insightsFilter]) || [];

    container.innerHTML = `
      <div class="gsc-kpi-grid three">
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Total Recommendations", "کل کارهای پیشنهادی")}</div><div class="gsc-kpi-value">${faNum(ins.total_count)}</div><div class="gsc-kpi-period">${tx("High priority: {count}", "اولویت بالا: {count} مورد", { count: faNum(ins.high_priority_count) })}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-head"><span class="gsc-kpi-label">${tx("Est. Monthly Click Potential", "تخمین کلیک قابل‌کسب در ماه")}</span><span class="provenance-tag hypothesis">MODEL_HYPOTHESIS</span></div><div class="gsc-kpi-value">≈ +${faNum(ins.estimated_monthly_gain)}</div><div class="gsc-kpi-period">${tx("Estimated from standard CTR curve (not guaranteed)", "تخمین بر اساس منحنی استاندارد CTR (تضمین نیست)")}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Cannibalization Conflicts", "تضاد صفحه‌ها (Cannibalization)")}</div><div class="gsc-kpi-value">${faNum(c.cannibalization)}</div><div class="gsc-kpi-period">${tx("Measured via HHI concentration index", "سنجش‌شده با شاخص تمرکز ریاضی HHI")}</div></div>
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
                <th>${tx("Priority", "اولویت")}</th>
                <th>${tx("Action & Opportunity", "اقدام و شرح فرصت")}</th>
                <th>${tx("Type", "نوع")}</th>
                <th>${tx("Est. Impact / HHI", "تأثیر تخمینی / HHI")}</th>
                <th>${tx("Actions", "عملیات")}</th>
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
                                (pg) => `<span class="gsc-cannibal-chip"><bdi dir="ltr">${esc(pg.short_page)}</bdi> — ${tx("share {share}% (pos {pos})", "سهم {share}٪ (رتبه {pos})", { share: faDec(pg.impression_share, 0), pos: faDec(pg.position, 1) })}</span>`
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
                        ? `<span title="${esc(tx("Herfindahl-Hirschman Index; lower means stronger cannibalization", "شاخص هرفیندال-هیرشمن؛ عدد پایین‌تر یعنی رقابت شدیدتر"))}">HHI: ${faNum(Math.round(it.hhi_index || 0))}</span>`
                        : it.estimated_monthly_gain
                        ? `≈ +${faNum(it.estimated_monthly_gain)} ${tx("clicks", "کلیک")}`
                        : "—"
                    }
                  </td>
                  <td>
                    <div class="gsc-row-actions">
                      <button type="button" class="btn btn-primary btn-xs gsc-btn-create-task" data-idx="${idx}">${tx("+ Add Task", "+ ثبت تسک")}</button>
                      <button type="button" class="btn btn-secondary btn-xs" data-explore-type='${it.query ? "query" : "url"}' data-explore-val="${esc(it.query || it.page)}">${tx("Explorer", "کاوشگر")}</button>
                    </div>
                  </td>
                </tr>
              `
                      )
                      .join("")
                  : `<tr><td colspan="5" style="text-align:center; padding:24px;">${tx("No opportunities found in this category.", "در این دسته‌بندی موردی یافت نشد.")}</td></tr>`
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
    toast(tx("Running live URL Inspection API check...", "در حال استعلام زنده از Google URL Inspection API..."));
    try {
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/index-health/inspect`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: urlStr }),
      });
      const data = await res.json();
      if (data.status === "SUCCESS") {
        toast(tx("Page status checked: {status}", "وضعیت صفحه بررسی شد: {status}", { status: data.coverage_state || data.indexing_state }));
        loadGscIndexHealth(t, container);
      } else {
        toast(data.error || tx("Index inspection failed.", "خطا در استعلام وضعیت ایندکس."), "error");
      }
    } catch {
      toast(tx("Connection error during URL inspection.", "خطای ارتباط در استعلام URL."), "error");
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
            <h3>${tx("Live URL Index Inspection (URL Inspection API)", "استعلام زنده وضعیت ایندکس صفحه (URL Inspection API)")}</h3>
            <span class="gsc-sub-caption">${tx("Check live index status, Google-selected canonical, and last crawl time", "بررسی مستقیم وضعیت ایندکس، کانونیکال گوگل و آخرین زمان خزش در گوگل")}</span>
          </div>
          <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
        </div>
        <form id="gscInspectForm" class="gsc-inline-form">
          <input type="text" id="gscInspectInput" class="search-input" dir="ltr" placeholder="https://example.com/page-path/ or /page-path/">
          <button type="submit" class="btn btn-primary btn-sm">${tx("Inspect Live Index", "استعلام زنده ایندکس")}</button>
        </form>
      </div>

      <div class="gsc-kpi-grid">
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Submitted Sitemaps", "سایت‌مپ‌های ثبت‌شده")}</div><div class="gsc-kpi-value">${faNum(s.sitemaps_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Inspected URLs", "صفحات استعلام‌شده")}</div><div class="gsc-kpi-value">${faNum(s.inspected_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Indexed (Confirmed)", "ایندکس‌شده (تایید شده)")}</div><div class="gsc-kpi-value up">${faNum(s.indexed_count)}</div></div>
        <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Errors / Not Indexed", "دارای خطا / عدم ایندکس")}</div><div class="gsc-kpi-value down">${faNum(s.not_indexed_count)}</div></div>
      </div>

      <div class="gsc-two-col-grid">
        <div class="panel">
          <div class="panel-header"><h3>${tx("Search Console Sitemaps", "سایت‌مپ‌های سرچ کنسول")}</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${tx("Sitemap Path", "مسیر سایت‌مپ")}</th><th>${tx("Errors", "خطا")}</th><th>${tx("Warnings", "هشدار")}</th><th>${tx("Last Downloaded", "آخرین دریافت")}</th></tr></thead>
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
                  .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No sitemaps registered in Search Console.", "سایت‌مپی در سرچ کنسول ثبت نشده است.")}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h3>${tx("Recently Inspected URLs", "صفحات بررسی‌شده اخیر")} (${faNum(inspections.length)})</h3></div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${tx("Page", "صفحه")}</th><th>${tx("Coverage Status", "وضعیت پوشش")}</th><th>${tx("Canonical", "کانونیکال")}</th><th>${tx("Last Crawl", "آخرین خزش")}</th></tr></thead>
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
                  .join("") || `<tr><td colspan="4" style="text-align:center;">${tx("No URLs inspected yet. Start with the form above or the table below.", "هنوز صفحه‌ای استعلام نشده است. از فرم بالا یا جدول زیر شروع کنید.")}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header"><h3>${tx("Architecture Target URLs to Monitor", "صفحات هدف معماری برای پایش ایندکس")} (${faNum(candidates.length)})</h3></div>
        <div class="table-responsive">
          <table class="data-table">
            <thead><tr><th>${tx("Page", "صفحه")}</th><th>${tx("Primary Keyword", "کلمه کلیدی اصلی")}</th><th>${tx("Impr.", "نمایش")}</th><th>${tx("Status", "وضعیت")}</th><th>${tx("Action", "عملیات")}</th></tr></thead>
            <tbody>
              ${candidates.slice(0, 40)
                .map(
                  (c) => `
                <tr>
                  <td><bdi dir="ltr">${esc(c.short_url)}</bdi></td>
                  <td>${esc(c.primary_keyword)}</td>
                  <td class="gsc-num">${faNum(c.gsc_impressions)}</td>
                  <td><span class="badge-status ${c.inspected ? "active" : "pending"}">${esc(c.coverage_state)}</span></td>
                  <td><button type="button" class="btn btn-secondary btn-xs gsc-btn-inspect-url" data-url="${esc(c.url)}">${tx("Live Check", "استعلام زنده")}</button></td>
                </tr>
              `
                )
                .join("") || `<tr><td colspan="5" style="text-align:center;">${tx("No pages queued for monitoring.", "صفحه‌ای در صف پایش نیست.")}</td></tr>`}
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
    const pctSym = tx("%", "٪");
    const placeholderText = GscState.explorerType === "query"
      ? tx("Enter a search query (e.g., technical seo audit)...", "عبارت جست‌وجو را بنویسید (مثلاً: ممیزی سئو فنی)...")
      : tx("Enter a page URL or path prefix (e.g., /services/seo-audit/)...", "آدرس صفحه یا بخشی از URL را بنویسید (مثلاً: /services/seo-audit/)...");

    container.innerHTML = `
      <div class="panel">
        <div class="panel-header">
          <div>
            <h3>${tx("Query, Page & Folder Explorer", "کاوشگر دقیق کلمه، صفحه و پوشه")}</h3>
            <span class="gsc-sub-caption">${tx("Inspect a specific query or URL with daily trends and page competition (HHI)", "بررسی جزئیات یک عبارت یا آدرس خاص همراه با روند روزانه و رقابت صفحه‌ها (HHI)")}</span>
          </div>
          <div class="subtab-bar" style="margin-bottom:0;">
            <button type="button" class="subtab-btn ${GscState.explorerType === "query" ? "active" : ""}" id="gscExpTypeQuery">${tx("Keyword / Query", "کلمه کلیدی")}</button>
            <button type="button" class="subtab-btn ${GscState.explorerType === "url" ? "active" : ""}" id="gscExpTypeUrl">${tx("Page URL / Prefix", "آدرس صفحه / پوشه")}</button>
          </div>
        </div>
        <form id="gscExpForm" class="gsc-inline-form">
          <input type="text" id="gscExpInput" class="search-input" dir="auto" value="${esc(qStr)}" placeholder="${esc(placeholderText)}">
          <button type="submit" class="btn btn-primary btn-sm">${tx("Analyze", "تحلیل در کاوشگر")}</button>
        </form>
        ${
          !qStr && (sug.queries?.length || sug.pages?.length)
            ? `<div class="gsc-sug-chips">
                <span>${tx("Quick suggestions:", "پیشنهادهای سریع:")}</span>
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
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Period Clicks", "کلیک در بازه")}</div><div class="gsc-kpi-value">${faNum(sum.clicks)}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Period Impressions", "نمایش در بازه")}</div><div class="gsc-kpi-value">${faNum(sum.impressions)}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("CTR", "نرخ کلیک (CTR)")}</div><div class="gsc-kpi-value">${faDec(sum.ctr_pct, 1)}${pctSym}</div></div>
          <div class="gsc-kpi-card"><div class="gsc-kpi-label">${tx("Avg. Position", "میانگین جایگاه")}</div><div class="gsc-kpi-value">${faDec(sum.avg_position, 1)}</div></div>
        </div>

        ${
          (data.daily_series || []).length
            ? `<div class="panel">
                <div class="panel-header"><h3>${tx("Daily Trend for “{q}”", "روند روزانه برای «{q}»", { q: esc(qStr) })}</h3></div>
                <div id="gscExpDailyChart"></div>
              </div>`
            : ""
        }

        ${
          hhi
            ? `<div class="panel">
                <div class="panel-header">
                  <div>
                    <h3>${tx("Page Competition Analysis (HHI Concentration)", "تحلیل رقابت صفحه‌ها برای این عبارت (شاخص تمرکز HHI)")}</h3>
                    <span class="gsc-sub-caption">${tx("HHI Index: {hhi} / 10,000 • Competing pages: {cnt}", "شاخص HHI: {hhi} از ۱۰,۰۰۰ • تعداد صفحات رتبه‌دار: {cnt}", { hhi: faNum(Math.round(hhi.hhi_index)), cnt: faNum(hhi.pages_competing_count) })}</span>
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
                    <h3>${tx("Page Index Status", "وضعیت ایندکس صفحه")}</h3>
                    <div style="font-size:0.82rem; color:var(--text-muted);"><bdi dir="ltr">${esc(data.resolved_url)}</bdi></div>
                  </div>
                  <button type="button" class="btn btn-secondary btn-xs" id="gscExpInspectBtn">${tx("Live Index Check", "استعلام زنده ایندکس")}</button>
                </div>
                ${
                  insp
                    ? `<div class="gsc-mini-stats-4">
                        <div class="gsc-mini-box info"><div class="gsc-mini-val" style="font-size:0.95rem;">${esc(insp.coverage_state)}</div><div class="gsc-mini-lbl">${tx("Coverage Status", "وضعیت پوشش")}</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.85rem;"><bdi dir="ltr">${esc(insp.google_canonical || "-")}</bdi></div><div class="gsc-mini-lbl">${tx("Google Canonical", "کانونیکال گوگل")}</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.9rem;">${esc(insp.crawled_as || "-")}</div><div class="gsc-mini-lbl">${tx("Crawled As", "نوع خزش")}</div></div>
                        <div class="gsc-mini-box"><div class="gsc-mini-val" style="font-size:0.85rem;">${faSyncTime(insp.last_crawl_time)}</div><div class="gsc-mini-lbl">${tx("Last Crawl", "آخرین خزش")}</div></div>
                      </div>`
                    : `<div class="gsc-empty-mini">${tx("This page has not been live-inspected yet. Click the button above to inspect its index status.", "این صفحه هنوز استعلام زنده نشده است؛ برای بررسی وضعیت ایندکس دکمه بالا را بزنید.")}</div>`
                }
              </div>`
            : ""
        }

        <div class="panel">
          <div class="panel-header">
            <h3>${data.target_type === "query" ? tx("Pages Ranking for This Query", "صفحات نمایش‌داده‌شده برای این کلمه") : tx("Ranking Queries for This Page", "عبارت‌های رتبه‌دار این صفحه")} (${faNum(related.length)})</h3>
          </div>
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr><th>${data.target_type === "query" ? tx("Page", "صفحه") : tx("Query", "عبارت")}</th><th>${tx("Clicks", "کلیک")}</th><th>${tx("Impr.", "نمایش")}</th><th>CTR</th><th>${tx("Pos.", "جایگاه")}</th></tr></thead>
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
                    <td class="gsc-num">${faDec(r.ctr_pct, 1)}${pctSym}</td>
                    <td class="gsc-num">${faDec(r.position, 1)}</td>
                  </tr>
                `
                  )
                  .join("") || `<tr><td colspan="5" style="text-align:center;">${tx("No matching records found.", "موردی یافت نشد.")}</td></tr>`}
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
        unitLabel: tx("clicks", "کلیک"),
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

  async function loadGscImportedPanel(dimTypeOverride, searchText) {
    const stage = document.getElementById("gscImportedStage");
    const t = window.State && window.State.activeTenant;
    if (!stage || !t) {
      if (stage) stage.innerHTML = "";
      return;
    }
    try {
      const params = new URLSearchParams();
      if (dimTypeOverride) params.set("dim_type", dimTypeOverride);
      if (searchText) params.set("search", searchText);
      params.set("limit", "100");
      const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/imports?${params.toString()}`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.status !== "SUCCESS" || !(data.datasets || []).length) {
        stage.innerHTML = `
          <div class="card" style="padding:14px 16px; border:1px dashed var(--border-color); background:var(--bg-subtle);">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <div>
                <strong>${tx("No Google Search Console CSV imported yet", "هنوز فایل CSV سرچ کنسول وارد نشده")}</strong>
                <div style="font-size:0.84rem; color:var(--text-secondary);">
                  ${tx(
                    "Export your CSV or ZIP from Search Console (Performance → Export → Download CSV) and import it here — no OAuth or API key needed.",
                    "خروجی CSV یا ZIP را از سرچ کنسول دانلود کرده و اینجا وارد کنید — بدون نیاز به تنظیم OAuth یا کلید API."
                  )}
                </div>
              </div>
              <button type="button" class="btn btn-primary btn-sm" id="gscInlineImportTrigger">${tx("Import CSV / ZIP", "وارد کردن CSV / ZIP")}</button>
            </div>
          </div>`;
        const inlineBtn = document.getElementById("gscInlineImportTrigger");
        if (inlineBtn) inlineBtn.addEventListener("click", () => {
          const m = document.getElementById("gscImportModal");
          if (m) m.classList.add("active");
        });
        return;
      }

      const activeType = data.active_dim_type;
      const activeDs = (data.datasets || []).find((d) => d.dim_type === activeType) || data.datasets[0];
      const pctSym = isFa() ? "٪" : "%";
      const tabsHtml = data.datasets
        .map((d) => `<button type="button" class="pill-filter ${d.dim_type === activeType ? "active" : ""}" data-gsc-imp-tab="${esc(d.dim_type)}">${esc(d.dim_type)} (${d.row_count})</button>`)
        .join("");
      const rowsHtml = (data.rows || [])
        .map(
          (r) => `
          <tr>
            <td><bdi dir="auto">${esc(r.dim_key)}</bdi></td>
            <td class="gsc-num">${Number(r.clicks || 0).toLocaleString()}</td>
            <td class="gsc-num">${Number(r.impressions || 0).toLocaleString()}</td>
            <td class="gsc-num">${Number(r.ctr || 0).toFixed(2)}${pctSym}</td>
            <td class="gsc-num">${Number(r.position || 0).toFixed(1)}</td>
          </tr>`
        )
        .join("") || `<tr><td colspan="5" style="text-align:center;">${tx("No rows match your filter.", "ردیفی یافت نشد.")}</td></tr>`;

      stage.innerHTML = `
        <div class="card" style="padding:16px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
            <div>
              <strong>${tx("Imported Search Console Data", "آمار واردشده از سرچ کنسول")}</strong>
              <span class="provenance-tag measured" style="margin-inline-start:8px;">FIRST_PARTY_MEASURED</span>
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">${tabsHtml}</div>
          </div>
          <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr)); gap:10px; margin-bottom:12px;">
            <div class="stat-card"><div class="stat-label">${tx("Total Clicks", "کل کلیک")}</div><div class="stat-value">${Number(activeDs.total_clicks || 0).toLocaleString()}</div></div>
            <div class="stat-card"><div class="stat-label">${tx("Impressions", "نمایش")}</div><div class="stat-value">${Number(activeDs.total_impressions || 0).toLocaleString()}</div></div>
            <div class="stat-card"><div class="stat-label">${tx("Avg CTR", "میانگین CTR")}</div><div class="stat-value">${Number(activeDs.avg_ctr || 0).toFixed(2)}${pctSym}</div></div>
            <div class="stat-card"><div class="stat-label">${tx("Avg Position", "میانگین جایگاه")}</div><div class="stat-value">${Number(activeDs.avg_position || 0).toFixed(1)}</div></div>
          </div>
          <div class="table-wrap" style="max-height:360px; overflow:auto;">
            <table class="data-table">
              <thead><tr>
                <th>${esc(activeType)}</th>
                <th>${tx("Clicks", "کلیک")}</th>
                <th>${tx("Impressions", "نمایش")}</th>
                <th>${tx("CTR", "CTR")}</th>
                <th>${tx("Position", "جایگاه")}</th>
              </tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </div>`;

      stage.querySelectorAll("[data-gsc-imp-tab]").forEach((btn) => {
        btn.addEventListener("click", () => loadGscImportedPanel(btn.dataset.gscImpTab, ""));
      });
    } catch (err) {
      // Non-fatal fallback
    }
  }
  window.loadGscImportedPanel = loadGscImportedPanel;

  async function handleGscCsvUpload() {
    const t = window.State && window.State.activeTenant;
    const fileInput = document.getElementById("gscImportFileInput");
    const typeSelect = document.getElementById("gscImportTypeSelect");
    const statusEl = document.getElementById("gscImportStatus");
    if (!t) {
      if (statusEl) statusEl.textContent = tx("Select or create a project first.", "ابتدا یک پروژه انتخاب کنید.");
      return;
    }
    const file = fileInput && fileInput.files && fileInput.files[0];
    if (!file) {
      if (statusEl) statusEl.textContent = tx("Please choose a .csv or .zip file.", "لطفاً یک فایل CSV یا ZIP انتخاب کنید.");
      return;
    }
    if (statusEl) statusEl.textContent = tx("Importing...", "در حال وارد کردن...");
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const resultStr = String(reader.result || "");
        const b64 = resultStr.includes(",") ? resultStr.split(",")[1] : resultStr;
        const payload = {
          filename: file.name,
          content_base64: b64,
          data_type: (typeSelect && typeSelect.value) || null,
        };
        const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/gsc/import-csv`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Import failed");
        if (statusEl) statusEl.textContent = tx(`Imported ${data.imported_count} dataset(s).`, `${data.imported_count} مجموعه داده با موفقیت وارد شد.`);
        if (window.showToast) window.showToast(tx("Search Console data imported!", "داده‌های سرچ کنسول وارد شد!"), "success");
        const m = document.getElementById("gscImportModal");
        if (m) m.classList.remove("active");
        loadGscImportedPanel();
      } catch (err) {
        if (statusEl) statusEl.textContent = String(err.message || err);
      }
    };
    reader.readAsDataURL(file);
  }

  if (window.SerpTectI18n && typeof window.SerpTectI18n.onLangChange === "function") {
    window.SerpTectI18n.onLangChange(() => {
      if (GscState.lastHeaderData) setStatusHeader(GscState.lastHeaderData);
      if (window.State && window.State.activeTab === "search_console") {
        syncGscNavActiveState(true);
        loadGscImportedPanel();
        loadGscCurrentSub();
      }
    });
  }
})();
