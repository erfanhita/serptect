/**
 * SerpTect — Interactive Web Management Client
 * Multi-tenant, Bilingual (EN LTR / FA RTL), Script-First Dashboard Controller
 */

const EXCLUDED_FIXTURES = [
  "hypothetical_shop",
  "temp_tenant_iso_a",
  "temp_tenant_iso_b"
];

let storedTenant = localStorage.getItem("serptect_active_tenant") || "";
if (EXCLUDED_FIXTURES.includes(storedTenant)) {
  storedTenant = "";
  localStorage.setItem("serptect_active_tenant", "");
}

const State = {
  activeTenant: storedTenant,
  activeTab: "dashboard",
  tenants: [],
  selectedApprovalToken: null,
  mappingsCache: {},
  driveItemsCache: {},
  tagUrlsCache: {},
  pagesCache: {},
  activePageTypeFilter: "ALL",
  currentInspectedPageId: null,
  activeBankSection: "ALL",
  targetingMode: "REPAIRS",
  allAlternativesExpanded: false,
  activeAuditSub: "pages",
  activeWrSub: "reports",
  activeSettingsSub: "projects",
  activeReportFilter: "ALL",
  reportsCache: [],
};
window.State = State;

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

function _isRtl() {
  return Boolean(window.SerpTectI18n && window.SerpTectI18n.isRtl());
}

function _locale() {
  return window.SerpTectI18n ? window.SerpTectI18n.getLocale() : "en-US";
}

function _pctSym() {
  return _isRtl() ? "٪" : "%";
}

// Utilities
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
function showToast(message, type = "success") {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.innerHTML = `<span>${type === "success" ? "✓" : "⚠"}</span><span>${message}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

function formatNumber(num) {
  if (num === null || num === undefined || num === "" || Number.isNaN(Number(num))) {
    return window.SerpTectI18n ? window.SerpTectI18n.formatNumber(0) : "0";
  }
  if (window.SerpTectI18n && typeof window.SerpTectI18n.formatNumber === "function") {
    return window.SerpTectI18n.formatNumber(num);
  }
  return Number(num).toLocaleString(_locale());
}

function formatDecimal(num, maxDecimals = 1) {
  if (num === null || num === undefined || num === "" || Number.isNaN(Number(num))) {
    return "—";
  }
  const maxF = typeof maxDecimals === "number" ? maxDecimals : 1;
  if (window.SerpTectI18n && typeof window.SerpTectI18n.formatDecimal === "function") {
    return window.SerpTectI18n.formatDecimal(num, maxF);
  }
  try {
    return Number(num).toLocaleString(_locale(), {
      minimumFractionDigits: 0,
      maximumFractionDigits: maxF,
    });
  } catch {
    return Number(num).toFixed(maxF);
  }
}
window.formatDecimal = formatDecimal;

function formatDate(isoStr) {
  if (!isoStr) return "-";
  if (window.SerpTectI18n && typeof window.SerpTectI18n.formatDateTime === "function") {
    return window.SerpTectI18n.formatDateTime(isoStr);
  }
  try {
    const d = new Date(isoStr);
    return d.toLocaleDateString(_locale()) + " " + d.toLocaleTimeString(_locale(), { hour: "2-digit", minute: "2-digit" });
  } catch {
    return isoStr;
  }
}

function getBadgeHtml(status) {
  const s = String(status || "").toUpperCase();
  let cls = "active";
  if (["PENDING", "IN_PROGRESS", "WARNING", "SUGGESTED"].includes(s)) cls = "pending";
  else if (["FAILED", "CRITICAL", "REJECTED", "ERROR", "HIGH"].includes(s)) cls = "failed";
  else if (["LOW"].includes(s)) cls = "low";
  else if (["MEDIUM"].includes(s)) cls = "medium";
  return `<span class="badge-status ${cls}">${status || "-"}</span>`;
}

function getProvenanceHtml(prov) {
  const p = String(prov || "").toUpperCase();
  let cls = "measured";
  if (p.includes("OBSERVED")) cls = "observed";
  else if (p.includes("HYPOTHESIS")) cls = "hypothesis";
  else if (p.includes("ESTIMATE")) cls = "estimate";
  return `<span class="provenance-tag ${cls}">${prov || "FIRST_PARTY_MEASURED"}</span>`;
}

// Modal Helpers
function openModal(modalId) {
  const m = document.getElementById(modalId);
  if (m) m.classList.add("active");
}

function closeModal(modalId) {
  const m = document.getElementById(modalId);
  if (m) m.classList.remove("active");
}

// Sidebar Collapse & Expand Controller
function initSidebarToggle() {
  const container = document.querySelector(".app-container") || document.body;
  let isInitiallyCollapsed = false;
  try {
    isInitiallyCollapsed = localStorage.getItem("serptect_sidebar_collapsed") === "true";
  } catch (err) {}

  if (isInitiallyCollapsed) {
    container.classList.add("sidebar-collapsed");
    document.documentElement.classList.add("sidebar-collapsed");
    document.body.classList.add("sidebar-collapsed");
    const sidebar = document.getElementById("sidebar");
    if (sidebar) sidebar.classList.add("collapsed");
  }

  const updateToggleButtons = (collapsed) => {
    const title = collapsed
      ? _tx("Expand sidebar (Ctrl+B)", "باز کردن منو (Ctrl+B)")
      : _tx("Collapse sidebar (Ctrl+B)", "جمع کردن منو (Ctrl+B)");
    const sidebarBtn = document.getElementById("sidebarToggleBtn");
    if (sidebarBtn) {
      sidebarBtn.title = title;
      sidebarBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    }
    const headerBtn = document.getElementById("headerSidebarToggleBtn");
    if (headerBtn) {
      headerBtn.title = title;
      headerBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    }
  };
  window._updateSidebarToggleTooltips = () => {
    const isColl = (document.querySelector(".app-container") || document.body).classList.contains("sidebar-collapsed");
    updateToggleButtons(isColl);
  };

  const toggleSidebar = (e) => {
    if (e && e.preventDefault) {
      e.preventDefault();
      e.stopPropagation();
    }
    const html = document.documentElement;
    const body = document.body;
    const sidebar = document.getElementById("sidebar");

    if (window.innerWidth < 1024) {
      const open = !html.classList.contains("mobile-sidebar-open");
      html.classList.toggle("mobile-sidebar-open", open);
      if (body) body.classList.toggle("mobile-sidebar-open", open);
      return;
    }

    const collapsed = !container.classList.contains("sidebar-collapsed");

    if (collapsed) {
      html.classList.add("sidebar-collapsed");
      body.classList.add("sidebar-collapsed");
      container.classList.add("sidebar-collapsed");
      if (sidebar) sidebar.classList.add("collapsed");
      try { localStorage.setItem("serptect_sidebar_collapsed", "true"); } catch (err) {}
    } else {
      html.classList.remove("sidebar-collapsed");
      body.classList.remove("sidebar-collapsed");
      container.classList.remove("sidebar-collapsed");
      if (sidebar) sidebar.classList.remove("collapsed");
      try { localStorage.setItem("serptect_sidebar_collapsed", "false"); } catch (err) {}
    }

    updateToggleButtons(collapsed);
  };

  window.toggleSidebar = toggleSidebar;
  updateToggleButtons(isInitiallyCollapsed);
}

// Navigation & Tab Switching
function initNavigation() {
  const safeListen = (id, event, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener(event, fn);
  };

  // Initialize Sidebar Collapse / Expand Controller
  initSidebarToggle();

  document.querySelectorAll(".sidebar-nav .nav-item[data-tab]").forEach(item => {
    item.addEventListener("click", () => {
      const tab = item.dataset.tab;
      if (!tab) return;
      switchTab(tab);
      if (window.closeMobileSidebar) window.closeMobileSidebar();
    });
  });

  if (window.initGscSidebarNavigation) {
    window.initGscSidebarNavigation();
  }

  // Sync theme icon on startup
  window.updateThemeToggleIcon = function() {
    const isDark = (document.documentElement.getAttribute("data-theme") || "light") === "dark";
    const moon = document.getElementById("themeIconMoon");
    const sun = document.getElementById("themeIconSun");
    if (moon) moon.style.display = isDark ? "none" : "block";
    if (sun) sun.style.display = isDark ? "block" : "none";
  };
  window.updateThemeToggleIcon();

  // Unified Site Audit Subtabs (Pages & Articles | Technical | Tags)
  document.querySelectorAll(".audit-subtab").forEach(btn => {
    btn.addEventListener("click", () => switchSiteAuditSub(btn.dataset.auditsub));
  });

  // Workboard & Reports Subtabs
  document.querySelectorAll(".wr-subtab").forEach(btn => {
    btn.addEventListener("click", () => switchWorkboardReportsSub(btn.dataset.wrsub));
  });

  // Settings & Admin Hub Subtabs
  document.querySelectorAll(".settings-subtab").forEach(btn => {
    btn.addEventListener("click", () => switchSettingsSub(btn.dataset.setsub));
  });

  // Reports Extension Filter Pills
  document.querySelectorAll("#reportsTypeFilter .pill-filter").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#reportsTypeFilter .pill-filter").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      State.activeReportFilter = btn.dataset.rtype || "ALL";
      renderReportsTable();
    });
  });

  // Command Palette Input
  const cmdInput = document.getElementById("cmdPaletteInput");
  if (cmdInput) {
    cmdInput.addEventListener("input", () => renderCommandPalette(cmdInput.value));
  }

  // Modal close buttons
  document.querySelectorAll("[data-close]").forEach(btn => {
    btn.addEventListener("click", () => {
      closeModal(btn.dataset.close);
    });
  });

  // Header quick buttons
  safeListen("btnOpenNewProject", "click", () => openModal("newProjectModal"));
  safeListen("btnCreateProjectModal", "click", () => openModal("newProjectModal"));
  safeListen("btnSubmitReviewAction", "click", submitReviewAction);
  safeListen("btnConfirmDriveSync", "click", confirmDriveSync);
  safeListen("refreshBtn", "click", () => {
    showToast(_tx("Refreshing workspace data...", "در حال تازه‌سازی داده‌های سامانه..."));
    loadCurrentView();
  });

  // Tenant switcher dropdown
  const tSelect = document.getElementById("tenantSelect");
  if (tSelect) {
    tSelect.addEventListener("change", (e) => {
      activateTenant(e.target.value, { reloadView: true, notify: true });
    });
  }

  // Keywords Subtabs (3 Clean Views: Architecture | Bank | 30 Services Workbench)
  document.querySelectorAll(".kw-subtab").forEach(btn => {
    btn.addEventListener("click", () => {
      const sub = btn.dataset.sub;
      switchKwSubTab(sub);
      if (sub === "bank") loadKeywordBank();
      else if (sub === "mappings") loadPageCentricMappings();
      else if (sub === "selected-30") loadSelectedServices();
    });
  });

  // Form Submissions & Triggers
  safeListen("btnSubmitNewProject", "click", submitNewProject);
  safeListen("btnSubmitComm", "click", submitNewCommunication);
  safeListen("btnOpenCommModal", "click", () => openModal("newCommModal"));
  safeListen("btnFilterKeywords", "click", loadKeywordBank);
  safeListen("btnFilterMappings", "click", () => loadPageCentricMappings());
  safeListen("btnFilterPages", "click", () => loadPageCentricMappings());
  safeListen("pagePriorityFilter", "change", () => loadPageCentricMappings());
  safeListen("pagePillarFilter", "change", () => loadPageCentricMappings());
  safeListen("pageActionFilter", "change", () => loadPageCentricMappings());
  safeListen("btnFilterSelectedServices", "click", loadSelectedServices);
  safeListen("selectedServicesCategoryFilter", "change", loadSelectedServices);
  
  const selSearchEl = document.getElementById("selectedServicesSearchInput");
  if (selSearchEl) {
    selSearchEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        loadSelectedServices();
      }
    });
  }
  
  const pageSearchEl = document.getElementById("pageSearchInput");
  if (pageSearchEl) {
    pageSearchEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        loadPageCentricMappings();
      }
    });
  }

  // Pill filters for Page Architecture separation
  document.querySelectorAll(".pill-filter").forEach(btn => {
    btn.addEventListener("click", () => {
      const parent = btn.parentElement;
      if (parent) {
        parent.querySelectorAll(".pill-filter").forEach(b => b.classList.remove("active"));
      } else {
        document.querySelectorAll(".pill-filter").forEach(b => b.classList.remove("active"));
      }
      btn.classList.add("active");
      State.activePageTypeFilter = btn.dataset.ptype || "ALL";
      loadPageCentricMappings();
    });
  });

  // Modal subtabs
  document.querySelectorAll(".modal-subtab").forEach(btn => {
    btn.addEventListener("click", () => {
      switchModalTab(btn.dataset.modtab);
    });
  });



  // Filter change auto-triggers
  safeListen("kwPriorityFilter", "change", loadKeywordBank);
  safeListen("kwAllocFilter", "change", loadKeywordBank);
  safeListen("kwPageTypeFilter", "change", loadKeywordBank);
  safeListen("kwIntentFilter", "change", loadKeywordBank);
  safeListen("kwMinVolume", "change", loadKeywordBank);
  safeListen("pageActionFilter", "change", () => loadPageCentricMappings());
  safeListen("pageLevelFilter", "change", () => loadPageCentricMappings());

  // Enter key support on search inputs
  safeListen("kwSearchInput", "keypress", (e) => { if (e.key === "Enter") loadKeywordBank(); });
  safeListen("pageSearchInput", "keypress", (e) => { if (e.key === "Enter") loadPageCentricMappings(); });
  safeListen("btnExtractBM25", "click", runBM25Analysis);
  safeListen("btnApproveApproval", "click", () => decideApproval("APPROVED"));
  safeListen("btnRejectApproval", "click", () => decideApproval("REJECTED"));

  // Copy report


  safeListen("btnCopyReport", "click", () => {
    const el = document.getElementById("reportViewerContent");
    if (el) {
      navigator.clipboard.writeText(el.innerText);
      showToast(_tx("Report copied to clipboard.", "متن کامل گزارش در کلیپ‌بورد کپی شد."));
    }
  });
}

function resetProjectState(nextTenant) {
  State.pagesCache = {};
  State.mappingsCache = {};
  State.driveItemsCache = {};
  State.reportsCache = [];
  State.currentInspectedPageId = null;
  State.allAlternativesExpanded = false;
  State.taxonomyMode = null;
  State.archSummary = null;
  State.targetingMode = "REPAIRS";
  State.activePageTypeFilter = "REPAIRS";
  State.activeBankSection = "ALL";

  // Reset dynamically populated filter dropdowns so previous project data never leaks
  const pillarSel = document.getElementById("pagePillarFilter");
  if (pillarSel) {
    while (pillarSel.options.length > 1) pillarSel.remove(1);
    pillarSel.value = "ALL";
  }
  const selCatFilter = document.getElementById("selectedServicesCategoryFilter");
  if (selCatFilter) {
    while (selCatFilter.options.length > 1) selCatFilter.remove(1);
    selCatFilter.value = "ALL";
  }

  // Reset article audit & content briefs state
  if (typeof ArticleAuditState === "object") {
    ArticleAuditState.items = [];
    ArticleAuditState.summary = null;
    ArticleAuditState.currentScope = "TRUE_BLOG";
    ArticleAuditState.currentAction = "ALL";
    ArticleAuditState.searchQuery = "";
  }
  const aaBadge = document.getElementById("articleAuditBadge");
  if (aaBadge) aaBadge.textContent = "";

  if (typeof ContentBriefsState === "object") {
    ContentBriefsState.categories = [];
    ContentBriefsState.briefs = [];
    ContentBriefsState.activeBriefId = null;
    ContentBriefsState.activeBriefPayload = null;
    ContentBriefsState.totalAll = 0;
  }
  const cbBadge = document.getElementById("contentBriefsBadge");
  if (cbBadge) {
    cbBadge.textContent = "";
    cbBadge.style.display = "none";
  }
  const readerWrap = document.getElementById("briefInlineReader");
  if (readerWrap) readerWrap.style.display = "none";

  // Reset competitors & BM25 preview
  const bm25 = document.getElementById("bm25ResultsContainer");
  if (bm25) {
    bm25.style.display = "none";
    bm25.innerHTML = "";
  }

  // Hide monthly report card until verified for active tenant
  const mPanel = document.getElementById("monthlyReportPanel");
  if (mPanel) mPanel.style.display = "none";

  // Reset modular sub-controllers
  if (window.resetGscState) window.resetGscState();
  if (window.resetUrlManagerState) window.resetUrlManagerState();
  if (window.CrawlStudio && window.CrawlStudio.resetStateForTenant) {
    window.CrawlStudio.resetStateForTenant(nextTenant || "");
  }
}

function activateTenant(slug, opts = {}) {
  const next = String(slug || "");
  const changed = State.activeTenant !== next;
  State.activeTenant = next;
  try {
    localStorage.setItem("serptect_active_tenant", next);
  } catch (e) {}

  const sel = document.getElementById("tenantSelect");
  if (sel && sel.value !== next) sel.value = next;

  if (changed) {
    resetProjectState(next);
  }
  refreshContentBriefsBadge();
  if (window.refreshGscSidebarStatus) window.refreshGscSidebarStatus();
  if (opts.notify && next) {
    showToast(_tx("Active project switched to '{slug}'.", "پروژه فعال به «{slug}» تغییر یافت.", { slug: next }));
  }
  if (opts.reloadView !== false) {
    loadCurrentView();
  }
}

function switchSiteAuditSub(sub) {
  State.activeAuditSub = sub || "pages";
  document.querySelectorAll(".audit-subtab").forEach(b => b.classList.toggle("active", b.dataset.auditsub === State.activeAuditSub));
  ["pages", "technical", "tags"].forEach(s => {
    const el = document.getElementById(`auditSub-${s}`);
    if (el) el.style.display = s === State.activeAuditSub ? "block" : "none";
  });
  if (State.activeAuditSub === "pages") loadArticleAudit();
  else if (State.activeAuditSub === "technical") loadTechnical();
  else if (State.activeAuditSub === "tags") loadTechTagUrls();
}

function switchWorkboardReportsSub(sub) {
  State.activeWrSub = sub || "reports";
  document.querySelectorAll(".wr-subtab").forEach(b => b.classList.toggle("active", b.dataset.wrsub === State.activeWrSub));
  ["reports", "workboard"].forEach(s => {
    const el = document.getElementById(`wrSub-${s}`);
    if (el) el.style.display = s === State.activeWrSub ? "block" : "none";
  });
  if (State.activeWrSub === "reports") loadReports();
  else if (State.activeWrSub === "workboard") loadWorkboard();
}

function switchSettingsSub(sub) {
  State.activeSettingsSub = sub || "projects";
  document.querySelectorAll(".settings-subtab").forEach(b => b.classList.toggle("active", b.dataset.setsub === State.activeSettingsSub));
  ["projects", "gdrive", "approvals", "system"].forEach(s => {
    const el = document.getElementById(`setSub-${s}`);
    if (el) el.style.display = s === State.activeSettingsSub ? "block" : "none";
  });
  if (State.activeSettingsSub === "projects") loadProjects();
  else if (State.activeSettingsSub === "gdrive") loadGDriveHub();
  else if (State.activeSettingsSub === "approvals") loadApprovals();
  else if (State.activeSettingsSub === "system") { loadSystemHealth(); loadLogs(); loadAIOperations(); }
}

window.jumpToArchitectureSection = function(sec) {
  switchTab("keywords");
  switchKwSubTab("mappings");
  switchTargetingMode(sec || "REPAIRS");
};

window.openCommandPalette = function() {
  openModal("commandPaletteModal");
  const inp = document.getElementById("cmdPaletteInput");
  if (inp) { inp.value = ""; setTimeout(() => inp.focus(), 20); }
  renderCommandPalette("");
};

function renderCommandPalette(query) {
  const list = document.getElementById("cmdPaletteList");
  if (!list) return;
  const actions = [
    { label: _tx("Project Overview", "نمای کلی پروژه"), hint: _tx("Overview", "نمای کلی"), run: () => switchTab("dashboard") },
    { label: _tx("Search Console — Overview & Trends", "سرچ کنسول — نمای کلی و نمودار روند"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("overview") },
    { label: _tx("Search Console — Site Performance", "سرچ کنسول — عملکرد کامل سایت"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("performance") },
    { label: _tx("Search Console — Changes, Z-Score & Drops", "سرچ کنسول — تغییرات، Z-Score و افت‌ها"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("changes") },
    { label: _tx("Search Console — Opportunities & HHI", "سرچ کنسول — فرصت‌های رشد و رقابت HHI"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("insights") },
    { label: _tx("Search Console — Index Health & Sitemaps", "سرچ کنسول — سلامت ایندکس و سایت‌مپ"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("index_health") },
    { label: _tx("Search Console — Query & Page Explorer", "سرچ کنسول — کاوشگر کلمه و صفحه"), hint: _tx("Search Console", "سرچ کنسول"), run: () => window.openGscSection && window.openGscSection("explorer") },
    { label: _tx("Architecture — Core & Service Pages", "معماری خدمات و صفحات پایه"), hint: _tx("Architecture", "کلمات و معماری"), run: () => window.jumpToArchitectureSection(State.taxonomyMode === "SERVICE_PRODUCT_CORE" ? "REPAIRS_NON_PRODUCTS" : "REPAIRS") },
    { label: _tx("Architecture — Products, Brands & Hubs", "معماری محصولات، برندها و هاب‌ها"), hint: _tx("Architecture", "کلمات و معماری"), run: () => window.jumpToArchitectureSection(State.taxonomyMode === "SERVICE_PRODUCT_CORE" ? "PRODUCTS" : "BRANDS") },
    { label: _tx("Architecture — Blog & Articles", "معماری مقالات و وبلاگ"), hint: _tx("Architecture", "کلمات و معماری"), run: () => window.jumpToArchitectureSection("BLOG") },
    { label: _tx("URL Manager — 301 & 410 Redirect Map", "مدیریت URL و مهاجرت — نقشه ریدایرکت ۳۰۱ و ۴۱۰"), hint: _tx("URL Manager", "مدیریت URL"), run: () => { switchTab("url_manager"); window.switchUrlManagerSub && window.switchUrlManagerSub("redirects"); } },
    { label: _tx("URL Manager — New Pages (CREATE)", "مدیریت URL و مهاجرت — صفحات جدید (CREATE)"), hint: _tx("URL Manager", "مدیریت URL"), run: () => { switchTab("url_manager"); window.switchUrlManagerSub && window.switchUrlManagerSub("new_pages"); } },
    { label: _tx("URL Manager — Target Site Architecture", "مدیریت URL و مهاجرت — معماری نهایی سایت جدید"), hint: _tx("URL Manager", "مدیریت URL"), run: () => { switchTab("url_manager"); window.switchUrlManagerSub && window.switchUrlManagerSub("blueprint"); } },
    { label: _tx("URL Manager — Sitemap Audit & Server Rules", "مدیریت URL و مهاجرت — ممیزی سایت‌مپ و قوانین سرور"), hint: _tx("URL Manager", "مدیریت URL"), run: () => { switchTab("url_manager"); window.switchUrlManagerSub && window.switchUrlManagerSub("sitemap_server"); } },
    { label: _tx("Keyword Bank", "بانک کلمات کلیدی"), hint: _tx("Keywords", "جستجوی کلمات"), run: () => { switchTab("keywords"); switchKwSubTab("bank"); loadKeywordBank(); } },
    { label: _tx("SEO Title & H1 Workbench", "میز کار ویرایش سئو تایتل و H1"), hint: _tx("Title Editor", "ویرایشگر تایتل"), run: () => { switchTab("keywords"); switchKwSubTab("selected-30"); loadSelectedServices(); } },
    { label: _tx("Site Audit — Content Pruning & Cannibalization", "ممیزی سایت — مقالات و صفحات (هرس و کانیبالیزیشن)"), hint: _tx("Site Audit", "ممیزی سایت"), run: () => { switchTab("site_audit"); switchSiteAuditSub("pages"); } },
    { label: _tx("Site Audit — Technical SEO & Crawl Studio", "ممیزی سایت — سئوی فنی و خزش"), hint: _tx("Site Audit", "ممیزی سایت"), run: () => { switchTab("site_audit"); switchSiteAuditSub("technical"); } },
    { label: _tx("Site Audit — Tags & 301 Redirects", "ممیزی سایت — تگ‌ها و ریدایرکت ۳۰۱"), hint: _tx("Site Audit", "ممیزی سایت"), run: () => { switchTab("site_audit"); switchSiteAuditSub("tags"); } },
    { label: _tx("Content Briefs (Articles, Landings & DOCX Export)", "بریف محتوایی (مقالات، لندینگ‌ها و خروجی Word)"), hint: _tx("Content Briefs", "بریف محتوایی"), run: () => switchTab("content_briefs") },
    { label: _tx("Competitors & BM25 Content Analysis", "رقبا و تحلیل محتوا (BM25)"), hint: _tx("Competitors", "رقبا"), run: () => switchTab("competitors") },
    { label: _tx("Reports & Deliverables", "گزارش‌ها و فایل‌های تحویلی"), hint: _tx("Tasks & Reports", "کارها و گزارش‌ها"), run: () => { switchTab("workboard_reports"); switchWorkboardReportsSub("reports"); } },
    { label: _tx("Workboard & Tasks (Kanban)", "میز کار و تسک‌ها (کانبان)"), hint: _tx("Tasks & Reports", "کارها و گزارش‌ها"), run: () => { switchTab("workboard_reports"); switchWorkboardReportsSub("workboard"); } },
    { label: _tx("Projects & New Project Setup", "مدیریت پروژه‌ها و ثبت پروژه جدید"), hint: _tx("Settings", "تنظیمات"), run: () => { switchTab("settings_hub"); switchSettingsSub("projects"); } },
    { label: _tx("Google Drive Archive", "آرشیو Google Drive"), hint: _tx("Settings", "تنظیمات"), run: () => { switchTab("settings_hub"); switchSettingsSub("gdrive"); } },
    { label: _tx("Toggle Light / Dark Theme", "تغییر تم روشن / تیره"), hint: _tx("Appearance", "ظاهر پنل"), run: () => window.toggleTheme() },
  ];
  const q = (query || "").trim().toLowerCase();
  const filtered = q ? actions.filter(a => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q)) : actions;
  list.innerHTML = filtered.map((a, idx) => `
    <button type="button" class="cmd-item" data-cmd-idx="${idx}">
      <span>${escapeHtml(a.label)}</span>
      <small>${escapeHtml(a.hint)}</small>
    </button>
  `).join("") || `<div style="padding:14px; text-align:center; color:var(--text-muted); font-size:0.82rem;">${escapeHtml(_tx("No matching commands found.", "موردی یافت نشد."))}</div>`;
  list.querySelectorAll(".cmd-item").forEach((el, idx) => {
    el.addEventListener("click", () => {
      closeModal("commandPaletteModal");
      filtered[idx].run();
    });
  });
}

function switchTab(tab) {
  // Gracefully map legacy tab names to our clean 5+1 unified workspaces
  const legacyMap = {
    article_audit: () => { State.activeAuditSub = "pages"; return "site_audit"; },
    technical: () => { State.activeAuditSub = "technical"; return "site_audit"; },
    reports: () => { State.activeWrSub = "reports"; return "workboard_reports"; },
    workboard: () => { State.activeWrSub = "workboard"; return "workboard_reports"; },
    projects: () => { State.activeSettingsSub = "projects"; return "settings_hub"; },
    all_clients: () => { State.activeSettingsSub = "projects"; return "settings_hub"; },
    gdrive_hub: () => { State.activeSettingsSub = "gdrive"; return "settings_hub"; },
    approvals: () => { State.activeSettingsSub = "approvals"; return "settings_hub"; },
    logs: () => { State.activeSettingsSub = "system"; return "settings_hub"; },
    ai_operations: () => { State.activeSettingsSub = "system"; return "settings_hub"; },
    system_health: () => { State.activeSettingsSub = "system"; return "settings_hub"; },
    seo_overview: () => "dashboard",
    briefs: () => "content_briefs",
  };
  const resolved = legacyMap[tab] ? legacyMap[tab]() : tab;
  State.activeTab = resolved;

  document.querySelectorAll(".nav-item[data-tab]").forEach(item => {
    item.classList.toggle("active", item.dataset.tab === resolved);
  });
  if (window.syncGscNavActiveState) {
    window.syncGscNavActiveState(resolved === "search_console");
  }
  document.querySelectorAll(".view-section").forEach(sec => {
    sec.classList.toggle("active", sec.id === `view-${resolved}`);
  });
  loadCurrentView();
}

function loadCurrentView() {
  switch (State.activeTab) {
    case "dashboard": loadDashboard(); break;
    case "search_console": if (window.loadSearchConsoleView) window.loadSearchConsoleView(); break;
    case "keywords": loadKeywords(); break;
    case "url_manager": if (window.loadUrlManagerView) window.loadUrlManagerView(); break;
    case "site_audit": switchSiteAuditSub(State.activeAuditSub || "pages"); break;
    case "content_briefs": loadContentBriefs(); break;
    case "competitors": loadCompetitors(); break;
    case "workboard_reports": switchWorkboardReportsSub(State.activeWrSub || "reports"); break;
    case "settings_hub": switchSettingsSub(State.activeSettingsSub || "projects"); break;
  }
}

// Global Tenants Fetcher
async function fetchTenants() {
  try {
    const res = await fetch("/api/v1/projects");
    const data = await res.json();
    if (data.status === "SUCCESS") {
      const allT = data.tenants || [];
      State.tenants = allT.filter(t =>
        !EXCLUDED_FIXTURES.includes(t.slug) &&
        t.status !== "FIXTURE" &&
        t.status !== "TEST" &&
        !t.profile?.is_test_fixture
      );

      const select = document.getElementById("tenantSelect");
      if (!select) return;
      select.innerHTML = "";

      if (State.tenants.length === 0) {
        State.activeTenant = "";
        localStorage.setItem("serptect_active_tenant", "");
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = _tx("No projects yet — create one", "پروژه‌ای ثبت نشده — ایجاد پروژه");
        select.appendChild(opt);
        return;
      }

      let hasActive = false;
      State.tenants.forEach(t => {
        const opt = document.createElement("option");
        opt.value = t.slug;
        opt.textContent = `${t.brand_name_fa || t.slug} (${t.slug})`;
        if (t.slug === State.activeTenant) {
          opt.selected = true;
          hasActive = true;
        }
        select.appendChild(opt);
      });

      if (!hasActive && State.tenants.length > 0) {
        State.activeTenant = State.tenants[0].slug;
        select.value = State.activeTenant;
        localStorage.setItem("serptect_active_tenant", State.activeTenant);
      }
    }
  } catch (err) {
    console.error("Error fetching tenants:", err);
  }
}

// 1. DECLUTTERED EXECUTIVE OVERVIEW LOADER (Real SEO Metrics — Zero WAL/SEMRUSH Noise)
async function loadDashboard() {
  const t = State.activeTenant;
  const grid = document.getElementById("dashGlobalStats");
  const projContainer = document.getElementById("dashActiveProjectContent");
  const activeBadge = document.getElementById("dashActiveProjectBadge");
  const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };

  if (!t) {
    if (grid) {
      grid.innerHTML = `
        <div class="stat-card"><div class="stat-label">${escapeHtml(_tx("Target Architecture Pages", "کل صفحات هدف معماری"))}</div><div class="stat-value">${formatNumber(0)}</div><div class="stat-desc">${escapeHtml(_tx("No active project selected", "پروژه‌ای انتخاب نشده است"))}</div></div>
        <div class="stat-card"><div class="stat-label">${escapeHtml(_tx("Active Keywords", "کلمات کلیدی فعال"))}</div><div class="stat-value">${formatNumber(0)}</div><div class="stat-desc">—</div></div>
        <div class="stat-card"><div class="stat-label">${escapeHtml(_tx("Published Blog Articles", "مقالات واقعی وبلاگ زنده"))}</div><div class="stat-value">${formatNumber(0)}</div><div class="stat-desc">—</div></div>
        <div class="stat-card"><div class="stat-label">${escapeHtml(_tx("Technical Audit Findings", "یافته‌های ممیزی فنی"))}</div><div class="stat-value">${formatNumber(0)}</div><div class="stat-desc">—</div></div>
      `;
    }
    setTxt("dashCountRepairs", _tx("{count} pages", "{count} صفحه", { count: formatNumber(0) }));
    setTxt("dashMetaRepairs", _tx("Create a project to populate your architecture.", "برای مشاهده معماری، یک پروژه جدید ایجاد کنید."));
    setTxt("dashCountBrands", _tx("{count} brands", "{count} برند", { count: formatNumber(0) }));
    setTxt("dashMetaBrands", "—");
    setTxt("dashCountBlog", _tx("{count} articles", "{count} مقاله", { count: formatNumber(0) }));
    setTxt("dashMetaBlog", "—");
    if (activeBadge) activeBadge.textContent = _tx("No Project", "بدون پروژه");
    if (projContainer) {
      projContainer.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
          <div>
            <strong>${escapeHtml(_tx("Welcome to SerpTect", "به SerpTect خوش آمدید"))}</strong>
            <div style="font-size:0.84rem; color:var(--text-muted); margin-top:4px;">${escapeHtml(_tx("Create your first SEO project to start crawling, mapping keywords, and building reports.", "اولین پروژه سئوی خود را ایجاد کنید تا خزش، نگاشت کلمات و گزارش‌گیری آغاز شود."))}</div>
          </div>
          <button type="button" class="btn btn-primary btn-sm" onclick="openModal('newProjectModal')">${escapeHtml(_tx("+ New Project", "+ ثبت پروژه جدید"))}</button>
        </div>
      `;
    }
    return;
  }

  try {
    const [resOv, resPages, resBank, resAudit, resTech, resReports] = await Promise.all([
      fetch(`/api/v1/dashboard/overview?tenant_slug=${encodeURIComponent(t)}`),
      fetch(`/api/v1/projects/${encodeURIComponent(t)}/keywords/pages?limit=1`),
      fetch(`/api/v1/projects/${encodeURIComponent(t)}/keywords/bank?limit=1`),
      fetch(`/api/v1/projects/${encodeURIComponent(t)}/article-audit/summary`),
      fetch(`/api/v1/projects/${encodeURIComponent(t)}/technical/findings`),
      fetch(`/api/v1/projects/${encodeURIComponent(t)}/reports`),
    ]);

    const ov = resOv.ok ? await resOv.json() : {};
    const pg = resPages.ok ? await resPages.json() : {};
    const bk = resBank.ok ? await resBank.json() : {};
    const au = resAudit.ok ? await resAudit.json() : {};
    const tc = resTech.ok ? await resTech.json() : {};
    const rp = resReports.ok ? await resReports.json() : {};

    const sum = pg.summary || {};
    const sc = bk.section_counts || {};
    const stats = ov.global_stats || {};
    const proj = ov.active_project || {};
    applyArchitectureTaxonomy(sum);

    const buildPageSummaryBreakdown = () => {
      const parts = [];
      if (sum.taxonomy_mode === "SERVICE_PRODUCT_CORE") {
        if ((sum.primary_non_products_total || 0) > 0) parts.push(_tx("{n} services & core", "{n} خدمات و پایه", { n: formatNumber(sum.primary_non_products_total) }));
        if ((sum.products_total || 0) > 0) parts.push(_tx("{n} products", "{n} محصول", { n: formatNumber(sum.products_total) }));
        if ((sum.blog_articles || 0) > 0) parts.push(_tx("{n} articles", "{n} مقاله", { n: formatNumber(sum.blog_articles) }));
      } else {
        if ((sum.repairs_total || 0) > 0) parts.push(_tx("{n} core/services", "{n} خدمات/اصلی", { n: formatNumber(sum.repairs_total) }));
        if ((sum.brands_total || 0) > 0) parts.push(_tx("{n} brands", "{n} برند", { n: formatNumber(sum.brands_total) }));
        if ((sum.blog_articles || 0) > 0) parts.push(_tx("{n} articles", "{n} مقاله", { n: formatNumber(sum.blog_articles) }));
      }
      return parts.join(" • ") || _tx("0 pages mapped", "بدون صفحه هدف");
    };

    const buildKwSummaryBreakdown = () => {
      const parts = [];
      if (sum.taxonomy_mode === "SERVICE_PRODUCT_CORE") {
        if ((sc.SERVICES_CORE || 0) > 0) parts.push(_tx("{n} services/core", "{n} خدمات/پایه", { n: formatNumber(sc.SERVICES_CORE) }));
        if ((sc.PRODUCTS || 0) > 0) parts.push(_tx("{n} products", "{n} محصول", { n: formatNumber(sc.PRODUCTS) }));
        if ((sc.BLOG || 0) > 0) parts.push(_tx("{n} blog", "{n} بلاگ", { n: formatNumber(sc.BLOG) }));
      } else {
        if ((sc.REPAIRS || 0) > 0) parts.push(_tx("{n} core/services", "{n} خدمات/اصلی", { n: formatNumber(sc.REPAIRS) }));
        if ((sc.BRANDS || 0) > 0) parts.push(_tx("{n} brands", "{n} برند", { n: formatNumber(sc.BRANDS) }));
        if ((sc.BLOG || 0) > 0) parts.push(_tx("{n} blog", "{n} بلاگ", { n: formatNumber(sc.BLOG) }));
      }
      return parts.join(" • ") || _tx("0 active keywords", "بدون کلمه فعال");
    };

    if (grid) {
      grid.innerHTML = `
        <div class="stat-card">
          <div class="stat-label">${escapeHtml(_tx("Target Architecture Pages", "کل صفحات هدف معماری"))}</div>
          <div class="stat-value">${formatNumber(sum.total_pages || 0)}</div>
          <div class="stat-desc">${escapeHtml(buildPageSummaryBreakdown())}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">${escapeHtml(_tx("Active Keywords", "کلمات کلیدی فعال"))}</div>
          <div class="stat-value">${formatNumber(sc.ALL || bk.total_matching || 0)}</div>
          <div class="stat-desc">${escapeHtml(buildKwSummaryBreakdown())}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">${escapeHtml(_tx("Published Blog Articles", "مقالات واقعی وبلاگ زنده"))}</div>
          <div class="stat-value">${formatNumber(au.true_blog_count || au.total_articles || 0)}</div>
          <div class="stat-desc">${escapeHtml(_tx("{count} non-blog pages separated", "{count} صفحه غیربلاگی تفکیک‌شده", { count: formatNumber(au.non_blog_commercial_count || 0) }))}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">${escapeHtml(_tx("Technical Audit Findings", "یافته‌های ممیزی فنی"))}</div>
          <div class="stat-value">${formatNumber(tc.total_findings || 0)}</div>
          <div class="stat-desc">${escapeHtml(_tx("{count} critical issues requiring attention", "{count} مورد بحرانی نیازمند رسیدگی", { count: formatNumber(tc.critical_count || 0) }))}</div>
        </div>
      `;
    }

    // Populate Dynamic Architecture Quick Cards
    if (sum.taxonomy_mode === "SERVICE_PRODUCT_CORE") {
      setTxt("dashCountRepairs", _tx("{count} pages", "{count} صفحه", { count: formatNumber(sum.primary_non_products_total || 0) }));
      const repMetaParts = [];
      if ((sum.services_only_total || 0) > 0) repMetaParts.push(_tx("{n} service pillars", "{n} ستون خدمات", { n: formatNumber(sum.services_only_total) }));
      if ((sum.core_only_total || 0) > 0) repMetaParts.push(_tx("{n} core & landing pages", "{n} صفحه پایه و معرفی", { n: formatNumber(sum.core_only_total) }));
      setTxt("dashMetaRepairs", repMetaParts.join(" • ") || _tx("Core services and landing pages", "صفحات خدمات و پایه"));

      setTxt("dashCountBrands", _tx("{count} products", "{count} محصول", { count: formatNumber(sum.products_total || 0) }));
      const prodMetaParts = [];
      if ((sum.products_create || 0) > 0) prodMetaParts.push(_tx("{n} new CREATE", "{n} جدید CREATE", { n: formatNumber(sum.products_create) }));
      if ((sum.products_optimize || 0) > 0) prodMetaParts.push(_tx("{n} live OPTIMIZE", "{n} موجود زنده", { n: formatNumber(sum.products_optimize) }));
      setTxt("dashMetaBrands", prodMetaParts.join(" • ") || _tx("Product & showcase pages", "صفحات محصول و پروژه"));
    } else {
      setTxt("dashCountRepairs", _tx("{count} pages", "{count} صفحه", { count: formatNumber(sum.repairs_total || 0) }));
      const repMetaParts = [];
      if ((sum.repairs_appliances || 0) > 0) repMetaParts.push(_tx("{n} primary categories", "{n} دسته اصلی", { n: formatNumber(sum.repairs_appliances) }));
      if ((sum.repairs_cat_brand || 0) > 0) repMetaParts.push(_tx("{n} category + brand", "{n} ترکیب دسته+برند", { n: formatNumber(sum.repairs_cat_brand) }));
      if ((sum.repairs_other || 0) > 0) repMetaParts.push(_tx("{n} core & other pages", "{n} سایر صفحات اصلی", { n: formatNumber(sum.repairs_other) }));
      setTxt("dashMetaRepairs", repMetaParts.join(" • ") || _tx("Core commercial & service pages", "صفحات اصلی و تجاری"));

      setTxt("dashCountBrands", _tx("{count} brands", "{count} برند", { count: formatNumber(sum.brands_total || 0) }));
      setTxt(
        "dashMetaBrands",
        _tx(
          "P1: {p1} • P2: {p2} • P3: {p3} ({opt} live + {crt} new)",
          "اولویت ۱: {p1} • اولویت ۲: {p2} • اولویت ۳: {p3} ({opt} زنده + {crt} جدید)",
          {
            p1: formatNumber(sum.brands_p1 || 0),
            p2: formatNumber(sum.brands_p2 || 0),
            p3: formatNumber(sum.brands_p3 || 0),
            opt: formatNumber(sum.brands_optimize || 0),
            crt: formatNumber(sum.brands_create || 0),
          }
        )
      );
    }
    setTxt("dashCountBlog", _tx("{count} articles", "{count} مقاله", { count: formatNumber(sum.blog_articles || 0) }));
    setTxt(
      "dashMetaBlog",
      _tx(
        "{keep} live active • {newc} new • {red} 301 merges",
        "{keep} مقاله زنده فعال • {newc} جدید • {red} ادغام ۳۰۱",
        {
          keep: formatNumber(sum.blog_keep || 0),
          newc: formatNumber(sum.blog_new_converting || 0),
          red: formatNumber(sum.blog_redirects || 0),
        }
      )
    );

    // Approvals Badge (only show if > 0)
    const badge = document.getElementById("approvalsBadge");
    if (badge) {
      if (stats.pending_approvals_count > 0) {
        badge.textContent = formatNumber(stats.pending_approvals_count);
        badge.style.display = "inline-flex";
      } else {
        badge.style.display = "none";
      }
    }

    if (activeBadge) activeBadge.textContent = proj.brand_name || t;

    if (projContainer) {
      const domainUrl = proj.primary_domain || "";
      const dl = (fn) => `/api/v1/projects/${encodeURIComponent(t)}/reports/download?filename=${encodeURIComponent(fn)}`;
      const availableReports = rp.reports || [];
      const xlsxReports = availableReports.filter(r => (r.extension || "").toLowerCase() === ".xlsx").slice(0, 4);
      const quickFilesHtml = xlsxReports.length > 0
        ? xlsxReports.map(r => `<a href="${dl(r.filename)}" download class="btn btn-secondary btn-xs"><bdi dir="ltr">${escapeHtml(r.filename)}</bdi></a>`).join("")
        : `<span style="font-size:0.8rem; color:var(--text-muted);">${escapeHtml(_tx("No spreadsheet deliverables generated yet.", "هنوز فایل اکسل تحویلی تولید نشده است."))}</span>`;

      projContainer.innerHTML = `
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap:16px; align-items:start;">
          <div>
            <div style="font-size:0.76rem; color:var(--text-muted);">${escapeHtml(_tx("Active Project & Domain", "دامنه و پروژه فعال"))}</div>
            <div style="font-size:1rem; font-weight:700; color:var(--text-main); margin-top:3px;">${escapeHtml(proj.brand_name || t)}</div>
            ${domainUrl
              ? `<a href="${escapeHtml(domainUrl)}" target="_blank" rel="noopener noreferrer" class="link-external" style="font-size:0.8rem; margin-top:2px;"><bdi dir="ltr">${escapeHtml(domainUrl)}</bdi> ↗</a>`
              : `<span style="font-size:0.8rem; color:var(--text-muted);">—</span>`}
          </div>
          <div>
            <div style="font-size:0.76rem; color:var(--text-muted);">${escapeHtml(_tx("Workspace Isolation", "سیاست دامنه"))}</div>
            <div style="font-size:0.86rem; font-weight:600; color:var(--text-main); margin-top:4px;">${escapeHtml(_tx("Strict tenant isolation & deterministic SEO governance", "حاکمیت معماری صفحات و ایزوله‌سازی داده"))}</div>
          </div>
          <div>
            <div style="font-size:0.76rem; color:var(--text-muted);">${escapeHtml(_tx("Quick Export Downloads", "دانلود سریع فایل‌های اکسل نهایی"))}</div>
            <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:6px;">
              ${quickFilesHtml}
            </div>
          </div>
        </div>
      `;
    }
  } catch (err) {
    console.error("Error loading dashboard:", err);
  }
}

// 2. PROJECTS LOADER
async function loadProjects() {
  try {
    const res = await fetch("/api/v1/projects");
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tenants = (data.tenants || []).filter(t =>
      !EXCLUDED_FIXTURES.includes(t.slug) &&
      t.status !== "FIXTURE" &&
      t.status !== "TEST" &&
      !t.profile?.is_test_fixture
    );

    const cntEl = document.getElementById("projectsCount");
    if (cntEl) cntEl.textContent = formatNumber(tenants.length);
    const tbody = document.getElementById("projectsTableBody");
    if (!tbody) return;

    if (tenants.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">${escapeHtml(_tx("No projects registered yet. Click '+ New Project' to create one.", "هنوز پروژه‌ای ثبت نشده است. روی «+ ثبت پروژه جدید» کلیک کنید."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = tenants.map(t => {
      const isCur = t.slug === State.activeTenant;
      const proj = t.primary_project || {};
      return `
        <tr style="${isCur ? "background:rgba(59,130,246,0.08);" : ""}">
          <td><strong>${escapeHtml(t.brand_name_fa || t.slug)}</strong></td>
          <td><code>${escapeHtml(t.slug)}</code></td>
          <td><a href="${escapeHtml(t.primary_domain)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent-blue); text-decoration:none;"><bdi dir="ltr">${escapeHtml(t.primary_domain)}</bdi></a></td>
          <td>${getBadgeHtml(t.status || "ACTIVE")}</td>
          <td>${escapeHtml(proj.current_stage || "ONBOARDING")}</td>
          <td>${formatDate(t.created_at)}</td>
          <td style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
            ${isCur
              ? `<span class="badge-status active">${escapeHtml(_tx("Active Project", "پروژه فعال"))}</span>`
              : `<button class="btn btn-secondary btn-sm" onclick="setActiveProject('${escapeHtml(t.slug)}')">${escapeHtml(_tx("Set Active", "انتخاب به عنوان پروژه فعال"))}</button>`
            }
            <button class="btn btn-secondary btn-sm" style="color:var(--accent-red, #b91c1c);" onclick="deleteProjectConfirm('${escapeHtml(t.slug)}')">${escapeHtml(t.slug === "seo_demo_001" ? _tx("Delete Demo", "حذف دمو") : _tx("Delete", "حذف"))}</button>
          </td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("Error loading projects:", err);
  }
}

window.setActiveProject = function(slug) {
  activateTenant(slug, { reloadView: true, notify: true });
};

window.deleteProjectConfirm = async function(slug) {
  const isDemo = slug === "seo_demo_001";
  const msg = isDemo
    ? _tx("Delete the demo project (seo_demo_001) and its local files?", "آیا پروژه دمو (seo_demo_001) و فایل‌های محلی آن حذف شود؟")
    : _tx(`Permanently delete project '${slug}' and its isolated local database/files?`, `آیا پروژه «${slug}» و دیتابیس/فایل‌های محلی آن برای همیشه حذف شود؟`);
  if (!window.confirm(msg)) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(slug)}?delete_files=true`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || _tx("Failed to delete project.", "خطا در حذف پروژه."), "error");
      return;
    }
    showToast(_tx(`Project '${slug}' deleted.`, `پروژه «${slug}» حذف شد.`));
    if (State.activeTenant === slug) {
      State.activeTenant = "";
      localStorage.setItem("serptect_active_tenant", "");
    }
    await fetchTenants();
    await loadProjectsList();
    if (typeof loadDashboard === "function") loadDashboard();
  } catch (err) {
    showToast(_tx("Network error while deleting project.", "خطای شبکه در حذف پروژه."), "error");
  }
};

async function submitNewProject() {
  let slug = document.getElementById("npSlug").value.trim().toLowerCase();
  const brand = document.getElementById("npBrand").value.trim();
  let domain = document.getElementById("npDomain").value.trim();
  const name = document.getElementById("npName").value.trim();

  if (!brand || !domain) {
    showToast(_tx("Please fill in brand name and primary domain.", "لطفاً نام برند و دامنه اصلی را وارد کنید."), "error");
    return;
  }
  if (!/^https?:\/\//i.test(domain)) {
    domain = "https://" + domain;
  }
  if (!slug) {
    try {
      const host = new URL(domain).hostname.replace(/^www\./i, "");
      slug = host.replace(/[^a-z0-9]+/gi, "_").replace(/^_+|_+$/g, "").toLowerCase();
    } catch {
      slug = brand.replace(/[^a-z0-9]+/gi, "_").replace(/^_+|_+$/g, "").toLowerCase();
    }
  }
  if (!slug) {
    showToast(_tx("Please enter a lowercase ASCII slug (e.g. my_site).", "لطفاً یک شناسه انگلیسی مثل my_site وارد کنید."), "error");
    return;
  }

  try {
    const res = await fetch("/api/v1/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug, brand_name_local: brand, brand_name_fa: brand, primary_domain: domain, project_name: name })
    });
    const data = await res.json();
    if (res.ok) {
      showToast(_tx("Project created and initialized successfully.", "پروژه جدید با موفقیت ثبت و راه‌اندازی شد."));
      closeModal("newProjectModal");
      await fetchTenants();
      setActiveProject(slug);
    } else {
      showToast(data.detail || _tx("Failed to create project.", "خطا در ثبت پروژه."), "error");
    }
  } catch (err) {
    showToast(_tx("Network error while creating project.", "خطای شبکه در ثبت پروژه."), "error");
  }
}

// 3. SEO OVERVIEW LOADER
async function loadSEOOverview() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/overview`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    document.getElementById("seoOverviewProjectName").textContent = `${data.brand_name} (${data.primary_domain})`;

    const m = data.metrics || {};
    const grid = document.getElementById("seoOverviewMetrics");
    grid.innerHTML = `
      <div class="stat-card">
        <div class="stat-label">${escapeHtml(_tx("Mapped Keywords", "کل کلمات کلیدی متصل به صفحات"))}</div>
        <div class="stat-value">${formatNumber(m.total_keyword_mappings?.value)}</div>
        <div>${getProvenanceHtml(m.total_keyword_mappings?.provenance)}</div>
      </div>
      <div class="stat-card amber">
        <div class="stat-label">${escapeHtml(_tx("Cannibalization Warnings", "هشدار تداخل و کنیبالیزیشن"))}</div>
        <div class="stat-value">${formatNumber(m.cannibalization_warnings?.value)}</div>
        <div>${getProvenanceHtml(m.cannibalization_warnings?.provenance)}</div>
      </div>
      <div class="stat-card cyan">
        <div class="stat-label">${escapeHtml(_tx("Technical Findings", "یافته‌های خزش فنی (Findings)"))}</div>
        <div class="stat-value">${formatNumber(m.technical_findings_count?.value)}</div>
        <div>${getProvenanceHtml(m.technical_findings_count?.provenance)}</div>
      </div>
      <div class="stat-card emerald">
        <div class="stat-label">${escapeHtml(_tx("Content Backlog", "بک‌لاگ محتوا و تولید"))}</div>
        <div class="stat-value">${formatNumber(m.content_backlog_count?.value)}</div>
        <div>${getProvenanceHtml(m.content_backlog_count?.provenance)}</div>
      </div>
    `;

    // Critical Tasks
    const tasksContainer = document.getElementById("seoOverviewCriticalTasks");
    const tasks = data.critical_tasks || [];
    if (tasks.length === 0) {
      tasksContainer.innerHTML = `<p style="color:var(--text-muted); font-size:0.85rem;">${escapeHtml(_tx("No pending critical tasks.", "هیچ اقدام بحرانی بدون انجام یافت نشد."))}</p>`;
    } else {
      tasksContainer.innerHTML = tasks.map(t => `
        <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 0; border-bottom:1px solid rgba(255,255,255,0.05); font-size:0.85rem;">
          <div>
            <strong>${escapeHtml(t.title)}</strong>
            <div style="font-size:0.75rem; color:var(--text-dim); margin-top:2px;">
              ${escapeHtml(_tx("ICE Score:", "امتیاز ICE:"))} <span style="color:#60a5fa; font-weight:700;">${formatNumber(t.ice_score)}</span> | ${escapeHtml(_tx("Due:", "مهلت:"))} ${escapeHtml(t.due_date || _tx("Unset", "تعیین نشده"))}
            </div>
          </div>
          <div>${getBadgeHtml(t.status)}</div>
        </div>
      `).join("");
    }

    // Anomalies
    const anomContainer = document.getElementById("seoOverviewAnomalies");
    const anoms = data.recent_anomalies || [];
    if (anoms.length === 0) {
      anomContainer.innerHTML = `<p style="color:var(--text-muted); font-size:0.85rem;">${escapeHtml(_tx("No traffic or ranking anomalies detected.", "ناهنجاری افت ترافیک یا رتبه‌ای یافت نشد."))}</p>`;
    } else {
      anomContainer.innerHTML = anoms.map(a => `
        <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 0; border-bottom:1px solid rgba(255,255,255,0.05); font-size:0.85rem;">
          <div>
            <strong>${escapeHtml(a.anomaly_type)}</strong>
            <div style="font-size:0.75rem; color:var(--text-dim); margin-top:2px;">
              ${escapeHtml(a.metric_name)}: ${escapeHtml(_tx("actual {act} (expected {exp})", "مقدار فعلی {act} (انتظاری: {exp})", { act: a.actual_value, exp: a.expected_value }))}
            </div>
          </div>
          <div>${getBadgeHtml(a.severity)}</div>
        </div>
      `).join("");
    }

    // Performance Snapshots
    const snapContainer = document.getElementById("seoOverviewSnapshots");
    const snaps = data.performance_snapshots || [];
    if (snaps.length === 0) {
      snapContainer.innerHTML = `<p style="color:var(--text-muted); font-size:0.85rem;">${escapeHtml(_tx("No monthly performance snapshots recorded.", "گزارش عملکرد ماهانه ثبت نشده است."))}</p>`;
    } else {
      snapContainer.innerHTML = `
        <div class="table-responsive">
          <table class="data-table">
            <thead>
              <tr>
                <th>${escapeHtml(_tx("Month", "ماه"))}</th>
                <th>${escapeHtml(_tx("Total Clicks", "کل کلیک‌ها"))}</th>
                <th>${escapeHtml(_tx("Total Impressions", "کل نمایش‌ها (Impressions)"))}</th>
                <th>${escapeHtml(_tx("Avg. CTR", "میانگین CTR"))}</th>
                <th>${escapeHtml(_tx("Avg. Position", "میانگین رتبه"))}</th>
                <th>${escapeHtml(_tx("Top 10 Queries", "کلمات صفحه اول (Top 10)"))}</th>
              </tr>
            </thead>
            <tbody>
              ${snaps.map(s => `
                <tr>
                  <td><strong>${escapeHtml(s.year_month)}</strong></td>
                  <td>${formatNumber(s.total_clicks)}</td>
                  <td>${formatNumber(s.total_impressions)}</td>
                  <td>${(s.avg_ctr * 100).toFixed(2)}%</td>
                  <td>${Number(s.avg_position || 0).toFixed(1)}</td>
                  <td>${formatNumber(s.top10_keywords_count)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    }

  } catch (err) {
    console.error("Error loading SEO Overview:", err);
  }
}

// 4. KEYWORD RESEARCH LOADER (Page-Centric & Dual-Bank Architecture)
async function loadKeywords() {
  if (!State.activeTenant) return;
  loadKeywordBank();
  loadKeywordClusters();
  loadPageCentricMappings();
  loadPageOpportunities();
  loadSelectedServices();
}

function switchBankSection(sec) {
  State.activeBankSection = sec || "ALL";
  const elAll = document.getElementById("btnBankSecAll");
  const elRep = document.getElementById("btnBankSecRepairs");
  const elBrd = document.getElementById("btnBankSecBrands");
  const elBlog = document.getElementById("btnBankSecBlog");
  if (elAll) elAll.classList.toggle("active", State.activeBankSection === "ALL");
  if (elRep) elRep.classList.toggle("active", State.activeBankSection === (elRep.dataset.targetSection || "REPAIRS"));
  if (elBrd) elBrd.classList.toggle("active", State.activeBankSection === (elBrd.dataset.targetSection || "BRANDS"));
  if (elBlog) elBlog.classList.toggle("active", State.activeBankSection === "BLOG");
  loadKeywordBank();
}

function getClientPriorityBadge(prioCode, prioFa) {
  const code = (prioCode || "").toUpperCase();
  if (code === "P1") return `<span class="badge-status warning">${escapeHtml(_tx("P1", "اولویت ۱"))}</span>`;
  if (code === "P2") return `<span class="badge-status optimize">${escapeHtml(_tx("P2", "اولویت ۲"))}</span>`;
  if (code === "P3") return `<span class="badge-status" style="background:var(--accent-purple-soft); color:var(--accent-purple);">${escapeHtml(_tx("P3", "اولویت ۳"))}</span>`;
  if (code === "BLOG" || code === "CLEANUP") return "";
  return `<span class="badge-status">${escapeHtml(_tx("Other", "سایر"))}</span>`;
}

async function loadKeywordBank() {
  if (!State.activeTenant) return;
  try {
    const q = document.getElementById("kwSearchInput") ? document.getElementById("kwSearchInput").value.trim() : "";
    const intent = document.getElementById("kwIntentFilter") ? document.getElementById("kwIntentFilter").value : "";
    const minVol = document.getElementById("kwMinVolume") ? document.getElementById("kwMinVolume").value : "0";
    const alloc = document.getElementById("kwAllocFilter") ? document.getElementById("kwAllocFilter").value : "ALL";
    const ptype = document.getElementById("kwPageTypeFilter") ? document.getElementById("kwPageTypeFilter").value : "ALL";
    const prio = document.getElementById("kwPriorityFilter") ? document.getElementById("kwPriorityFilter").value : "ALL";
    const sec = State.activeBankSection || "ALL";

    let url = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/bank?min_volume=${minVol}&limit=500`;
    if (intent) url += `&intent=${intent}`;
    if (alloc && alloc !== "ALL") url += `&allocation_status=${alloc}`;
    if (ptype && ptype !== "ALL") url += `&page_type=${ptype}`;
    if (sec && sec !== "ALL") url += `&section=${encodeURIComponent(sec)}`;
    if (prio && prio !== "ALL") url += `&client_priority=${encodeURIComponent(prio)}`;
    if (q) url += `&search=${encodeURIComponent(q)}`;

    let res = await fetch(url);
    let data = null;
    if (res.ok) {
      data = await res.json();
    }

    if (!data || data.status !== "SUCCESS") {
      const tb = document.getElementById("kwBankTableBody");
      if (tb) tb.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">${escapeHtml(_tx("Failed to load keyword bank.", "خطا در دریافت اطلاعات بانک کلمات."))}</td></tr>`;
      return;
    }

    if (data.section_counts) {
      const sc = data.section_counts;
      const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = formatNumber(val || 0); };
      const btnRep = document.getElementById("btnBankSecRepairs");
      const btnBrd = document.getElementById("btnBankSecBrands");
      const lblRep = document.getElementById("labelBankRepairs");
      const lblBrd = document.getElementById("labelBankBrands");
      const hasBrands = (sc.BRANDS || 0) > 0;
      const hasProducts = (sc.PRODUCTS || 0) > 0;

      setTxt("countBankAll", sc.ALL);
      setTxt("countBankBlog", sc.BLOG);
      if (!hasBrands && hasProducts) {
        if (btnRep) btnRep.dataset.targetSection = "SERVICES_CORE";
        if (btnBrd) { btnBrd.style.display = ""; btnBrd.dataset.targetSection = "PRODUCTS"; }
        if (lblRep) lblRep.textContent = _tx("Services & Core Pages (", "خدمات و صفحات پایه (");
        if (lblBrd) lblBrd.textContent = _tx("Products & Projects (", "محصولات و پروژه‌ها (");
        setTxt("countBankRepairs", sc.SERVICES_CORE);
        setTxt("countBankBrands", sc.PRODUCTS);
      } else if (hasBrands) {
        if (btnRep) btnRep.dataset.targetSection = "REPAIRS";
        if (btnBrd) { btnBrd.style.display = ""; btnBrd.dataset.targetSection = "BRANDS"; }
        if (lblRep) lblRep.textContent = _tx("Services & Categories (", "خدمات و دسته‌ها (");
        if (lblBrd) lblBrd.textContent = _tx("Brand Hubs (", "برندها و هاب‌ها (");
        setTxt("countBankRepairs", sc.REPAIRS);
        setTxt("countBankBrands", sc.BRANDS);
      } else {
        if (btnRep) btnRep.dataset.targetSection = "REPAIRS";
        if (btnBrd) btnBrd.style.display = "none";
        if (lblRep) lblRep.textContent = _tx("Core & Commercial Pages (", "صفحات تجاری و پایه (");
        setTxt("countBankRepairs", sc.REPAIRS);
      }
    }

    const countEl = document.getElementById("kwBankCount");
    if (countEl) {
      countEl.innerHTML = _tx(
        "<strong>{tot}</strong> keywords ({mapped} mapped | {unmapped} unmapped)",
        "<strong>{tot}</strong> کلمه ({mapped} تخصیص‌یافته | {unmapped} تخصیص‌نیافته)",
        {
          tot: formatNumber(data.total_matching),
          mapped: formatNumber(data.total_mapped),
          unmapped: formatNumber(data.total_unmapped),
        }
      );
    }

    const tbody = document.getElementById("kwBankTableBody");
    if (!tbody) return;
    const kws = data.keywords || [];

    if (kws.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">${escapeHtml(_tx("No keywords match the selected filters.", "کلمه‌ای با این فیلترها یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = kws.map(k => {
      const serpUrl = `https://www.google.com/search?q=${encodeURIComponent(k.keyword)}`;
      let roleHtml = "";
      if (k.keyword_role === "PRIMARY") roleHtml = `<span class="badge-role primary">${escapeHtml(_tx("Primary", "اصلی"))}</span>`;
      else if (k.keyword_role === "SECONDARY") roleHtml = `<span class="badge-role secondary">${escapeHtml(_tx("Secondary", "فرعی"))}</span>`;
      else if (k.keyword_role === "LONG_TAIL") roleHtml = `<span class="badge-role longtail">${escapeHtml(_tx("Long-Tail", "لانگ‌تیل"))}</span>`;

      const prioHtml = k.allocation_status === "MAPPED" ? getClientPriorityBadge(k.client_priority, k.client_priority_fa) : "";

      let allocHtml = "";
      if (k.allocation_status === "MAPPED" && k.target_page_id) {
        const bucket = (k.architecture_bucket || k.site_section || "SERVICES").toUpperCase();
        let typeBadge = `<span class="badge-page-type landing">${escapeHtml(_tx("Service", "خدمات"))}</span>`;
        let targetJumpSec = k.site_section || "REPAIRS";
        if (bucket === "BRANDS" || k.site_section === "BRANDS") {
          typeBadge = `<span class="badge-page-type brand">${escapeHtml(_tx("Brand Hub", "هاب برند"))}</span>`;
        } else if (bucket === "PRODUCTS") {
          typeBadge = `<span class="badge-page-type brand">${escapeHtml(_tx("Product", "محصول"))}</span>`;
          targetJumpSec = "PRODUCTS";
        } else if (bucket === "CORE") {
          typeBadge = `<span class="badge-page-type landing">${escapeHtml(_tx("Core", "صفحه پایه"))}</span>`;
          if (State.taxonomyMode === "SERVICE_PRODUCT_CORE") targetJumpSec = "REPAIRS_NON_PRODUCTS";
        } else if (bucket === "SERVICES" && State.taxonomyMode === "SERVICE_PRODUCT_CORE") {
          targetJumpSec = "REPAIRS_NON_PRODUCTS";
        } else if (k.site_section === "BLOG" || bucket === "BLOG") {
          typeBadge = `<span class="badge-page-type blog">${escapeHtml(_tx("Article", "مقاله"))}</span>`;
          targetJumpSec = "BLOG";
        }
        allocHtml = `
          <div style="display:flex; flex-direction:column; gap:4px;">
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
              ${typeBadge}
              ${prioHtml}
              <code style="font-size:0.75rem; font-weight:bold;">${escapeHtml(k.target_page_id)}</code>
            </div>
            <button class="btn btn-primary btn-xs" onclick="navigateToTargetPage('${escapeHtml(k.target_page_id)}', '${escapeHtml(targetJumpSec)}')" style="align-self:flex-start; margin-top:2px;">
              ${escapeHtml(_tx("View Target Page ↗", "مشاهده صفحه هدف ↗"))}
            </button>
          </div>
        `;
      } else {
        const reasonTip = escapeHtml(k.decision_reason || _tx("Unmapped", "تخصیص‌نیافته"));
        allocHtml = `<span class="badge-status blocked" title="${reasonTip}">${escapeHtml(_tx("Unmapped", "تخصیص‌نیافته"))}</span>`;
      }

      const clicks = k.gsc_clicks || 0;
      const impr = k.gsc_impressions || 0;
      const gscHtml = (clicks > 0 || impr > 0)
        ? `<div style="font-size:0.8rem;"><strong>${formatNumber(clicks)}</strong> ${escapeHtml(_tx("clicks", "کلیک"))} <span style="color:var(--text-muted);">/ ${formatNumber(impr)} ${escapeHtml(_tx("impr.", "ایمپرشن"))}</span></div>`
        : `<span style="color:var(--text-muted); font-size:0.75rem;">${escapeHtml(_tx("No GSC traffic", "بدون ورودی GSC"))}</span>`;

      return `
        <tr>
          <td>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
              <strong>${escapeHtml(k.keyword)}</strong>
              ${roleHtml}
              <a href="${serpUrl}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(_tx("Search Google", "جستجو در گوگل"))}" class="link-external" style="text-decoration:none; font-size:0.75rem;">SERP ↗</a>
            </div>
          </td>
          <td><strong style="color:#60a5fa;">${formatNumber(k.search_volume)}</strong></td>
          <td><span class="badge-intent">${escapeHtml(k.intent)}</span></td>
          <td><span style="font-size:0.78rem;">${escapeHtml(k.target_cluster || "-")}</span></td>
          <td>${allocHtml}</td>
          <td>${gscHtml}</td>
          <td>${getProvenanceHtml(k.data_provenance)}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("Error loading keywords bank:", err);
  }
}

async function loadKeywordClusters() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/clusters`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const countEl = document.getElementById("clustersCount");
    if (countEl) countEl.textContent = formatNumber(data.total_clusters || 0);
    const tbody = document.getElementById("kwClustersTableBody");
    if (!tbody) return;
    const clusters = data.clusters || [];

    if (clusters.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted);">${escapeHtml(_tx("No keyword clusters found for this project.", "خوشه‌ای برای این پروژه یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = clusters.map(c => {
      const targetUrlHtml = c.primary_target_url
        ? `<a href="${escapeHtml(c.primary_target_url)}" target="_blank" rel="noopener noreferrer" class="link-external" style="font-size:0.8rem; word-break:break-all;">${escapeHtml(c.primary_target_url)} ↗</a>`
        : `<span style="color:var(--text-muted); font-size:0.75rem;">${escapeHtml(_tx("Pending assignment", "در حال تخصیص"))}</span>`;

      return `
        <tr>
          <td><code>${escapeHtml(c.cluster_id || "-")}</code></td>
          <td><strong>${escapeHtml(c.cluster_name || "-")}</strong></td>
          <td><strong>${escapeHtml(c.cluster_id)}</strong></td>
          <td><span class="badge-intent">${escapeHtml(c.primary_intent || "TRANSACTIONAL")}</span></td>
          <td><strong style="color:#60a5fa;">${formatNumber(c.keyword_count || 1)}</strong> ${escapeHtml(_tx("kws", "کلمه"))}</td>
          <td><strong style="color:#10b981;">${formatNumber(c.total_volume || 0)}</strong></td>
          <td>${targetUrlHtml}</td>
          <td>${getBadgeHtml(c.status || "PENDING_REVIEW")}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("Error loading clusters:", err);
  }
}


// Global Targeting View State (3-Section Site Architecture: REPAIRS | BRANDS | BLOG)
State.targetingMode = "REPAIRS";
State.activePageTypeFilter = "REPAIRS";
State.allAlternativesExpanded = false;

// Dynamic Taxonomy Presentation Helper (adapts Dashboard & Architecture labels per project)
function applyArchitectureTaxonomy(sum) {
  if (!sum) return;
  State.archSummary = sum;
  const mode = sum.taxonomy_mode || (
    (sum.brands_total > 0 || sum.repairs_appliances > 0 || sum.repairs_cat_brand > 0)
      ? "APPLIANCE_BRAND"
      : (sum.products_total > 0 ? "SERVICE_PRODUCT_CORE" : "COMMERCIAL_BLOG")
  );
  State.taxonomyMode = mode;

  const dashCardRep = document.getElementById("dashCardRepairs");
  const dashTitleRep = document.getElementById("dashTitleRepairs");
  const dashFooterRep = document.getElementById("dashFooterRepairs");
  const dashCardBrd = document.getElementById("dashCardBrands");
  const dashTitleBrd = document.getElementById("dashTitleBrands");
  const dashFooterBrd = document.getElementById("dashFooterBrands");

  const btnRep = document.getElementById("btnModeRepairs");
  const btnBrd = document.getElementById("btnModeBrands");
  const lblRep = document.getElementById("labelModeRepairs");
  const lblBrd = document.getElementById("labelModeBrands");
  const kwSub = document.getElementById("kwArchitectureSubtitle");
  const kwTab = document.getElementById("kwArchitectureSubtabBtn");
  const dlBrd = document.getElementById("btnDlBrandsXlsx");

  const setDisp = (id, show) => { const el = document.getElementById(id); if (el) el.style.display = show ? "" : "none"; };
  const setTextEl = (el, txt) => { if (el) el.textContent = txt; };

  if (mode === "APPLIANCE_BRAND") {
    if (dashCardRep) dashCardRep.dataset.targetSection = "REPAIRS";
    setTextEl(dashTitleRep, _tx("Services & Categories", "خدمات و دسته‌بندی‌ها"));
    setTextEl(dashFooterRep, _tx("Open Services Architecture →", "ورود به معماری خدمات ←"));
    if (dashCardBrd) {
      dashCardBrd.style.display = "";
      dashCardBrd.dataset.targetSection = "BRANDS";
    }
    setTextEl(dashTitleBrd, _tx("Brand Hubs", "هاب‌ها و صفحات برند"));
    setTextEl(dashFooterBrd, _tx("Open Brand Architecture →", "ورود به معماری برندها ←"));

    if (btnRep) btnRep.dataset.targetSection = "REPAIRS";
    if (btnBrd) { btnBrd.style.display = ""; btnBrd.dataset.targetSection = "BRANDS"; }
    setTextEl(lblRep, _tx("Services & Categories (", "خدمات و دسته‌ها ("));
    setTextEl(lblBrd, _tx("Brand Hubs (", "برندها و هاب‌ها ("));
    setTextEl(kwSub, _tx("Structured site architecture segmented by Services, Brand Hubs, and Blog, plus Keyword Bank & Title Workbench", "تفکیک ساختار سایت به خدمات، برندها و مقالات به همراه بانک کلمات و میز کار تایتل"));
    setTextEl(kwTab, _tx("Page Architecture (Services / Brands / Blog)", "معماری صفحات (خدمات / برندها / مقالات)"));
    if (dlBrd) dlBrd.style.display = (sum.brands_total || 0) > 0 ? "" : "none";

    setDisp("pillRepAll", true);
    setDisp("pillRepNonProdAll", false);
    setDisp("pillRepServices", false);
    setDisp("pillRepCore", false);
    setDisp("pillRepApp", (sum.repairs_appliances || 0) > 0);
    setDisp("pillRepCatBrand", (sum.repairs_cat_brand || 0) > 0);
    setDisp("pillRepOther", true);
    setDisp("pillRepOpt", true);
    setDisp("pillRepCreate", true);
    setDisp("pillSvcCoreOpt", false);
    setDisp("pillSvcCoreCreate", false);
  } else if (mode === "SERVICE_PRODUCT_CORE") {
    if (dashCardRep) dashCardRep.dataset.targetSection = "REPAIRS_NON_PRODUCTS";
    setTextEl(dashTitleRep, _tx("Services & Core Pages", "خدمات و صفحات پایه"));
    setTextEl(dashFooterRep, _tx("Open Services & Core Architecture →", "ورود به بخش خدمات و صفحات پایه ←"));
    if (dashCardBrd) {
      dashCardBrd.style.display = "";
      dashCardBrd.dataset.targetSection = "PRODUCTS";
    }
    setTextEl(dashTitleBrd, _tx("Products & Projects", "محصولات و پروژه‌ها"));
    setTextEl(dashFooterBrd, _tx("Open Products Architecture →", "ورود به بخش محصولات و پروژه‌ها ←"));

    if (btnRep) btnRep.dataset.targetSection = "REPAIRS_NON_PRODUCTS";
    if (btnBrd) { btnBrd.style.display = ""; btnBrd.dataset.targetSection = "PRODUCTS"; }
    setTextEl(lblRep, _tx("Services & Core Pages (", "خدمات و صفحات پایه ("));
    setTextEl(lblBrd, _tx("Products & Projects (", "محصولات و پروژه‌ها ("));
    setTextEl(kwSub, _tx("Structured site architecture segmented by Services, Products/Projects, and Blog, plus Keyword Bank & Title Workbench", "تفکیک ساختار سایت به خدمات، محصولات/پروژه‌ها و وبلاگ به همراه بانک کلمات و میز کار تایتل"));
    setTextEl(kwTab, _tx("Page Architecture (Services / Products / Blog)", "معماری صفحات (خدمات / محصولات / وبلاگ)"));
    if (dlBrd) dlBrd.style.display = "none";

    setDisp("pillRepAll", false);
    setDisp("pillRepNonProdAll", true);
    setDisp("pillRepServices", (sum.services_only_total || 0) > 0);
    setDisp("pillRepCore", (sum.core_only_total || 0) > 0);
    setDisp("pillRepApp", false);
    setDisp("pillRepCatBrand", false);
    setDisp("pillRepOther", false);
    setDisp("pillRepOpt", false);
    setDisp("pillRepCreate", false);
    setDisp("pillSvcCoreOpt", (sum.primary_non_products_optimize || 0) > 0);
    setDisp("pillSvcCoreCreate", (sum.primary_non_products_create || 0) > 0);
    setTextEl(document.getElementById("labelRepNonProdAll"), _tx("All Services & Core (", "همه خدمات و صفحات پایه ("));
    setTextEl(document.getElementById("labelRepServices"), _tx("Service Pillars (", "ستون‌های خدمات ("));
    setTextEl(document.getElementById("labelRepCore"), _tx("Core & About Pages (", "صفحات پایه و معرفی ("));
    setTextEl(document.getElementById("labelProdAll"), _tx("All Products & Projects (", "همه محصولات و پروژه‌ها ("));
  } else {
    if (dashCardRep) dashCardRep.dataset.targetSection = "REPAIRS";
    setTextEl(dashTitleRep, _tx("Core & Commercial Pages", "صفحات تجاری و پایه"));
    setTextEl(dashFooterRep, _tx("Open Core Architecture →", "ورود به معماری صفحات اصلی ←"));
    if (dashCardBrd) dashCardBrd.style.display = "none";

    if (btnRep) btnRep.dataset.targetSection = "REPAIRS";
    if (btnBrd) btnBrd.style.display = "none";
    setTextEl(lblRep, _tx("Core & Commercial Pages (", "صفحات تجاری و پایه ("));
    setTextEl(kwSub, _tx("Structured site architecture segmented by Core Pages and Blog, plus Keyword Bank & Title Workbench", "تفکیک ساختار سایت به صفحات تجاری/پایه و وبلاگ به همراه بانک کلمات و میز کار تایتل"));
    setTextEl(kwTab, _tx("Page Architecture (Core / Blog)", "معماری صفحات (پایه / وبلاگ)"));
    if (dlBrd) dlBrd.style.display = "none";

    setDisp("pillRepAll", true);
    setDisp("pillRepNonProdAll", false);
    setDisp("pillRepServices", (sum.services_only_total || 0) > 0);
    setDisp("pillRepCore", (sum.core_only_total || 0) > 0);
    setDisp("pillRepApp", false);
    setDisp("pillRepCatBrand", false);
    setDisp("pillRepOther", false);
    setDisp("pillRepOpt", true);
    setDisp("pillRepCreate", true);
    setDisp("pillSvcCoreOpt", false);
    setDisp("pillSvcCoreCreate", false);
  }
}

// 4.3.0 Mode Switcher: Dynamic Primary / Secondary (Brands or Products) / Blog Strategy
function switchTargetingMode(mode) {
  let m = (mode === "COMMERCIAL") ? "REPAIRS" : (mode || "REPAIRS");
  if (m === "REPAIRS" && State.taxonomyMode === "SERVICE_PRODUCT_CORE") {
    m = "REPAIRS_NON_PRODUCTS";
  }
  const isPrimary = (m === "REPAIRS" || m === "REPAIRS_NON_PRODUCTS");
  const isProducts = (m === "PRODUCTS");
  const isBrands = (m === "BRANDS");
  const isBlog = (m === "BLOG");

  State.targetingMode = m;
  State.allAlternativesExpanded = false;

  const btnRep = document.getElementById("btnModeRepairs");
  const btnBrd = document.getElementById("btnModeBrands");
  const btnBlog = document.getElementById("btnModeBlog");
  const pillsRep = document.getElementById("pillsRepairs");
  const pillsBrd = document.getElementById("pillsBrands");
  const pillsProd = document.getElementById("pillsProducts");
  const pillsBlog = document.getElementById("pillsBlog");

  if (btnRep) btnRep.classList.toggle("active", isPrimary);
  if (btnBrd) btnBrd.classList.toggle("active", isBrands || isProducts);
  if (btnBlog) btnBlog.classList.toggle("active", isBlog);

  if (pillsRep) pillsRep.style.display = isPrimary ? "flex" : "none";
  if (pillsBrd) pillsBrd.style.display = isBrands ? "flex" : "none";
  if (pillsProd) pillsProd.style.display = isProducts ? "flex" : "none";
  if (pillsBlog) pillsBlog.style.display = isBlog ? "flex" : "none";

  const pillarSel = document.getElementById("pagePillarFilter");
  if (pillarSel) pillarSel.value = "ALL";
  const prioSel = document.getElementById("pagePriorityFilter");
  if (prioSel) prioSel.value = "ALL";

  const activeContainer = isPrimary ? pillsRep : (isProducts ? pillsProd : (isBrands ? pillsBrd : pillsBlog));
  State.activePageTypeFilter = m;
  if (activeContainer) {
    const visiblePills = Array.from(activeContainer.querySelectorAll(".pill-filter")).filter(b => b.style.display !== "none");
    activeContainer.querySelectorAll(".pill-filter").forEach(b => b.classList.remove("active"));
    const targetPill = visiblePills.find(b => b.dataset.ptype === m) || visiblePills[0];
    if (targetPill) {
      targetPill.classList.add("active");
      State.activePageTypeFilter = targetPill.dataset.ptype || m;
    }
  }

  loadPageCentricMappings();
}

// 4.3.1 Toggle Single Alternatives Subrow
function toggleAltsRow(pageId, event) {
  if (event) event.stopPropagation();
  const subrow = document.getElementById(`altsRow-${pageId}`);
  const btn = document.getElementById(`btnToggleAlts-${pageId}`);
  if (!subrow) return;

  const isHidden = subrow.style.display === "none" || !subrow.style.display;
  subrow.style.display = isHidden ? "table-row" : "none";

  if (btn) {
    const count = btn.dataset.count || "";
    if (isHidden) {
      btn.classList.add("expanded");
      btn.innerHTML = _tx("⌃ Collapse secondary", "⌃ بستن کلمات فرعی");
    } else {
      btn.classList.remove("expanded");
      btn.innerHTML = _tx("⌄ +{count} secondary", "⌄ +{count} کلمه جایگزین", { count: formatNumber(count) });
    }
  }
}

// 4.3.2 Toggle All Alternatives
function toggleAllAlternatives() {
  State.allAlternativesExpanded = !State.allAlternativesExpanded;
  const isExp = State.allAlternativesExpanded;

  document.querySelectorAll(".alts-expand-row").forEach(row => {
    row.style.display = isExp ? "table-row" : "none";
  });

  document.querySelectorAll(".btn-toggle-alts").forEach(btn => {
    const count = btn.dataset.count || "";
    if (isExp) {
      btn.classList.add("expanded");
      btn.innerHTML = _tx("⌃ Collapse secondary", "⌃ بستن کلمات فرعی");
    } else {
      btn.classList.remove("expanded");
      btn.innerHTML = _tx("⌄ +{count} secondary", "⌄ +{count} کلمه جایگزین", { count: formatNumber(count) });
    }
  });

  const mainBtn = document.getElementById("btnToggleExpandAll");
  if (mainBtn) {
    mainBtn.innerHTML = isExp
      ? _tx("Collapse All Secondary Keywords ⤊", "بستن همه کلمات فرعی ⤊")
      : _tx("Expand All Secondary Keywords ⤓", "باز کردن همه کلمات فرعی ⤓");
  }
}

// 4.3.3 PAGE-CENTRIC MAPPING LOADER (3-Section Site Architecture: Services / Brands / Blog)
async function loadPageCentricMappings(autoInspectPageId = null) {
  if (!State.activeTenant) return;
  try {
    const q = document.getElementById("pageSearchInput") ? document.getElementById("pageSearchInput").value.trim() : "";
    const action = document.getElementById("pageActionFilter") ? document.getElementById("pageActionFilter").value : "ALL";
    const pillar = document.getElementById("pagePillarFilter") ? document.getElementById("pagePillarFilter").value : "ALL";
    const prio = document.getElementById("pagePriorityFilter") ? document.getElementById("pagePriorityFilter").value : "ALL";
    const ptype = State.activePageTypeFilter || State.targetingMode || "REPAIRS";

    // Sync Excel download links to active tenant
    const setDlHref = (id, fn) => {
      const el = document.getElementById(id);
      if (el) el.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=${encodeURIComponent(fn)}`;
    };
    setDlHref("btnDlMasterMapXlsx", `${State.activeTenant}_keyword_targeting_master_map.xlsx`);
    setDlHref("btnDlBrandsXlsx", `${State.activeTenant}_brand_priority_keyword_research.xlsx`);
    setDlHref("btnDlBlogAuditXlsx", `${State.activeTenant}_blog_targeting_and_audit.xlsx`);

    let url = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/pages?limit=500`;
    if (ptype && ptype !== "ALL") url += `&page_type=${encodeURIComponent(ptype)}`;
    if (prio && prio !== "ALL") url += `&client_priority=${encodeURIComponent(prio)}`;
    if (action && action !== "ALL") url += `&action=${encodeURIComponent(action)}`;
    if (pillar && pillar !== "ALL") url += `&pillar=${encodeURIComponent(pillar)}`;
    if (q) url += `&search=${encodeURIComponent(q)}`;

    let res = await fetch(url);
    let data = null;
    if (res.ok) {
      data = await res.json();
    }

    if (!data || data.status !== "SUCCESS") {
      const tb = document.getElementById("pageTableBody");
      if (tb) tb.innerHTML = `<tr><td colspan="11" style="text-align:center; color:var(--text-muted); padding:20px;">${escapeHtml(_tx("Failed to load targeting data. Please try again.", "خطا در دریافت اطلاعات تارگتینگ. لطفاً مجدداً تلاش کنید."))}</td></tr>`;
      return;
    }

    // Populate Pillar Filter Dropdown once per project if needed
    const pillarSelect = document.getElementById("pagePillarFilter");
    if (pillarSelect && pillarSelect.options.length <= 1 && data.summary && data.summary.pillars) {
      const currentVal = pillarSelect.value;
      data.summary.pillars.forEach(pName => {
        const opt = document.createElement("option");
        opt.value = pName;
        opt.textContent = pName;
        pillarSelect.appendChild(opt);
      });
      pillarSelect.value = currentVal;
    }

    // Update Counters & dynamic taxonomy labels for all sections
    if (data.summary) {
      const s = data.summary;
      const wasDefaultRepairs = (State.activePageTypeFilter === "REPAIRS");
      applyArchitectureTaxonomy(s);

      // If project uses SERVICE_PRODUCT_CORE and initial default filter was REPAIRS, normalize to REPAIRS_NON_PRODUCTS cleanly
      if (wasDefaultRepairs && s.taxonomy_mode === "SERVICE_PRODUCT_CORE") {
        State.targetingMode = "REPAIRS_NON_PRODUCTS";
        State.activePageTypeFilter = "REPAIRS_NON_PRODUCTS";
        const pillsRep = document.getElementById("pillsRepairs");
        if (pillsRep) {
          pillsRep.querySelectorAll(".pill-filter").forEach(b => b.classList.toggle("active", b.dataset.ptype === "REPAIRS_NON_PRODUCTS"));
        }
        return loadPageCentricMappings(autoInspectPageId);
      }

      const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = formatNumber(val || 0); };
      if (s.taxonomy_mode === "SERVICE_PRODUCT_CORE") {
        setTxt("countModeRepairs", s.primary_non_products_total);
        setTxt("countModeBrands", s.products_total);
      } else {
        setTxt("countModeRepairs", s.repairs_total);
        setTxt("countModeBrands", s.brands_total);
      }
      setTxt("countModeBlog", s.blog_articles);

      setTxt("countRepAll", s.repairs_total);
      setTxt("countRepNonProdAll", s.primary_non_products_total);
      setTxt("countRepServices", s.services_only_total);
      setTxt("countRepCore", s.core_only_total);
      setTxt("countRepApp", s.repairs_appliances);
      setTxt("countRepCatBrand", s.repairs_cat_brand);
      setTxt("countRepOther", s.repairs_other);
      setTxt("countRepOpt", s.repairs_optimize);
      setTxt("countRepCreate", s.repairs_create);
      setTxt("countSvcCoreOpt", s.primary_non_products_optimize);
      setTxt("countSvcCoreCreate", s.primary_non_products_create);

      setTxt("countProdAll", s.products_total);
      setTxt("countProdOpt", s.products_optimize);
      setTxt("countProdCreate", s.products_create);

      setTxt("countBrdAll", s.brands_total);
      setTxt("countBrdP1", s.brands_p1);
      setTxt("countBrdP2", s.brands_p2);
      setTxt("countBrdP3", s.brands_p3);
      setTxt("countBrdOpt", s.brands_optimize);
      setTxt("countBrdCreate", s.brands_create);

      setTxt("countBlogAll", s.blog_articles);
      setTxt("countBlogKeep", s.blog_keep);
      setTxt("countBlogNew", s.blog_new_converting);
      setTxt("countBlogRed", s.blog_redirects);
      setTxt("countBlogRew", s.blog_rewrites);
      setTxt("countBlogDel", s.blog_removes);
    }

    const countEl = document.getElementById("pageCount");
    if (countEl) {
      countEl.innerHTML = _tx(
        "<strong>{count}</strong> target pages matched",
        "<strong>{count}</strong> صفحه هدف مطابقت دارد",
        { count: formatNumber(data.total_matching) }
      );
    }

    const tbody = document.getElementById("pageTableBody");
    if (!tbody) return;
    const pages = data.pages || [];

    pages.forEach(p => { State.pagesCache[p.page_id] = p; });

    if (pages.length === 0) {
      tbody.innerHTML = `<tr><td colspan="11" style="text-align:center; color:var(--text-muted); padding:30px;">${escapeHtml(_tx("No target pages match the selected filters.", "هیچ صفحه‌ای با این فیلترها یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = pages.map((p, idx) => {
      const isBlog = p.site_section === "BLOG" || p.page_type_group === "BLOG_ARTICLE";

      const act = p.page_action || p.status || "OPTIMIZE";
      let actBadge = "";
      if (act === "CREATE") actBadge = `<span class="badge-status create">CREATE</span>`;
      else if (act === "OPTIMIZE") actBadge = `<span class="badge-status optimize">OPTIMIZE</span>`;
      else if (act === "301 REDIRECT") actBadge = `<span class="badge-status redirect">301 REDIRECT</span>`;
      else if (act.includes("REWRITE")) actBadge = `<span class="badge-status rewrite">REWRITE</span>`;
      else if (act.includes("REMOVE") || act.includes("410")) actBadge = `<span class="badge-status remove">REMOVE / 410</span>`;
      else actBadge = `<span class="badge-status">${escapeHtml(act)}</span>`;

      const prioBadge = !isBlog ? getClientPriorityBadge(p.client_priority, p.client_priority_fa) : "";
      const childrenBadge = (p.child_pages_count && p.child_pages_count > 0)
        ? `<span class="badge-status active">${escapeHtml(_tx("{count} child pages", "{count} زیرصفحه", { count: formatNumber(p.child_pages_count) }))}</span>`
        : "";

      const rawBadgeUrl = p.target_url_badge || p.target_url || p.proposed_url || p.existing_url || "";
      let urlBadgeType = "existing";
      let cleanUrl = rawBadgeUrl;
      let badgeLabel = _tx("Existing", "موجود");

      if (rawBadgeUrl.includes("[Existing/Reposition]")) {
        urlBadgeType = "existing";
        badgeLabel = _tx("Live (301 Move)", "زنده (انتقال ۳۰۱)");
        cleanUrl = rawBadgeUrl.replace("[Existing/Reposition]", "").trim();
      } else if (rawBadgeUrl.includes("[Existing]")) {
        urlBadgeType = "existing";
        badgeLabel = _tx("Existing", "موجود");
        cleanUrl = rawBadgeUrl.replace("[Existing]", "").trim();
      } else if (rawBadgeUrl.includes("[New]") || rawBadgeUrl.includes("[Proposed]")) {
        urlBadgeType = "proposed";
        badgeLabel = _tx("New", "جدید");
        cleanUrl = rawBadgeUrl.replace("[New]", "").replace("[Proposed]", "").trim();
      } else if (rawBadgeUrl.includes("[301 -> ]") || rawBadgeUrl.includes("[Redirect to]")) {
        urlBadgeType = "redirect";
        badgeLabel = _tx("301 Redirect", "ریدایرکت ۳۰۱");
        cleanUrl = rawBadgeUrl.replace("[301 -> ]", "").replace("[Redirect to]", "").trim();
      }

      const urlHtml = cleanUrl && cleanUrl !== "NONE"
        ? `<div style="display:flex; align-items:center; gap:4px; flex-wrap:wrap;">
             <span class="url-badge ${urlBadgeType}">${escapeHtml(badgeLabel)}</span>
             <a href="${escapeHtml(cleanUrl)}" target="_blank" rel="noopener noreferrer" class="link-external" style="font-size:0.78rem; word-break:break-all;"><bdi dir="ltr">${escapeHtml(cleanUrl)}</bdi> ↗</a>
           </div>`
        : `<span style="color:var(--text-muted); font-size:0.75rem;">-</span>`;

      const assigned = p.assigned_keywords || [];
      const alts = assigned.filter(k => k.role !== "PRIMARY");
      const hasAlts = alts.length > 0;

      const altsBtnHtml = hasAlts
        ? `<button id="btnToggleAlts-${escapeHtml(p.page_id)}" class="btn-toggle-alts" data-count="${alts.length}" onclick="toggleAltsRow('${escapeHtml(p.page_id)}', event)">
             ${escapeHtml(_tx("⌄ +{count} secondary", "⌄ +{count} کلمه جایگزین", { count: formatNumber(alts.length) }))}
           </button>`
        : "";

      const seoTitlePreview = p.seo_title
        ? `<div style="font-size:0.72rem; color:var(--text-muted); margin-top:3px;">${escapeHtml(_tx("Title:", "تایتل:"))} ${escapeHtml(p.seo_title)}</div>`
        : "";

      const mainRowHtml = `
        <tr id="pageRow-${escapeHtml(p.page_id)}" class="target-page-row">
          <td>
            <div style="display:flex; flex-direction:column; align-items:center; gap:2px;">
              <span style="font-weight:700; font-size:0.85rem; color:var(--text-muted);">${formatNumber(idx + 1)}</span>
              <code style="font-weight:bold; color:var(--accent-primary); font-size:0.72rem;">${escapeHtml(p.page_id)}</code>
            </div>
          </td>
          <td>
            <div style="font-weight:600; color:var(--text-primary); font-size:0.88rem; line-height:1.45; display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
              <span>${escapeHtml(p.page_name)}</span>
              ${prioBadge}
              ${childrenBadge}
            </div>
            ${seoTitlePreview}
            ${altsBtnHtml}
          </td>
          <td>${actBadge}</td>
          <td><strong style="color:#60a5fa; font-size:0.85rem;">${formatNumber(p.total_search_volume || 0)}</strong></td>
          <td><span style="font-size:0.82rem; font-weight:600;">${p.total_gsc_clicks > 0 ? formatNumber(p.total_gsc_clicks) : "-"}</span></td>
          <td><span style="font-size:0.82rem; color:var(--text-muted);">${p.google_rank || "-"}</span></td>
          <td><span class="badge-intent" style="font-size:0.7rem;">${escapeHtml(p.search_intent || "COMMERCIAL")}</span></td>
          <td><span style="font-size:0.78rem; color:var(--text-muted);">${escapeHtml(p.pillar || "-")}</span></td>
          <td>
            <div style="font-weight:600; font-size:0.82rem;">${escapeHtml(p.primary_keyword)}</div>
            <a href="https://www.google.com/search?q=${encodeURIComponent(p.primary_keyword)}" target="_blank" rel="noopener noreferrer" class="link-external" style="font-size:0.72rem; text-decoration:none;">SERP ↗</a>
          </td>
          <td>${urlHtml}</td>
          <td>
            <button class="btn btn-primary btn-xs" onclick="inspectTargetPage('${escapeHtml(p.page_id)}')" title="${escapeHtml(_tx("View 21-field architecture specification", "مشاهده شناسنامه ۲۱ گانه معماری و تحلیل سئو"))}">
              ${escapeHtml(_tx("Spec", "شناسنامه"))}
            </button>
          </td>
        </tr>
      `;

      // Expandable Subrow (Child Table for Alternative Keywords)
      let subRowHtml = "";
      if (hasAlts) {
        const altsRows = alts.map(alt => {
          const altSerp = `https://www.google.com/search?q=${encodeURIComponent(alt.keyword)}`;
          return `
            <tr>
              <td>
                <span style="color:#38bdf8; font-weight:600; margin-inline-end:4px;">↳</span>
                <strong style="color:var(--text-primary);">${escapeHtml(alt.keyword)}</strong>
                <a href="${altSerp}" target="_blank" rel="noopener noreferrer" class="link-external" style="margin-inline-start:6px; font-size:0.72rem; text-decoration:none;">SERP ↗</a>
              </td>
              <td><span class="badge-role ${alt.role === 'SECONDARY' ? 'secondary' : 'longtail'}">${escapeHtml(alt.role || 'Secondary')}</span></td>
              <td><strong style="color:#60a5fa;">${formatNumber(alt.search_volume || 0)}</strong></td>
              <td>${alt.gsc_clicks > 0 ? formatNumber(alt.gsc_clicks) : "-"}</td>
              <td>${alt.gsc_position || alt.google_rank || "-"}</td>
              <td><span class="badge-intent" style="font-size:0.68rem;">${escapeHtml(alt.search_intent || p.search_intent)}</span></td>
              <td style="color:var(--text-muted); font-size:0.75rem;">${escapeHtml(alt.decision_reason || _tx("Same intent", "هم‌قصد"))}</td>
            </tr>
          `;
        }).join("");

        subRowHtml = `
          <tr id="altsRow-${escapeHtml(p.page_id)}" class="alts-expand-row" style="display:none;">
            <td colspan="11">
              <div class="alts-container">
                <div style="font-weight:700; font-size:0.78rem; color:#93c5fd; margin-bottom:8px; display:flex; align-items:center; gap:6px;">
                  <span>${escapeHtml(_tx("Secondary & same-intent keywords assigned to:", "کلمات کلیدی جایگزین و هم‌قصد اختصاص‌یافته به:"))}</span>
                  <span style="color:var(--text-main);">${escapeHtml(p.page_name)}</span>
                  <span style="font-size:0.72rem; color:var(--text-muted);">(${escapeHtml(_tx("{count} keywords", "{count} کلمه", { count: formatNumber(alts.length) }))})</span>
                </div>
                <table class="alts-table">
                  <thead>
                    <tr>
                      <th>${escapeHtml(_tx("Secondary Keyword", "کلمه کلیدی جایگزین"))}</th>
                      <th style="width:100px;">${escapeHtml(_tx("Role", "نقش"))}</th>
                      <th style="width:80px;">${escapeHtml(_tx("Volume", "حجم سرچ"))}</th>
                      <th style="width:75px;">${escapeHtml(_tx("GSC Clicks", "کلیک GSC"))}</th>
                      <th style="width:70px;">${escapeHtml(_tx("Position", "رتبه گوگل"))}</th>
                      <th style="width:110px;">${escapeHtml(_tx("Intent", "قصد کاربر"))}</th>
                      <th>${escapeHtml(_tx("Assignment Reason", "علت تخصیص به این صفحه"))}</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${altsRows}
                  </tbody>
                </table>
              </div>
            </td>
          </tr>
        `;
      }

      return mainRowHtml + subRowHtml;
    }).join("");

    if (autoInspectPageId) {
      inspectTargetPage(autoInspectPageId);
    }
  } catch (err) {
    console.error("Error loading page-centric mappings:", err);
  }
}


// Bi-directional navigation helper: From keyword bank to target page (auto-selects exact section tab!)
function navigateToTargetPage(pageId, siteSection = null) {
  switchKwSubTab("mappings");
  if (siteSection && ["REPAIRS", "REPAIRS_NON_PRODUCTS", "PRODUCTS", "BRANDS", "BLOG"].includes(siteSection)) {
    const resolved = (siteSection === "REPAIRS" && State.taxonomyMode === "SERVICE_PRODUCT_CORE")
      ? "REPAIRS_NON_PRODUCTS"
      : siteSection;
    State.targetingMode = resolved;
    State.activePageTypeFilter = resolved;
    const isPrimary = (resolved === "REPAIRS" || resolved === "REPAIRS_NON_PRODUCTS");
    const isProducts = (resolved === "PRODUCTS");
    const isBrands = (resolved === "BRANDS");
    const isBlog = (resolved === "BLOG");
    const btnRep = document.getElementById("btnModeRepairs");
    const btnBrd = document.getElementById("btnModeBrands");
    const btnBlog = document.getElementById("btnModeBlog");
    const pillsRep = document.getElementById("pillsRepairs");
    const pillsBrd = document.getElementById("pillsBrands");
    const pillsProd = document.getElementById("pillsProducts");
    const pillsBlog = document.getElementById("pillsBlog");
    if (btnRep) btnRep.classList.toggle("active", isPrimary);
    if (btnBrd) btnBrd.classList.toggle("active", isBrands || isProducts);
    if (btnBlog) btnBlog.classList.toggle("active", isBlog);
    if (pillsRep) pillsRep.style.display = isPrimary ? "flex" : "none";
    if (pillsBrd) pillsBrd.style.display = isBrands ? "flex" : "none";
    if (pillsProd) pillsProd.style.display = isProducts ? "flex" : "none";
    if (pillsBlog) pillsBlog.style.display = isBlog ? "flex" : "none";
  }
  const searchInput = document.getElementById("pageSearchInput");
  if (searchInput) searchInput.value = pageId;
  loadPageCentricMappings(pageId);
}

// Bi-directional navigation helper: From target page modal back to keyword bank
function navigateToKeywordInBank(keyword) {
  closeModal("mappingInspectModal");
  switchKwSubTab("bank");
  const kwInput = document.getElementById("kwSearchInput");
  if (kwInput) kwInput.value = keyword;
  loadKeywordBank();
}

// Switch between subtabs inside the Keywords view
function switchKwSubTab(subName) {
  document.querySelectorAll(".kw-subtab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.sub === subName);
  });
  ["mappings", "bank", "selected-30", "clusters", "opportunities"].forEach(s => {
    const el = document.getElementById(`kwSub-${s}`);
    if (el) el.style.display = s === subName ? "block" : "none";
  });
}

// Comprehensive Target Page Inspector Modal
async function inspectTargetPage(pageId) {
  State.currentInspectedPageId = pageId;
  let p = State.pagesCache[pageId];

  if (!p) {
    try {
      const res = await fetch(`/api/v1/projects/${State.activeTenant}/keywords/pages/${pageId}`);
      const data = await res.json();
      if (data.status === "SUCCESS") {
        p = data.page;
        State.pagesCache[pageId] = p;
      }
    } catch (e) {
      console.error("Failed to fetch page detail:", e);
    }
  }

  if (!p) {
    showToast(_tx("Page {id} not found.", "اطلاعات صفحه {id} یافت نشد.", { id: pageId }), "error");
    return;
  }

  // Header Elements
  if (document.getElementById("modalPageId")) document.getElementById("modalPageId").textContent = p.page_id;
  if (document.getElementById("modalPageTitle")) document.getElementById("modalPageTitle").textContent = p.page_name;
  
  const typeEl = document.getElementById("modalPageTypeBadge");
  if (typeEl) {
    const isLand = p.page_type_group === "COMMERCIAL_LANDING";
    typeEl.className = `badge-page-type ${isLand ? "landing" : "blog"}`;
    typeEl.textContent = isLand ? _tx("Commercial Landing", "لندینگ تجاری") : _tx("Blog Article", "مقاله بلاگ");
  }

  const actEl = document.getElementById("modalPageActionBadge");
  if (actEl) {
    actEl.className = `badge-status ${p.page_action === "CREATE" ? "active" : (p.page_action === "OPTIMIZE" ? "warning" : "blocked")}`;
    actEl.textContent = p.page_action || "OPTIMIZE";
  }

  const proposedUrl = p.proposed_url && p.proposed_url !== "NONE" ? p.proposed_url : p.existing_url;
  const propUrlEl = document.getElementById("modalProposedUrlText");
  if (propUrlEl) {
    propUrlEl.innerHTML = proposedUrl 
      ? `<a href="${escapeHtml(proposedUrl)}" target="_blank" rel="noopener noreferrer" class="link-external"><bdi dir="ltr">${escapeHtml(proposedUrl)}</bdi> ↗</a>` 
      : "-";
  }

  // 1. Tab 1: Assigned Keywords Table
  const assigned = p.assigned_keywords || [];
  if (document.getElementById("modalKwCount")) document.getElementById("modalKwCount").textContent = formatNumber(assigned.length);
  const kwTbody = document.getElementById("modalAssignedKwBody");
  if (kwTbody) {
    if (assigned.length === 0) {
      kwTbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:16px;">${escapeHtml(_tx("No keywords assigned to this page.", "هیچ کلمه‌ای به این صفحه اختصاص نیافته است."))}</td></tr>`;
    } else {
      kwTbody.innerHTML = assigned.map(item => {
        let roleBadge = "";
        if (item.role === "PRIMARY") roleBadge = `<span class="badge-role primary">${escapeHtml(_tx("Primary", "کلمه اصلی"))}</span>`;
        else if (item.role === "SECONDARY") roleBadge = `<span class="badge-role secondary">${escapeHtml(_tx("Secondary", "فرعی"))}</span>`;
        else roleBadge = `<span class="badge-role longtail">${escapeHtml(_tx("Long-Tail", "لانگ‌تیل"))}</span>`;

        const serpLink = `https://www.google.com/search?q=${encodeURIComponent(item.keyword)}`;
        const gscStat = (item.gsc_clicks > 0 || item.gsc_impressions > 0)
          ? _tx("{clicks} clicks / pos {pos}", "{clicks} کلیک / رتبه {pos}", {
              clicks: formatNumber(item.gsc_clicks),
              pos: item.gsc_position ? item.gsc_position.toFixed(1) : "-",
            })
          : `<span style="color:var(--text-muted); font-size:0.75rem;">-</span>`;

        return `
          <tr>
            <td>
              <strong>${escapeHtml(item.keyword)}</strong>
              <a href="${serpLink}" target="_blank" rel="noopener noreferrer" class="link-external" style="margin-inline-start:4px; text-decoration:none; font-size:0.75rem;">SERP ↗</a>
            </td>
            <td>${roleBadge}</td>
            <td><span class="badge-intent">${escapeHtml(item.search_intent || "TRANSACTIONAL")}</span></td>
            <td><strong style="color:#60a5fa;">${formatNumber(item.search_volume || 0)}</strong></td>
            <td>${gscStat}</td>
            <td><span style="font-size:0.75rem; color:var(--text-muted);">${escapeHtml(item.serp_evidence || "-")}</span></td>
            <td><span style="font-size:0.78rem;">${escapeHtml(item.decision_reason || "-")}</span></td>
            <td>
              <button class="btn btn-secondary btn-xs" onclick="navigateToKeywordInBank('${escapeHtml(item.keyword)}')" title="${escapeHtml(_tx("Inspect in Keyword Bank", "بررسی در بانک جامع کلمات"))}">
                ${escapeHtml(_tx("Keyword Bank ↗", "بانک کلمات ↗"))}
              </button>
            </td>
          </tr>
        `;
      }).join("");
    }
  }

  // 2. Tab 2: 21-Field Architecture Inspector Grid
  const grid = document.getElementById("inspect21GridContent");
  if (grid) {
    const fields = [
      { num: 1, label: _tx("Page ID", "Page ID (شناسه صفحه)"), val: escapeHtml(p.page_id) },
      { num: 2, label: _tx("Page Name", "Page Name (نام صفحه)"), val: escapeHtml(p.page_name) },
      { num: 3, label: _tx("Parent Page", "Parent Page (صفحه والد)"), val: p.parent_page ? `<a href="${escapeHtml(p.parent_page)}" target="_blank" rel="noopener noreferrer" class="link-external"><bdi dir="ltr">${escapeHtml(p.parent_page)}</bdi> ↗</a>` : "/" },
      { num: 4, label: _tx("Child Pages", "Child Pages (صفحات فرزند)"), val: escapeHtml(p.child_pages || "-") },
      { num: 5, label: _tx("Architecture Level", "Level (سطح در معماری)"), val: formatNumber(p.level || 1) },
      { num: 6, label: _tx("Primary Keyword", "Primary Keyword (کلمه کلیدی اصلی)"), val: `<strong>${escapeHtml(p.primary_keyword)}</strong>` },
      { num: 7, label: _tx("Secondary Keywords", "Secondary Keywords (کلمات فرعی)"), val: escapeHtml(Array.isArray(p.secondary_keywords) ? p.secondary_keywords.join(", ") : (p.secondary_keywords || "-")) },
      { num: 8, label: _tx("Brand", "Brand (نام برند)"), val: escapeHtml(p.brand || State.activeTenant) },
      { num: 9, label: _tx("Location", "Location (موقعیت جغرافیایی)"), val: escapeHtml(p.location || "—") },
      { num: 10, label: _tx("Attributes / Page Type", "Attributes (ویژگی‌ها و نوع لندینگ)"), val: escapeHtml(p.attributes || "SERVICE_LANDING") },
      { num: 11, label: _tx("Search Intent", "Search Intent (قصد جستجو)"), val: getBadgeHtml(p.search_intent) },
      { num: 12, label: _tx("Existing URL", "Existing URL (آدرس فعلی سایت)"), val: p.existing_url && p.existing_url !== "NONE" ? `<a href="${escapeHtml(p.existing_url)}" target="_blank" rel="noopener noreferrer" class="link-external"><bdi dir="ltr">${escapeHtml(p.existing_url)}</bdi> ↗</a>` : "-" },
      { num: 13, label: _tx("Proposed URL", "Proposed URL (آدرس هدف پیشنهادی)"), val: p.proposed_url && p.proposed_url !== "NONE" ? `<a href="${escapeHtml(p.proposed_url)}" target="_blank" rel="noopener noreferrer" class="link-external"><bdi dir="ltr">${escapeHtml(p.proposed_url)}</bdi> ↗</a>` : "-" },
      { num: 14, label: _tx("Page Action", "Page Action (عملیات صفحه)"), val: getBadgeHtml(p.page_action || "OPTIMIZE") },
      { num: 15, label: _tx("SERP Evidence", "SERP Evidence (مدرک سئو در گوگل)"), val: escapeHtml(p.serp_evidence || "-") },
      { num: 16, label: _tx("Conversion Potential", "Conversion Potential (پتانسیل تبدیل)"), val: escapeHtml(p.conversion_potential || _tx("HIGH (Hypothesis)", "HIGH (فرضیه اولیه)")) },
      { num: 17, label: _tx("CTR Opportunity", "CTR Opportunity (فرصت نرخ کلیک)"), val: escapeHtml(p.ctr_opportunity || _tx("Standard", "عادی")) },
      { num: 18, label: _tx("Future Value", "Future Value (ارزش و مقیاس‌پذیری)"), val: escapeHtml(p.future_value || "MULTI_LEVEL_SCALABLE") },
      { num: 19, label: _tx("Decision Reason", "Decision Reason (علت انتخاب صفحه)"), val: escapeHtml(p.decision_reason || "-") },
      { num: 20, label: _tx("Priority", "Priority (اولویت اجرا)"), val: escapeHtml(p.priority || "MEDIUM") },
      { num: 21, label: _tx("Confidence", "Confidence (میزان اطمینان)"), val: `<span class="confidence-bar"><span class="confidence-fill" style="width:${Math.round((p.confidence || 0.85)*100)}%;"></span></span> (${formatNumber(Math.round((p.confidence || 0.85)*100))}${_pctSym()})` }
    ];

    grid.innerHTML = fields.map(f => `
      <div class="inspect-field-card">
        <div class="inspect-label">#${formatNumber(f.num)} — ${escapeHtml(f.label)}</div>
        <div class="inspect-val">${f.val}</div>
      </div>
    `).join("");
  }

  // Switch to Tab 1 by default
  switchModalTab("keywords");

  openModal("mappingInspectModal");
}

function switchModalTab(tabName) {
  document.querySelectorAll(".modal-subtab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.modtab === tabName);
  });
  ["keywords", "architecture"].forEach(t => {
    const el = document.getElementById(`modView-${t}`);
    if (el) el.style.display = t === tabName ? "block" : "none";
  });
}

// Quick Review action for a target page
async function quickReviewPage(pageId, decision) {
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/pages/${encodeURIComponent(pageId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision: decision,
        feedback_notes: `Operator quick decision: ${decision}`
      })
    });
    const data = await res.json();
    if (data.status === "SUCCESS") {
      showToast(data.message, "success");
      // Update local cache and UI
      if (State.pagesCache[pageId]) {
        State.pagesCache[pageId].status = decision;
      }
      loadPageCentricMappings();
    } else {
      showToast(data.detail || _tx("Failed to submit decision.", "خطا در ثبت تصمیم"), "error");
    }
  } catch (err) {
    console.error("Error submitting page review:", err);
    showToast(_tx("Server connection error.", "خطا در ارتباط با سرور"), "error");
  }
}

// Submit comprehensive review from modal
async function submitModalPageReview(decision) {
  const pageId = State.currentInspectedPageId;
  if (!pageId) return;

  const notes = document.getElementById("pageReviewNotes") ? document.getElementById("pageReviewNotes").value.trim() : "";
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/pages/${encodeURIComponent(pageId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision: decision,
        feedback_notes: notes
      })
    });
    const data = await res.json();
    if (data.status === "SUCCESS") {
      showToast(data.message, "success");
      if (State.pagesCache[pageId]) {
        State.pagesCache[pageId].status = decision;
      }
      closeModal("mappingInspectModal");
      loadPageCentricMappings();
    } else {
      showToast(data.detail || _tx("Failed to submit decision.", "خطا در ثبت تصمیم"), "error");
    }
  } catch (err) {
    console.error("Error submitting modal page review:", err);
    showToast(_tx("Server connection error.", "خطا در ارتباط با سرور"), "error");
  }
}

// Compatibility alias for inspectMapping21
function inspectMapping21(mappingId) {
  inspectTargetPage(mappingId);
}

async function loadPageOpportunities() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/opportunities`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tbody = document.getElementById("kwOpportunitiesTableBody");
    if (!tbody) return;
    const opps = data.opportunities || [];

    if (opps.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">${escapeHtml(_tx("No new landing page opportunities found.", "فرصت لندینگ جدیدی یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = opps.map(o => {
      const pkw = o.primary_keyword || o["Primary Keyword"] || o.keyword || "-";
      const url = o.proposed_url || o["Proposed URL"] || `/${o.proposed_slug || ''}`;
      const title = o.page_name || o["Page Name"] || o.page_title || "-";
      const h1 = o.suggested_h1 || o.h1 || title;
      const prio = o.priority || o["Priority"] || "HIGH";
      const reason = o.reason_for_creation || o["Reason for Creation"] || o.reason_for_new_page || o.evidence || "-";
      return `
        <tr>
          <td>
            <strong>${escapeHtml(pkw)}</strong>
            <a href="https://www.google.com/search?q=${encodeURIComponent(pkw)}" target="_blank" rel="noopener noreferrer" class="link-external" style="margin-inline-start:6px; text-decoration:none; font-size:0.75rem;">SERP ↗</a>
          </td>
          <td><a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" class="link-external" style="color:var(--accent-blue); text-decoration:none; font-size:0.8rem;"><bdi dir="ltr">${escapeHtml(url)}</bdi> ↗</a></td>
          <td>${escapeHtml(title)}</td>
          <td>${escapeHtml(h1)}</td>
          <td>${getBadgeHtml(prio)}</td>
          <td style="font-size:0.8rem; color:var(--text-muted);">${escapeHtml(reason)}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("Error loading opportunities:", err);
  }
}

// 4.5 Dedicated Title & H1 SEO Workbench for Selected Core Pages
async function loadSelectedServices() {
  if (!State.activeTenant) return;
  try {
    const q = (document.getElementById("selectedServicesSearchInput")?.value || "").trim();
    const catSelect = document.getElementById("selectedServicesCategoryFilter");
    const cat = catSelect?.value || "ALL";

    // Update download links
    const setHref = (id, filename) => {
      const el = document.getElementById(id);
      if (el) el.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=${encodeURIComponent(filename)}`;
    };
    setHref("btnDlSelectedXlsx", "Selected_Services_Keyword_Targeting_Master.xlsx");
    setHref("btnDlSelectedCoreCsv", "Selected_Services_Keyword_Mapping_30.csv");
    setHref("btnDlSelectedKwCsv", "Selected_Services_Keywords_Bank.csv");
    
    const previewBtn = document.getElementById("btnPreviewSelectedHtml");
    if (previewBtn) {
      previewBtn.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=Selected_Services_Keyword_Report.html`;
    }

    let url = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/selected-services?category=${encodeURIComponent(cat)}`;
    if (q) url += `&search=${encodeURIComponent(q)}`;

    const res = await fetch(url);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const services = data.services || [];

    // Dynamically populate category filter options from project data
    if (catSelect && cat === "ALL") {
      const uniqueCats = Array.from(new Set(services.map(s => String(s.Category || "").trim()).filter(Boolean)));
      while (catSelect.options.length > 1) catSelect.remove(1);
      uniqueCats.forEach(cName => {
        const opt = document.createElement("option");
        opt.value = cName;
        opt.textContent = cName;
        catSelect.appendChild(opt);
      });
    }

    // Update KPIs
    const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setTxt("kpiSelectedCount", formatNumber(data.total_services || 0));
    setTxt("kpiSelectedVolume", formatNumber(data.total_search_volume || 0));
    setTxt("kpiSelectedKeywords", formatNumber(data.total_keywords || 0));

    const tbody = document.getElementById("selectedServicesTableBody");
    if (!tbody) return;

    if (services.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding:35px; color:var(--text-muted);">${escapeHtml(_tx("No matching pages found.", "صفحه‌ای با این مشخصات یافت نشد."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = services.map((s, idx) => {
      const sid = s.Service_ID || s.page_id || `SRV-${idx + 1}`;
      const pid = s.page_id || sid;
      const catLabel = s.Category || "-";

      const srvName = s.Service_Name || s.page_name || "-";
      const pkw = s.primary_keyword || srvName;
      const vol = s.Direct_Search_Volume || s.total_search_volume || 0;
      const menuUrl = s.Original_Menu_URL || s.existing_url || "-";
      const kwCount = s.Direct_Keywords_Count || (s.assigned_keywords ? s.assigned_keywords.length : 0);

      const seoTitle = s.seo_title || s.recommended_seo_title || "";
      const h1 = s.h1 || s.recommended_h1 || "";
      const metaDesc = s.meta_description || s.recommended_meta_description || "";
      const kw1 = s.seo_title_kw1 || "";
      const kw1_v = s.seo_title_kw1_volume || 0;
      const kw2 = s.seo_title_kw2 || "";
      const kw2_v = s.seo_title_kw2_volume || 0;
      const liveTitle = s.live_title || _tx("Not set", "ثبت نشده");
      const liveH1 = s.live_h1 || _tx("Missing H1", "فاقد تگ H1");
      const isMissingH1 = !s.live_h1 || String(liveH1).includes("فاقد") || String(liveH1).toLowerCase().includes("missing");

      const titleLen = seoTitle.length;
      const h1Len = h1.length;
      const metaDescLen = metaDesc.length;
      let titleCounterColor = "#10b981";
      if (titleLen > 65) titleCounterColor = "#ef4444";
      else if (titleLen > 60) titleCounterColor = "#f59e0b";

      const topKws = Array.isArray(s.top_keywords)
        ? s.top_keywords
        : (Array.isArray(s.assigned_keywords) ? s.assigned_keywords : []);
      const chipsHtml = topKws.slice(0, 4).map(k => `
        <span class="badge-status optimize" style="font-weight:600;" title="${escapeHtml(_tx("Search volume:", "حجم جستجو:"))} ${formatNumber(k.volume || k.search_volume || 0)}">
          ${escapeHtml(k.keyword || "")} <strong>(${formatNumber(k.volume || k.search_volume || 0)})</strong>
        </span>
      `).join("");

      const allKws = Array.isArray(s.assigned_keywords) && s.assigned_keywords.length > 0 ? s.assigned_keywords : topKws;
      const allKwsHtml = allKws.map((k, kIdx) => `
        <tr>
          <td style="padding:5px 8px; color:var(--text-muted); font-size:0.75rem;">${formatNumber(kIdx + 1)}</td>
          <td style="padding:5px 8px; font-weight:600; font-size:0.82rem; color:var(--text-main);">${escapeHtml(k.keyword || '')}</td>
          <td style="padding:5px 8px; color:var(--accent-emerald); font-weight:700; font-size:0.82rem;">${formatNumber(k.search_volume || k.volume || 0)}</td>
          <td style="padding:5px 8px; color:var(--text-muted); font-size:0.75rem;">${escapeHtml(k.role || (kIdx === 0 ? 'PRIMARY' : 'SECONDARY'))}</td>
          <td style="padding:5px 8px; color:var(--accent-primary); font-size:0.75rem;">${escapeHtml(k.search_intent || k.intent || 'TRANSACTIONAL')}</td>
        </tr>
      `).join("");

      return `
        <tr id="row-${escapeHtml(sid)}" style="vertical-align: top;">
          <td style="text-align: center; font-weight: 700; width: 45px; color:var(--text-muted);">
            ${formatNumber(idx + 1)}
          </td>
          <td style="width: 210px;">
            <div style="display:flex; align-items:center; gap:6px; margin-bottom:6px; flex-wrap:wrap;">
              <span class="badge-status optimize">${escapeHtml(catLabel)}</span>
              <code style="font-size:0.72rem; color:var(--text-muted);">${escapeHtml(pid)}</code>
              ${menuUrl && menuUrl !== "-" ? `<a href="${escapeHtml(menuUrl)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(_tx("Open live page", "مشاهده صفحه در سایت"))}" class="link-external" style="margin-inline-start:auto; font-size:0.78rem;">${escapeHtml(_tx("Link ↗", "لینک ↗"))}</a>` : ""}
            </div>
            <div class="sel-srv-name" style="font-weight: 700; font-size: 0.94rem; color: var(--text-main); margin-bottom: 6px;">
              ${escapeHtml(srvName)}
            </div>
            <div style="display:flex; align-items:center; gap:6px; font-size:0.76rem;">
              <span style="color:var(--text-muted);">${escapeHtml(_tx("Monthly Vol:", "حجم ماهانه:"))}</span>
              <span class="badge-status active">${formatNumber(vol)}</span>
            </div>
          </td>

          <td style="width: 250px;">
            <div style="background:var(--bg-subtle); border:1px solid var(--border-color); border-radius:6px; padding:6px 9px; margin-bottom:8px; font-size:0.76rem;">
              <div style="margin-bottom:4px; display:flex; justify-content:space-between; align-items:center; gap:4px;">
                <span style="color:var(--text-muted);">${escapeHtml(_tx("1. Variant:", "۱. کلیدواژه فرعی:"))}</span>
                <strong style="color:var(--accent-primary);">${escapeHtml(kw1)}</strong>
                <span class="badge-status active">${formatNumber(kw1_v)}</span>
              </div>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:4px;">
                <span style="color:var(--text-muted);">${escapeHtml(_tx("2. Primary:", "۲. کلمه اصلی:"))}</span>
                <strong class="sel-srv-pkw" style="color:var(--accent-amber); margin:0 4px;">${escapeHtml(kw2 || pkw)}</strong>
                <span style="color:var(--accent-emerald); font-weight:bold; background:var(--accent-success-soft); padding:1px 5px; border-radius:4px; font-size:0.72rem;">${formatNumber(kw2_v)}</span>
              </div>
            </div>
            <div style="display:flex; flex-wrap:wrap; gap:4px; margin-bottom:8px;">
              ${chipsHtml}
            </div>
            <button type="button" class="btn btn-secondary btn-xs" onclick="toggleKwAccordion('${escapeHtml(sid)}')"
                    style="font-size:0.72rem; padding:3px 8px; cursor:pointer;">
              ${escapeHtml(_tx("All Keywords ({cnt}) ▾", "تمام کلمات ({cnt}) ▾", { cnt: formatNumber(kwCount) }))}
            </button>
          </td>

          <!-- 3. SEO Title Input (Editable) -->
          <td style="min-width: 320px; padding: 12px 10px;">
            <div style="position:relative; margin-bottom:5px;">
              <input type="text" id="title-input-${escapeHtml(sid)}" class="title-input form-control" value="${escapeHtml(seoTitle)}"
                     data-sid="${escapeHtml(sid)}" oninput="updateCharCount('${escapeHtml(sid)}')"
                     style="width:100%; background:var(--bg-input); border:1px solid var(--border-color); color:var(--text-main); border-radius:6px; padding-block:8px; padding-inline-start:10px; padding-inline-end:32px; font-size:0.88rem; box-sizing:border-box;">
              <button type="button" onclick="copyInputVal('title-input-${escapeHtml(sid)}', this)" title="${escapeHtml(_tx("Copy SEO Title", "کپی سئو تایتل"))}"
                      style="position:absolute; inset-inline-end:6px; top:7px; background:none; border:none; color:var(--text-muted); cursor:pointer; font-size:0.85rem; padding:2px;">
                📋
              </button>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; flex-wrap:wrap; gap:4px;">
              <span id="title-counter-${escapeHtml(sid)}" style="color:${titleCounterColor}; font-weight:bold;">${escapeHtml(_tx("{len} / 60 chars", "{len} / ۶۰ کاراکتر", { len: formatNumber(titleLen) }))}</span>
              <span style="color:var(--text-dim); max-width:260px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${escapeHtml(_tx("Live title:", "تایتل فعلی در سایت:"))} ${escapeHtml(liveTitle)}">
                ${escapeHtml(_tx("Live:", "فعلی:"))} ${escapeHtml(liveTitle)}
              </span>
            </div>
          </td>

          <!-- 4. H1 Tag & Meta Description Inputs (Editable) -->
          <td style="min-width: 320px; padding: 12px 10px;">
            <div style="font-size:0.75rem; color:var(--text-muted); font-weight:bold; margin-bottom:3px;">${escapeHtml(_tx("Target H1 (35–50 chars):", "تگ H1 اصولی (۳۵-۵۰ کاراکتر):"))}</div>
            <div style="position:relative; margin-bottom:4px;">
              <input type="text" id="h1-input-${escapeHtml(sid)}" class="h1-input form-control" value="${escapeHtml(h1)}"
                     data-sid="${escapeHtml(sid)}" oninput="updateH1CharCount('${escapeHtml(sid)}')"
                     style="width:100%; background:var(--bg-input); border:1px solid var(--border-color); color:var(--text-main); border-radius:6px; padding-block:7px; padding-inline-start:8px; padding-inline-end:32px; font-size:0.84rem; box-sizing:border-box;">
              <button type="button" onclick="copyInputVal('h1-input-${escapeHtml(sid)}', this)" title="${escapeHtml(_tx("Copy H1", "کپی تگ H1"))}"
                      style="position:absolute; inset-inline-end:6px; top:6px; background:none; border:none; color:var(--text-muted); cursor:pointer; font-size:0.85rem; padding:2px;">
                📋
              </button>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; flex-wrap:wrap; gap:4px; margin-bottom:8px;">
              <span id="h1-counter-${escapeHtml(sid)}" style="color:var(--accent-cyan); font-weight:bold;">${escapeHtml(_tx("{len} chars", "{len} کاراکتر", { len: formatNumber(h1Len) }))}</span>
              ${isMissingH1
                ? `<span style="color:var(--accent-rose); font-weight:bold; background:var(--accent-danger-soft); padding:1px 6px; border-radius:4px;">${escapeHtml(_tx("Missing H1 on site", "فاقد تگ H1 در سایت"))}</span>`
                : `<span style="color:var(--text-dim); max-width:180px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${escapeHtml(_tx("Live H1:", "H1 فعلی:"))} ${escapeHtml(liveH1)}">${escapeHtml(_tx("Live:", "فعلی:"))} ${escapeHtml(liveH1)}</span>`}
            </div>

            <!-- Meta Description -->
            <div style="border-top:1px dashed var(--border-color); padding-top:6px;">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:3px; font-size:0.75rem;">
                <span style="color:var(--text-muted); font-weight:bold;">${escapeHtml(_tx("Meta Description:", "توضیحات متا (Meta Description):"))}</span>
                <span id="desc-counter-${escapeHtml(sid)}" style="color:var(--accent-amber); font-weight:bold;">${escapeHtml(_tx("{len} / 155 chars", "{len} / ۱۵۵ کاراکتر", { len: formatNumber(metaDescLen) }))}</span>
              </div>
              <div style="position:relative;">
                <textarea id="desc-input-${escapeHtml(sid)}" class="form-control" rows="2" data-sid="${escapeHtml(sid)}" oninput="updateDescCharCount('${escapeHtml(sid)}')"
                          style="width:100%; background:var(--bg-input); border:1px solid var(--border-color); color:var(--text-secondary); border-radius:6px; padding-block:6px; padding-inline-start:6px; padding-inline-end:28px; font-size:0.78rem; line-height:1.4; resize:vertical; box-sizing:border-box;">${escapeHtml(metaDesc)}</textarea>
                <button type="button" onclick="copyInputVal('desc-input-${escapeHtml(sid)}', this)" title="${escapeHtml(_tx("Copy Meta Description", "کپی متادیسکریپشن"))}"
                        style="position:absolute; inset-inline-end:4px; top:4px; background:none; border:none; color:var(--text-muted); cursor:pointer; font-size:0.8rem; padding:2px;">
                  📋
                </button>
              </div>
            </div>
          </td>

          <!-- 5. Save Action -->
          <td style="width: 85px; text-align: center; vertical-align: middle; padding: 12px 6px;">
            <button type="button" id="btn-save-${escapeHtml(sid)}" class="btn btn-primary btn-sm" onclick="saveSingleTitle('${escapeHtml(sid)}')"
                    style="padding:6px 12px; font-size:0.8rem; border-radius:6px; cursor:pointer; font-weight:bold; margin:auto;">
              ${escapeHtml(_tx("Save", "ذخیره"))}
            </button>
          </td>
        </tr>

        <!-- Accordion Drawer Row for All Keywords -->
        <tr id="accordion-${escapeHtml(sid)}" style="display:none; background:var(--bg-subtle);">
          <td colspan="6" style="padding:14px 20px; border-bottom:2px solid var(--border-color);">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <strong style="color:var(--accent-primary); font-size:0.88rem;">${escapeHtml(_tx("Full Keyword Cluster for: {name} ({cnt})", "بانک کلمات کلیدی کامل برای: {name} (تعداد: {cnt})", { name: srvName, cnt: formatNumber(allKws.length) }))}</strong>
              <button type="button" class="btn btn-secondary btn-xs" onclick="toggleKwAccordion('${escapeHtml(sid)}')" style="font-size:0.75rem; cursor:pointer;">${escapeHtml(_tx("Close ✕", "بستن ✕"))}</button>
            </div>
            <div style="max-height:220px; overflow-y:auto; border:1px solid var(--border-color); border-radius:8px;">
              <table style="width:100%; border-collapse:collapse; font-size:0.8rem; text-align:start;">
                <thead>
                  <tr style="background:var(--bg-card); color:var(--text-muted); position:sticky; top:0;">
                    <th style="padding:6px 8px; width:40px;">#</th>
                    <th style="padding:6px 8px;">${escapeHtml(_tx("Keyword", "کلمه کلیدی"))}</th>
                    <th style="padding:6px 8px; width:100px;">${escapeHtml(_tx("Volume", "سرچ والیوم"))}</th>
                    <th style="padding:6px 8px; width:90px;">${escapeHtml(_tx("Role", "نقش (Role)"))}</th>
                    <th style="padding:6px 8px; width:120px;">${escapeHtml(_tx("Intent", "نیت کاربر"))}</th>
                  </tr>
                </thead>
                <tbody>
                  ${allKwsHtml}
                </tbody>
              </table>
            </div>
          </td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    console.error("Error loading selected services:", err);
  }
}

function updateCharCount(sid) {
  const input = document.getElementById(`title-input-${sid}`);
  const counter = document.getElementById(`title-counter-${sid}`);
  if (!input || !counter) return;
  const len = input.value.length;
  counter.textContent = _tx("{len} / 60 chars", "{len} / ۶۰ کاراکتر", { len: formatNumber(len) });
  if (len > 65) counter.style.color = "#ef4444";
  else if (len > 60) counter.style.color = "#f59e0b";
  else if (len >= 40) counter.style.color = "#10b981";
  else counter.style.color = "#94a3b8";
}

function updateH1CharCount(sid) {
  const input = document.getElementById(`h1-input-${sid}`);
  const counter = document.getElementById(`h1-counter-${sid}`);
  if (!input || !counter) return;
  counter.textContent = _tx("{len} chars", "{len} کاراکتر", { len: formatNumber(input.value.length) });
}

function updateDescCharCount(sid) {
  const input = document.getElementById(`desc-input-${sid}`);
  const counter = document.getElementById(`desc-counter-${sid}`);
  if (!input || !counter) return;
  const len = input.value.length;
  counter.textContent = _tx("{len} / 155 chars", "{len} / ۱۵۵ کاراکتر", { len: formatNumber(len) });
  if (len > 160) counter.style.color = "#ef4444";
  else if (len >= 135) counter.style.color = "#10b981";
  else counter.style.color = "#fbbf24";
}

function copyInputVal(inputId, btnEl) {
  const input = document.getElementById(inputId);
  if (!input) return;
  navigator.clipboard.writeText(input.value).then(() => {
    const orig = btnEl.innerHTML;
    btnEl.innerHTML = "✓";
    btnEl.style.color = "#10b981";
    setTimeout(() => {
      btnEl.innerHTML = orig;
      btnEl.style.color = "var(--text-muted)";
    }, 1500);
  });
}

function toggleKwAccordion(sid) {
  const row = document.getElementById(`accordion-${sid}`);
  if (row) {
    row.style.display = row.style.display === "none" ? "table-row" : "none";
  }
}

async function saveSingleTitle(sid) {
  const titleInput = document.getElementById(`title-input-${sid}`);
  const h1Input = document.getElementById(`h1-input-${sid}`);
  const descInput = document.getElementById(`desc-input-${sid}`);
  const btn = document.getElementById(`btn-save-${sid}`);
  if (!titleInput || !h1Input) return;

  const payload = {
    items: [{
      service_id: sid,
      seo_title: titleInput.value.trim(),
      h1: h1Input.value.trim(),
      meta_description: descInput ? descInput.value.trim() : ""
    }]
  };

  try {
    if (btn) { btn.disabled = true; btn.textContent = _tx("Saving...", "در حال ذخیره..."); }
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/selected-services/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.status === "SUCCESS") {
      if (btn) {
        btn.textContent = _tx("Saved ✓", "ذخیره شد ✓");
        btn.style.background = "#10b981";
        btn.style.borderColor = "#059669";
        setTimeout(() => {
          btn.disabled = false;
          btn.textContent = _tx("Save", "ذخیره");
          btn.style.background = "";
          btn.style.borderColor = "";
        }, 2000);
      }
      showSaveToast(data.message || _tx("Changes saved successfully.", "تغییرات با موفقیت ذخیره شد."));
    }
  } catch (err) {
    console.error("Save error:", err);
    if (btn) { btn.disabled = false; btn.textContent = _tx("Save failed", "خطا در ذخیره"); }
  }
}

async function saveAllSelectedTitles() {
  const rows = document.querySelectorAll(".title-input");
  const items = [];
  rows.forEach(input => {
    const sid = input.dataset.sid;
    const h1Input = document.getElementById(`h1-input-${sid}`);
    const descInput = document.getElementById(`desc-input-${sid}`);
    if (sid && h1Input) {
      items.push({
        service_id: sid,
        seo_title: input.value.trim(),
        h1: h1Input.value.trim(),
        meta_description: descInput ? descInput.value.trim() : ""
      });
    }
  });

  if (items.length === 0) return;

  const saveBtn = document.getElementById("btnBulkSaveTitles");
  try {
    if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = _tx("Saving all...", "در حال ذخیره همه..."); }
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/keywords/selected-services/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items })
    });
    const data = await res.json();
    if (data.status === "SUCCESS") {
      if (saveBtn) {
        saveBtn.textContent = _tx("All saved ✓", "همه ذخیره شدند ✓");
        setTimeout(() => {
          saveBtn.disabled = false;
          saveBtn.textContent = _tx("Save All Changes", "ذخیره همه تغییرات");
        }, 2500);
      }
      showSaveToast(data.message || _tx("Saved changes for {count} pages.", "تغییرات {count} صفحه با موفقیت ذخیره شد.", { count: formatNumber(items.length) }));
    }
  } catch (err) {
    console.error("Bulk save error:", err);
    if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = _tx("Save failed", "خطا در ذخیره"); }
  }
}

function copyAllTitlesAndH1() {
  const rows = document.querySelectorAll(".title-input");
  let tsv = _tx("Row\tPage\tPrimary Keyword\tSEO Title\tH1 Tag\n", "ردیف\tنام صفحه\tکلمه اصلی\tسئو تایتل (SEO Title)\tتگ H1 (H1 Tag)\n");
  let count = 0;
  rows.forEach((input, i) => {
    const sid = input.dataset.sid;
    const h1Input = document.getElementById(`h1-input-${sid}`);
    const rowEl = document.getElementById(`row-${sid}`);
    const srvName = rowEl ? rowEl.querySelector(".sel-srv-name")?.textContent.trim() || "" : "";
    const pkw = rowEl ? rowEl.querySelector(".sel-srv-pkw")?.textContent.trim() || "" : "";
    if (sid && h1Input) {
      tsv += `${i + 1}\t${srvName}\t${pkw}\t${input.value.trim()}\t${h1Input.value.trim()}\n`;
      count++;
    }
  });

  navigator.clipboard.writeText(tsv).then(() => {
    showSaveToast(_tx(
      "Copied SEO Titles & H1 tags for {count} pages (ready for Excel/Sheets).",
      "اطلاعات سئو تایتل و H1 تمامی {count} صفحه در کلیپ‌بورد کپی شد.",
      { count: formatNumber(count) }
    ));
  });
}

function showSaveToast(text) {
  const toast = document.getElementById("saveToastNotice");
  const toastText = document.getElementById("saveToastNoticeText");
  if (toast && toastText) {
    toastText.textContent = text;
    toast.style.display = "flex";
    setTimeout(() => {
      toast.style.display = "none";
    }, 4000);
  }
}

// 5. TECHNICAL SEO LOADER & SMART TAG AUDIT EXPLORER
function _tagSvg(name) {
  const map = {
    external: '<svg class="cs-svg cs-svg-xs" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>',
    sync: '<svg class="cs-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>',
    check: '<svg class="cs-svg cs-svg-xs" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>',
  };
  return map[name] || "";
}

function getFilteredTagUrls() {
  const payload = State.tagUrlsCache[State.activeTenant] || { tags: [] };
  const query = (document.getElementById("tagUrlsSearchInput")?.value || "").trim().toLowerCase();
  const actionFilter = document.getElementById("tagUrlsActionFilter")?.value || "active_only";
  const typeFilter = document.getElementById("tagUrlsTypeFilter")?.value || "all";
  const sortMode = document.getElementById("tagUrlsSortSelect")?.value || "pending_first";

  let items = (payload.tags || []).filter(item => {
    const state = item.live_removal_status || "";
    const code = Number(item.live_status_code || 0);
    const isAlreadyDeleted = (state === "DELETED_SUCCESS" || (item.recommended_action === "REMOVE_410" && (code === 404 || code === 410)));
    const isRedirected301 = (state === "REDIRECTED_301" || (item.recommended_action === "301_REDIRECT" && (code === 301 || code === 308)));
    const isUrgentRedirect = (state === "DELETED_NEEDS_301" || (item.recommended_action === "301_REDIRECT" && (code === 404 || code === 410)));
    const isRecent3m = item.activity_tier_3m === "ACTIVE_RECENT_3M" || (item.gsc_impressions_3m || 0) > 0 || (item.gsc_clicks_3m || 0) > 0;

    if (actionFilter === "active_only") {
      if (isAlreadyDeleted) return false;
    } else if (actionFilter === "recent_3m") {
      if (!isRecent3m) return false;
    } else if (actionFilter === "pending_delete") {
      if (state !== "STILL_EXISTS_NEEDS_DELETE") return false;
    } else if (actionFilter === "deleted_success") {
      if (!isAlreadyDeleted) return false;
    } else if (actionFilter === "301_REDIRECT") {
      if (item.recommended_action !== "301_REDIRECT") return false;
    } else if (actionFilter === "urgent_redirect") {
      if (!isUrgentRedirect) return false;
    } else if (actionFilter === "redirected_301") {
      if (!isRedirected301) return false;
    } else if (actionFilter === "indexed") {
      if (!item.is_indexed) return false;
    }

    if (typeFilter === "base" && item.is_paginated) return false;
    if (typeFilter === "paginated" && !item.is_paginated) return false;

    if (query) {
      const hay = `${item.url} ${item.slug} ${item.clean_slug || ""} ${item.title || ""} ${item.target_url || ""} ${item.target_title || ""} ${item.top_queries || ""} ${item.top_queries_3m || ""} ${item.match_rationale || ""} ${item.redirect_condition_rule || ""}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  if (sortMode === "pending_first") {
    items = [...items].sort((a, b) => {
      const rank = x => {
        if (x.live_removal_status === "STILL_EXISTS_NEEDS_DELETE") return 0;
        if (x.live_removal_status === "DELETED_NEEDS_301" || (x.recommended_action === "301_REDIRECT" && x.live_status_code === 404)) return 1;
        if (x.recommended_action === "301_REDIRECT" && x.live_removal_status !== "REDIRECTED_301") return 2;
        if (x.live_removal_status === "REDIRECTED_301") return 3;
        return 4;
      };
      return (rank(a) - rank(b)) || ((b.gsc_impressions_3m || 0) - (a.gsc_impressions_3m || 0)) || ((b.gsc_impressions || 0) - (a.gsc_impressions || 0)) || a.url.localeCompare(b.url, _locale());
    });
  } else if (sortMode === "recent_3m_desc") {
    items = [...items].sort((a, b) => ((b.gsc_impressions_3m || 0) - (a.gsc_impressions_3m || 0)) || ((b.gsc_clicks_3m || 0) - (a.gsc_clicks_3m || 0)) || ((b.gsc_impressions || 0) - (a.gsc_impressions || 0)));
  } else if (sortMode === "equity_desc") {
    items = [...items].sort((a, b) => ((b.gsc_impressions || 0) - (a.gsc_impressions || 0)) || ((b.gsc_clicks || 0) - (a.gsc_clicks || 0)) || ((b.inlinks || 0) - (a.inlinks || 0)));
  } else if (sortMode === "clicks_desc") {
    items = [...items].sort((a, b) => ((b.gsc_clicks || 0) - (a.gsc_clicks || 0)) || ((b.gsc_impressions || 0) - (a.gsc_impressions || 0)) || ((b.inlinks || 0) - (a.inlinks || 0)));
  } else if (sortMode === "inlinks_desc") {
    items = [...items].sort((a, b) => ((b.inlinks || 0) - (a.inlinks || 0)) || a.url.localeCompare(b.url, _locale()));
  } else if (sortMode === "alpha_asc") {
    items = [...items].sort((a, b) => (a.clean_slug || a.slug).localeCompare(b.clean_slug || b.slug, _locale()));
  }
  return items;
}

function renderTechTagUrls() {
  const payload = State.tagUrlsCache[State.activeTenant];
  const summaryEl = document.getElementById("tagUrlsSummaryText");
  const verifiedEl = document.getElementById("tagsLastVerifiedText");
  const statsGrid = document.getElementById("tagStatsSummaryGrid");
  const tbody = document.getElementById("techTagUrlsTableBody");
  if (!tbody) return;

  if (!payload || !payload.tags || payload.tags.length === 0) {
    if (summaryEl) summaryEl.textContent = _tx("No /tag/ URLs recorded in crawl data.", "هیچ آدرس /tag/ در داده‌های خزش ثبت نشده است.");
    tbody.innerHTML = `<tr><td colspan="8" class="cs-empty-cell">${escapeHtml(_tx("No /tag/ URLs found.", "آدرس /tag/ یافت نشد."))}</td></tr>`;
    return;
  }

  if (verifiedEl) {
    const rawTs = payload.last_verified_at_utc;
    let timeText = _tx("Not live-checked yet", "بدون بررسی زنده");
    if (rawTs) {
      timeText = _tx("Last live check: {time}", "آخرین راستی‌آزمایی زنده: {time}", { time: formatDate(rawTs) });
    }
    verifiedEl.className = `cs-pill cs-tone-${payload.last_verified_at_utc ? "success" : "neutral"}`;
    verifiedEl.textContent = payload.auto_synced ? `${timeText} (${_tx("Auto-synced", "همگام‌سازی خودکار")})` : timeText;
  }

  if (statsGrid) {
    const redirectItems = payload.tags.filter(t => t.recommended_action === "301_REDIRECT");
    const redirectCount = redirectItems.length;
    const deletedCount = payload.deleted_tags_count ?? payload.tags.filter(t => t.live_removal_status === "DELETED_SUCCESS" || (t.recommended_action === "REMOVE_410" && t.live_status_code === 404)).length;
    const pendingDeleteCount = payload.pending_delete_count ?? payload.tags.filter(t => t.live_removal_status === "STILL_EXISTS_NEEDS_DELETE").length;
    const urgentRedirectCount = payload.deleted_needs_301_count ?? redirectItems.filter(t => Number(t.live_status_code) === 404 || t.live_removal_status === "DELETED_NEEDS_301").length;
    const redirected301Count = payload.redirected_301_count ?? redirectItems.filter(t => t.live_removal_status === "REDIRECTED_301" || Number(t.live_status_code) === 301).length;

    const urgentBtn = document.getElementById("btnCopyUrgentRedirect");
    const pendingBtn = document.getElementById("btnCopyPendingDelete");
    const htaccessBtn = document.getElementById("btnCopyHtaccessRules");
    if (urgentBtn) {
      urgentBtn.textContent = urgentRedirectCount > 0
        ? _tx("Copy {cnt} Urgent 301s (404)", "کپی {cnt} ریدایرکت فوری (۴۰۴)", { cnt: formatNumber(urgentRedirectCount) })
        : _tx("0 Urgent 404s", "بدون ۴۰۴ فوری");
    }
    if (pendingBtn) {
      pendingBtn.textContent = pendingDeleteCount > 0
        ? _tx("Copy {cnt} Pending Tags", "کپی {cnt} تگ باقی‌مانده", { cnt: formatNumber(pendingDeleteCount) })
        : _tx("All Pruned (0)", "تگ‌های حذفی پاک شدند (۰)");
    }
    if (htaccessBtn) {
      htaccessBtn.textContent = _tx("Copy {cnt} .htaccess 301 Rules", "کپی {cnt} قانون ۳۰۱ (.htaccess)", { cnt: formatNumber(redirectCount) });
    }

    statsGrid.innerHTML = `
      <div class="stat-card cs-kpi-card emerald">
        <div class="stat-label">${escapeHtml(_tx("Confirmed Deleted Tags (404)", "برچسب‌های حذف‌شده قطعی (۴۰۴)"))}</div>
        <div class="stat-value cs-num">${formatNumber(deletedCount)} <span class="cs-kpi-unit">${escapeHtml(_tx("tags", "برچسب"))}</span></div>
        <div class="stat-desc">${escapeHtml(_tx("Live 404 verified from server (cleanup complete)", "پاسخ زنده ۴۰۴ از سرور تایید شد (پاکسازی کامل است)"))}</div>
      </div>
      <div class="stat-card cs-kpi-card">
        <div class="stat-label">${escapeHtml(_tx("301 Redirect Target Tags", "برچسب‌های هدف ریدایرکت ۳۰۱"))}</div>
        <div class="stat-value cs-num">${formatNumber(redirectCount)} <span class="cs-kpi-unit">${escapeHtml(_tx("tags", "برچسب"))}</span></div>
        <div class="stat-desc cs-num">${escapeHtml(_tx("{active} active 301s · {wait} awaiting redirect", "{active} مورد ۳۰۱ فعال در سرور · {wait} مورد در انتظار اتصال", { active: formatNumber(redirected301Count), wait: formatNumber(redirectCount - redirected301Count) }))}</div>
      </div>
      <div class="stat-card cs-kpi-card ${urgentRedirectCount > 0 ? "amber" : "emerald"}">
        <div class="stat-label">${escapeHtml(_tx("Urgent 301 Required (Live 404)", "نیازمند ثبت ۳۰۱ فوری (۴۰۴ فعلی)"))}</div>
        <div class="stat-value cs-num">${formatNumber(urgentRedirectCount)} <span class="cs-kpi-unit">${escapeHtml(_tx("items", "مورد"))}</span></div>
        <div class="stat-desc">${escapeHtml(urgentRedirectCount > 0 ? _tx("Tags with Google demand currently returning 404", "برچسب دارای تقاضای گوگل که با حذف در ۴۰۴ مانده و باید ۳۰۱ شود") : _tx("All high-equity tags are redirected (301)", "تمام تگ‌های مهم به مقصد خود ریدایرکت ۳۰۱ شده‌اند"))}</div>
      </div>
      <div class="stat-card cs-kpi-card ${pendingDeleteCount > 0 ? "rose" : "emerald"}">
        <div class="stat-label">${escapeHtml(_tx("Remaining to Delete on Origin", "باقی‌مانده برای حذف"))}</div>
        <div class="stat-value cs-num">${formatNumber(pendingDeleteCount)} <span class="cs-kpi-unit">${escapeHtml(_tx("tags", "برچسب"))}</span></div>
        <div class="stat-desc">${escapeHtml(pendingDeleteCount > 0 ? _tx("Low-value tags still returning 200 OK", "برچسب‌های کم‌ارزش که هنوز در سرور ۲۰۰ می‌دهند") : _tx("No prune-target tags remain live", "هیچ برچسب حذفی فعالی روی سایت باقی نمانده است"))}</div>
      </div>
    `;
  }

  const filtered = getFilteredTagUrls();
  if (summaryEl) {
    const filterVal = document.getElementById("tagUrlsActionFilter")?.value;
    if (filterVal === "pending_delete") {
      summaryEl.textContent = _tx("Showing {cnt} tags remaining to delete", "نمایش {cnt} برچسب باقی‌مانده برای حذف", { cnt: formatNumber(filtered.length) });
    } else if (filterVal === "301_REDIRECT") {
      summaryEl.textContent = _tx("Showing {cnt} tags eligible for 301 redirect", "نمایش {cnt} برچسب واجد شرایط ریدایرکت ۳۰۱", { cnt: formatNumber(filtered.length) });
    } else if (filterVal === "active_only") {
      summaryEl.textContent = _tx("Showing {cnt} tags needing redirect or review (pruned low-value tags hidden)", "نمایش {cnt} برچسب نیازمند ریدایرکت یا پیگیری (برچسب‌های حذف‌شده کم‌ارزش پنهان هستند)", { cnt: formatNumber(filtered.length) });
    } else {
      summaryEl.textContent = _tx("Total: {tot} tags | Showing: {cnt}", "مجموع: {tot} برچسب | نمایش فعلی: {cnt} مورد", { tot: formatNumber(payload.total_tags), cnt: formatNumber(filtered.length) });
    }
  }

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="cs-empty-cell">${escapeHtml(_tx("No tags match the selected filter.", "موردی مطابق فیلتر انتخابی پیدا نشد."))}</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map((t, idx) => {
    const safeUrl = escapeHtml(t.url);
    const safeSlug = escapeHtml(t.clean_slug || t.slug);
    const code = Number(t.live_status_code || 0);
    const state = t.live_removal_status || "";
    const isRecent3m = t.activity_tier_3m === "ACTIVE_RECENT_3M" || (t.gsc_impressions_3m || 0) > 0 || (t.gsc_clicks_3m || 0) > 0;

    let liveServerBadge = "";
    if (state === "DELETED_SUCCESS" || (t.recommended_action === "REMOVE_410" && code === 404)) {
      liveServerBadge = `<span class="cs-pill cs-tone-success cs-num">${escapeHtml(_tx("Deleted", "حذف‌شده قطعی"))} (<bdi dir="ltr">404</bdi>)</span>`;
    } else if (state === "STILL_EXISTS_NEEDS_DELETE") {
      liveServerBadge = `<span class="cs-pill cs-tone-danger cs-num">${escapeHtml(_tx("Needs Delete", "باید حذف شود"))} (<bdi dir="ltr">200</bdi>)</span>`;
    } else if (state === "REDIRECTED_301" || (t.recommended_action === "301_REDIRECT" && (code === 301 || code === 308))) {
      liveServerBadge = `<span class="cs-pill cs-tone-success cs-num">${escapeHtml(_tx("Active 301", "ریدایرکت فعال"))} (<bdi dir="ltr">${code || 301}</bdi>)</span>`;
      if (t.redirect_location) {
        liveServerBadge += `<div class="cs-meta-sub tag-redir-loc"><bdi dir="ltr">${escapeHtml(decodeURIComponent(String(t.redirect_location)))}</bdi></div>`;
      }
    } else if (state === "DELETED_NEEDS_301" || (t.recommended_action === "301_REDIRECT" && (code === 404 || code === 410))) {
      liveServerBadge = `<span class="cs-pill cs-tone-warning cs-num">${escapeHtml(_tx("Deleted · Needs 301", "حذف‌شده · نیازمند ۳۰۱ فوری"))} (<bdi dir="ltr">${code || 404}</bdi>)</span>`;
    } else if (state === "WAITING_REDIRECT" || t.recommended_action === "301_REDIRECT") {
      liveServerBadge = `<span class="cs-pill cs-tone-info cs-num">${escapeHtml(_tx("Live · Pending 301", "زنده · منتظر ریدایرکت"))} (<bdi dir="ltr">${code || 200}</bdi>)</span>`;
    } else {
      liveServerBadge = `<span class="cs-pill cs-tone-neutral cs-num">${escapeHtml(_tx("Code", "کد"))} <bdi dir="ltr">${code || "-"}</bdi></span>`;
    }

    let condBadge = "";
    const cleanRuleText = String(t.redirect_condition_rule || "").replace(/[\u{1F300}-\u{1FAFF}\u2600-\u{27BF}]/gu, "").trim();
    if (t.recommended_action === "301_REDIRECT") {
      const tone = isRecent3m ? "warning" : "info";
      const title = isRecent3m ? _tx("Recent 3-Month Demand", "تقاضای زنده ۳ ماه اخیر") : _tx("16-Month Historical Equity", "اعتبار تاریخی (۱۶ ماهه)");
      condBadge = `
        <div class="tag-cond-box cs-tone-${tone}">
          <strong>${escapeHtml(title)}</strong>
          <div class="cs-meta-sub">${escapeHtml(cleanRuleText)}</div>
        </div>
      `;
    } else {
      condBadge = `<div class="tag-cond-box cs-tone-danger">${escapeHtml(_tx("Zero GSC clicks & zero ranking queries", "نویز آماری گوگل: ۰ کلیک و ۰ کوئری رتبه‌دار"))}</div>`;
    }

    let queriesHtml = "";
    if (t.top_queries_3m && t.top_queries_3m !== "-" && t.top_queries_3m !== "nan") {
      const q3mList = t.top_queries_3m.split(" | ");
      queriesHtml += `<div class="tag-q-head cs-tone-warning">${escapeHtml(_tx("Last 3-month queries:", "کوئری‌های ۳ ماه اخیر:"))}</div>`;
      queriesHtml += q3mList.map(q => `<div class="tag-q-item">${escapeHtml(q)}</div>`).join("");
    }
    if (t.top_queries && t.top_queries !== "-" && t.top_queries !== "nan") {
      if (queriesHtml) {
        queriesHtml += `<div class="cs-meta-sub">${escapeHtml(_tx("Other historical queries:", "سایر کوئری‌های تاریخی:"))} ${escapeHtml(t.top_queries.substring(0, 90))}...</div>`;
      } else {
        const qList = t.top_queries.split(" | ");
        queriesHtml = qList.map(q => `<div class="tag-q-item cs-muted-note">${escapeHtml(q)}</div>`).join("");
      }
    }
    if (!queriesHtml) {
      queriesHtml = `<span class="cs-muted-note">${escapeHtml(_tx("No ranking queries", "فاقد کوئری رتبه‌دار"))}</span>`;
    }

    const clicks = t.gsc_clicks || 0;
    const imp = t.gsc_impressions || 0;
    const c3m = t.gsc_clicks_3m || 0;
    const imp3m = t.gsc_impressions_3m || 0;
    const perfHtml = `
      <div class="tag-perf-box cs-num">
        <div class="cs-meta-sub">${escapeHtml(_tx("Last 3m:", "۳ ماه اخیر:"))}</div>
        <strong class="${c3m > 0 ? "cs-text-success" : (imp3m > 0 ? "cs-text-warning" : "cs-muted-note")}">${formatNumber(c3m)} ${escapeHtml(_tx("clicks", "کلیک"))}</strong> | ${formatNumber(imp3m)} ${escapeHtml(_tx("impr.", "نمایش"))}
      </div>
      <div class="cs-meta-sub cs-num">${escapeHtml(_tx("16m:", "۱۶ ماه:"))} ${formatNumber(clicks)} ${escapeHtml(_tx("clicks", "کلیک"))} / ${formatNumber(imp)} ${escapeHtml(_tx("impr.", "نمایش"))}</div>
    `;

    const actionBadge = t.recommended_action === "301_REDIRECT"
      ? `<span class="cs-pill cs-tone-success">${escapeHtml(_tx("301 Redirect", "ریدایرکت ۳۰۱"))}</span>`
      : `<span class="cs-pill cs-tone-danger">${escapeHtml(_tx("410 Gone", "حذف ۴۱۰"))}</span>`;

    let targetHtml = "";
    if (t.recommended_action === "301_REDIRECT" && t.target_url) {
      const safeTarget = escapeHtml(t.target_url);
      const safeTargetTitle = escapeHtml(t.target_title || "-");
      targetHtml = `
        <a href="${safeTarget}" target="_blank" rel="noopener noreferrer" class="cs-table-link">
          <bdi dir="ltr">${safeTarget}</bdi> ${_tagSvg("external")}
        </a>
        <div class="cs-meta-sub">${safeTargetTitle}</div>
      `;
    } else {
      targetHtml = `<span class="cs-text-danger">${escapeHtml(_tx("Permanent removal (no redirect)", "حذف قطعی بدون ریدایرکت"))}</span>`;
    }

    return `
      <tr>
        <td class="cs-num" style="text-align:center;">${formatNumber(idx + 1)}</td>
        <td class="cs-url-cell">
          <a href="${safeUrl}" target="_blank" rel="noopener noreferrer" class="cs-table-link">
            <bdi dir="ltr">${safeUrl}</bdi> ${_tagSvg("external")}
          </a>
          <div class="cs-meta-sub cs-num">${escapeHtml(_tx("Slug:", "اسلاگ:"))} <strong>${safeSlug}</strong> · ${formatNumber(t.inlinks || 0)} ${escapeHtml(_tx("inlinks", "لینک ورودی"))}</div>
        </td>
        <td>${liveServerBadge}</td>
        <td>${condBadge}</td>
        <td>${queriesHtml}</td>
        <td>${perfHtml}</td>
        <td style="text-align:center;">${actionBadge}</td>
        <td>${targetHtml}</td>
      </tr>
    `;
  }).join("");
}

function bindTagUrlsControls() {
  const searchEl = document.getElementById("tagUrlsSearchInput");
  const actionEl = document.getElementById("tagUrlsActionFilter");
  const typeEl = document.getElementById("tagUrlsTypeFilter");
  const sortEl = document.getElementById("tagUrlsSortSelect");
  const copyBtn = document.getElementById("btnCopyTagUrls");
  const pendingBtn = document.getElementById("btnCopyPendingDelete");
  const htaccessBtn = document.getElementById("btnCopyHtaccessRules");
  const csvBtn = document.getElementById("btnExportTagUrlsCsv");
  const urgentBtn = document.getElementById("btnCopyUrgentRedirect");

  if (searchEl && !searchEl.dataset.bound) {
    searchEl.dataset.bound = "true";
    searchEl.addEventListener("input", renderTechTagUrls);
  }
  if (actionEl && !actionEl.dataset.bound) {
    actionEl.dataset.bound = "true";
    actionEl.addEventListener("change", renderTechTagUrls);
  }
  if (typeEl && !typeEl.dataset.bound) {
    typeEl.dataset.bound = "true";
    typeEl.addEventListener("change", renderTechTagUrls);
  }
  if (sortEl && !sortEl.dataset.bound) {
    sortEl.dataset.bound = "true";
    sortEl.addEventListener("change", renderTechTagUrls);
  }

  if (urgentBtn && !urgentBtn.dataset.bound) {
    urgentBtn.dataset.bound = "true";
    urgentBtn.addEventListener("click", async () => {
      const payload = State.tagUrlsCache[State.activeTenant] || { tags: [] };
      const urgentItems = (payload.tags || []).filter(t => t.recommended_action === "301_REDIRECT" && t.live_status_code === 404 && t.target_url);
      if (!urgentItems.length) return showToast(_tx("All 301 redirects are already active; no urgent 404s.", "تمام ریدایرکت‌های ۳۰۱ متصل هستند و ریدایرکت فوری وجود ندارد."), "info");

      const rules = urgentItems.map(t => {
        try {
          const path = decodeURIComponent(new URL(t.url).pathname).replace(/^\/|\/$/g, "");
          return `RewriteRule ^${path}/?$ ${t.target_url} [R=301,L]`;
        } catch {
          return `# ${t.url} -> ${t.target_url}`;
        }
      }).join("\n");

      try {
        await navigator.clipboard.writeText(rules);
        showToast(_tx("Copied urgent 301 rules for {cnt} tags.", "دستورات ریدایرکت فوری برای {cnt} برچسب کپی شد.", { cnt: formatNumber(urgentItems.length) }));
      } catch {
        showToast(_tx("Clipboard access unavailable.", "امکان دسترسی به کلیپ‌بورد نیست."), "warning");
      }
    });
  }

  if (pendingBtn && !pendingBtn.dataset.bound) {
    pendingBtn.dataset.bound = "true";
    pendingBtn.addEventListener("click", async () => {
      const payload = State.tagUrlsCache[State.activeTenant] || { tags: [] };
      const pendingItems = (payload.tags || []).filter(t => t.live_removal_status === "STILL_EXISTS_NEEDS_DELETE");
      if (!pendingItems.length) return showToast(_tx("No noisy tags left to delete.", "هیچ برچسب نویزی برای حذف باقی نمانده است."), "info");

      const urls = pendingItems.map(t => `${t.slug} -> ${t.url}`).join("\n");
      try {
        await navigator.clipboard.writeText(urls);
        showToast(_tx("Copied {cnt} pending tag URLs.", "آدرس {cnt} برچسب باقی‌مانده در کلیپ‌بورد کپی شد.", { cnt: formatNumber(pendingItems.length) }));
      } catch {
        showToast(_tx("Clipboard access unavailable.", "امکان دسترسی به کلیپ‌بورد نیست."), "warning");
      }
    });
  }

  if (copyBtn && !copyBtn.dataset.bound) {
    copyBtn.dataset.bound = "true";
    copyBtn.addEventListener("click", async () => {
      const urls = getFilteredTagUrls().map(t => t.url).join("\n");
      if (!urls) return showToast(_tx("No URLs to copy.", "آدرسی برای کپی وجود ندارد."), "warning");
      try {
        await navigator.clipboard.writeText(urls);
        showToast(_tx("Copied {cnt} URLs to clipboard.", "{cnt} آدرس در کلیپ‌بورد کپی شد.", { cnt: formatNumber(getFilteredTagUrls().length) }));
      } catch {
        showToast(_tx("Clipboard access unavailable in this browser.", "امکان دسترسی به کلیپ‌بورد در این مرورگر نیست."), "warning");
      }
    });
  }

  if (htaccessBtn && !htaccessBtn.dataset.bound) {
    htaccessBtn.dataset.bound = "true";
    htaccessBtn.addEventListener("click", async () => {
      const items = (State.tagUrlsCache[State.activeTenant]?.tags || []).filter(t => t.recommended_action === "301_REDIRECT" && t.target_url);
      if (!items.length) return showToast(_tx("No 301 redirects to export.", "هیچ ریدایرکت ۳۰۱ وجود ندارد."), "warning");

      const rules = items.map(t => {
        try {
          const path = decodeURIComponent(new URL(t.url).pathname).replace(/^\/|\/$/g, "");
          return `RewriteRule ^${path}/?$ ${t.target_url} [R=301,L]`;
        } catch {
          return `# ${t.url} -> ${t.target_url}`;
        }
      }).join("\n");

      try {
        await navigator.clipboard.writeText(rules);
        showToast(_tx("Copied .htaccess 301 rules for {cnt} tags.", "دستورات ریدایرکت ۳۰۱ برای {cnt} برچسب واجد شرایط کپی شد.", { cnt: formatNumber(items.length) }));
      } catch {
        showToast(_tx("Clipboard access unavailable in this browser.", "امکان دسترسی به کلیپ‌بورد در این مرورگر نیست."), "warning");
      }
    });
  }

  if (csvBtn && !csvBtn.dataset.bound) {
    csvBtn.dataset.bound = "true";
    csvBtn.addEventListener("click", () => {
      const items = getFilteredTagUrls();
      if (!items.length) return showToast(_tx("No data to download.", "داده‌ای برای دانلود وجود ندارد."), "warning");
      const header = [
        _tx("Row", "ردیف"),
        _tx("Tag URL", "آدرس تگ (URL)"),
        _tx("Slug", "اسلاگ"),
        _tx("Type", "نوع"),
        _tx("Live Server Status", "وضعیت زنده سرور"),
        _tx("HTTP Code", "کد وضعیت زنده"),
        _tx("Google Index Status", "وضعیت ایندکس گوگل"),
        _tx("Coverage", "وضعیت پوشش (Coverage)"),
        _tx("GSC Clicks", "کلیک سرچ کنسول"),
        _tx("GSC Impressions", "ایمپرشن سرچ کنسول"),
        _tx("Query Count", "تعداد کوئری‌ها"),
        _tx("Top Queries", "برترین کوئری‌ها"),
        _tx("Recommended Action", "تصمیم نهایی (Action)"),
        _tx("Target URL", "صفحه مقصد پیشنهادی"),
        _tx("Target Title", "عنوان صفحه مقصد"),
        _tx("Rationale", "منطق انتخاب و تحلیل")
      ];
      const csvRows = [header.join(",")].concat(
        items.map((t, i) => [
          i + 1,
          `"${String(t.url).replace(/"/g, '""')}"`,
          `"${String(t.clean_slug || t.slug).replace(/"/g, '""')}"`,
          t.is_paginated ? "paginated" : "base",
          `"${String(t.live_removal_status || "").replace(/"/g, '""')}"`,
          t.live_status_code || "",
          t.is_indexed ? "INDEXED" : "NOT_INDEXED",
          `"${String(t.coverage_state || "").replace(/"/g, '""')}"`,
          t.gsc_clicks || 0,
          t.gsc_impressions || 0,
          t.gsc_query_count || 0,
          `"${String(t.top_queries || "").replace(/"/g, '""')}"`,
          t.recommended_action || "",
          `"${String(t.target_url || "").replace(/"/g, '""')}"`,
          `"${String(t.target_title || "").replace(/"/g, '""')}"`,
          `"${String(t.match_rationale || "").replace(/"/g, '""')}"`
        ].join(","))
      );
      const blob = new Blob(["\uFEFF" + csvRows.join("\n")], { type: "text/csv;charset=utf-8;" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${State.activeTenant}_tag_live_status_plan.csv`;
      a.click();
      URL.revokeObjectURL(a.href);
    });
  }
}

async function loadTechTagUrls() {
  if (!State.activeTenant) return;
  const tbody = document.getElementById("techTagUrlsTableBody");
  const summaryEl = document.getElementById("tagUrlsSummaryText");
  try {
    const resTags = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/technical/tags`, { cache: "no-store" });
    if (!resTags.ok) throw new Error(`HTTP ${resTags.status}`);
    const tagsData = await resTags.json();
    State.tagUrlsCache[State.activeTenant] = tagsData;
    bindTagUrlsControls();
    const syncBtn = document.getElementById("btnSyncTagsLive");
    if (syncBtn && !syncBtn.dataset.bound) {
      syncBtn.dataset.bound = "true";
      syncBtn.addEventListener("click", async () => {
        syncBtn.disabled = true;
        const origHtml = syncBtn.innerHTML;
        syncBtn.innerHTML = `${_tagSvg("sync")} <span>${escapeHtml(_tx("Checking live...", "در حال بررسی زنده..."))}</span>`;
        try {
          const r = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/technical/tags/sync?force=true`, { method: "POST" });
          const d = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
          const chg = d.sync_result?.changed_count ?? 0;
          showToast(_tx("Checked {cnt} tags live ({chg} status changes).", "وضعیت {cnt} برچسب از سرور زنده بررسی شد ({chg} تغییر وضعیت).", { cnt: formatNumber(d.sync_result?.checked_count || 0), chg: formatNumber(chg) }), "success");
          await loadTechTagUrls();
          if (window.CrawlStudio?.refreshFreshness) window.CrawlStudio.refreshFreshness();
        } catch (err) {
          showToast(_tx("Live tag sync error: {msg}", "خطا در بروزرسانی زنده تگ‌ها: {msg}", { msg: err.message }), "error");
        } finally {
          syncBtn.disabled = false;
          syncBtn.innerHTML = origHtml;
        }
      });
    }
    renderTechTagUrls();
  } catch (err) {
    console.error("Error loading tag URLs:", err);
    if (summaryEl) summaryEl.textContent = _tx("Failed to fetch /tag/ URLs list.", "خطا در دریافت لیست آدرس‌های /tag/.");
    if (tbody) tbody.innerHTML = `<tr><td colspan="8" class="cs-empty-cell cs-text-danger">${escapeHtml(_tx("Error loading /tag/ URLs: {msg}", "خطا در بارگذاری آدرس‌های /tag/: {msg}", { msg: err.message }))}</td></tr>`;
  }
}
window.loadTechTagUrls = loadTechTagUrls;

async function loadTechnical() {
  if (window.CrawlStudio && typeof window.CrawlStudio.load === "function") {
    return window.CrawlStudio.load();
  }
}

// 6. COMPETITORS LOADER
async function loadCompetitors() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/competitors`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tbody = document.getElementById("competitorsTableBody");
    if (!tbody) return;
    const comps = data.competitors || [];

    if (comps.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted);">${escapeHtml(_tx("No competitors recorded for this project.", "اطلاعات رقبایی ثبت نشده است."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = comps.map(c => `
      <tr>
        <td><strong>${escapeHtml(c.competitor_name)}</strong></td>
        <td><a href="https://${escapeHtml(c.domain)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent-blue); text-decoration:none;"><bdi dir="ltr">${escapeHtml(c.domain)}</bdi></a></td>
        <td><span class="badge-intent">${escapeHtml(c.type)}</span></td>
        <td>${escapeHtml(c.geographic_scope || _tx("National", "سراسری"))}</td>
        <td style="font-size:0.8rem; color:var(--text-muted);">${escapeHtml(c.content_strengths || "-")}</td>
        <td style="font-size:0.8rem; color:var(--accent-rose);">${escapeHtml(c.content_gaps || "-")}</td>
        <td style="font-size:0.8rem; color:var(--accent-emerald); font-weight:600;">${escapeHtml(c.opportunity || "-")}</td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Error loading competitors:", err);
  }
}

async function runBM25Analysis() {
  if (!State.activeTenant) return;
  const kw = document.getElementById("bm25KeywordInput").value.trim();
  if (!kw) {
    showToast(_tx("Please enter a target keyword.", "لطفاً عبارت کلیدی مورد نظر را وارد کنید."), "error");
    return;
  }

  const container = document.getElementById("bm25ResultsContainer");
  container.style.display = "block";
  container.innerHTML = `<p style="color:var(--text-muted);">${escapeHtml(_tx("Crawling top competitor pages with Trafilatura and extracting BM25s terms...", "در حال خزش صفحات رقبای اول با Trafilatura و استخراج واژگان BM25s..."))}</p>`;

  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/competitors/analyze-keyword`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ keyword: kw })
    });
    const data = await res.json();
    if (data.status !== "SUCCESS") {
      container.innerHTML = `<p style="color:var(--accent-rose);">${escapeHtml(_tx("Failed to generate competitor brief.", "خطا در تولید بریف رقبایی."))}</p>`;
      return;
    }

    const b = data.brief || {};
    const terms = b.bm25_required_terms || b.required_key_phrases_30 || [];
    const headings = b.competitor_headings_analyzed || b.recommended_h2_sections || [];

    container.innerHTML = `
      <div style="background:var(--bg-subtle); border:1px solid var(--border-color); border-radius:8px; padding:16px;">
        <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border-color); padding-bottom:10px;">
          <div>
            <strong style="font-size:1.05rem; color:var(--text-main);">${escapeHtml(_tx("Competitor Brief for:", "بریف تحلیلی برای:"))} ${escapeHtml(b.target_keyword)}</strong>
            <div style="font-size:0.75rem; color:var(--text-muted); margin-top:2px;">${escapeHtml(_tx("Intent:", "قصد:"))} ${escapeHtml(b.search_intent)} | ${escapeHtml(_tx("Suggested word count:", "طول کلمات پیشنهادی:"))} ${escapeHtml(b.recommended_word_count || _tx("1,500 – 2,500 words", "۱۵۰۰ - ۲۵۰۰ کلمه"))}</div>
          </div>
          <div>${getProvenanceHtml(b.data_provenance)}</div>
        </div>

        <div style="margin-top:14px;">
          <h4 style="font-size:0.9rem; color:var(--accent-primary); margin-bottom:8px;">${escapeHtml(_tx("Required Topical Entities & Phrases (BM25s):", "۳۰ عبارت و انتیتی اجباری محتوا (BM25s Required Entities):"))}</h4>
          <div style="display:flex; flex-wrap:wrap; gap:6px;">
            ${terms.length > 0 
              ? terms.map(t => `<span style="background:var(--accent-primary-soft); color:var(--accent-primary); padding:3px 8px; border-radius:4px; font-size:0.75rem;">${escapeHtml(t)}</span>`).join("")
              : `<span style="color:var(--text-muted); font-size:0.8rem;">${escapeHtml(_tx("No terms extracted.", "عبارتی استخراج نشد."))}</span>`
            }
          </div>
        </div>

        <div style="margin-top:14px;">
          <h4 style="font-size:0.9rem; color:var(--accent-emerald); margin-bottom:8px;">${escapeHtml(_tx("Headings Extracted from Top 10 Competitors (H2/H3):", "هدینگ‌های استخراج‌شده از ۱۰ رقیب اول (H2/H3):"))}</h4>
          <ul style="padding-inline-start:20px; font-size:0.82rem; color:var(--text-main);">
            ${headings.length > 0 
              ? headings.slice(0, 10).map(h => `<li style="margin-bottom:4px;">${escapeHtml(h)}</li>`).join("")
              : `<li style="color:var(--text-muted);">${escapeHtml(_tx("No headings extracted.", "هدینگی یافت نشد."))}</li>`
            }
          </ul>
        </div>
      </div>
    `;

    showToast(_tx("Competitor brief generated successfully.", "بریف محتوایی با موفقیت تولید و تحلیل شد."));
  } catch (err) {
    container.innerHTML = `<p style="color:var(--accent-rose);">${escapeHtml(_tx("Network error connecting to server.", "خطای شبکه در ارتباط با سرور."))}</p>`;
  }
}

// 7. WORKFLOWS LOADER
async function loadWorkflows() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/workflows`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const dagContainer = document.getElementById("workflowsDagContainer");
    const stages = data.dag_stages || [];

    if (dagContainer) {
      dagContainer.innerHTML = stages.map(s => `
        <div style="display:flex; align-items:center; justify-content:space-between; background:var(--bg-subtle); padding:14px 18px; border-radius:8px; border:1px solid var(--border-color);">
          <div style="display:flex; align-items:center; gap:16px;">
            <div style="width:36px; height:36px; border-radius:50%; background:${s.status === "COMPLETED" ? "var(--accent-emerald)" : "var(--border-color)"}; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:800; font-size:0.85rem;">
              ${s.status === "COMPLETED" ? "✓" : escapeHtml(s.stage_id.replace("WF-", ""))}
            </div>
            <div>
              <strong style="color:var(--text-main); font-size:0.95rem;">${escapeHtml(s.stage_id)}: ${escapeHtml(s.name)}</strong>
              <div style="font-size:0.78rem; color:var(--text-muted); margin-top:2px;">${escapeHtml(s.description)}</div>
            </div>
          </div>
          <div style="display:flex; align-items:center; gap:12px;">
            ${getBadgeHtml(s.status)}
            <button class="btn btn-secondary btn-sm" onclick="retryStage('${escapeHtml(s.stage_id)}')">${escapeHtml(_tx("Re-run", "اجرای مجدد (Re-run)"))}</button>
          </div>
        </div>
      `).join("");
    }

    const tbody = document.getElementById("workflowsRunsTableBody");
    const runs = data.recent_runs || [];
    if (!tbody) return;

    if (runs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">${escapeHtml(_tx("No workflow runs recorded yet.", "تاریخچه اجرایی ثبت نشده است."))}</td></tr>`;
      return;
    }

    tbody.innerHTML = runs.map(r => `
      <tr>
        <td><code>${escapeHtml(r.run_id)}</code></td>
        <td>${getBadgeHtml(r.status)}</td>
        <td>${formatNumber(r.summary?.total_tasks || 0)}</td>
        <td>${formatNumber(r.summary?.executed || 0)}</td>
        <td>${formatNumber(r.summary?.resumed_from_checkpoint || 0)}</td>
        <td>${formatDate(r.created_at)}</td>
      </tr>
    `).join("");

  } catch (err) {
    console.error("Error loading workflows:", err);
  }
}

window.retryStage = async function(stageId) {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/workflows/retry-stage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage_id: stageId })
    });
    const data = await res.json();
    if (res.ok) {
      showToast(data.message || _tx("Stage {id} queued for re-run.", "مرحله {id} در صف اجرای مجدد قرار گرفت.", { id: stageId }));
      loadWorkflows();
    } else {
      showToast(_tx("Failed to request stage re-run.", "خطا در درخواست اجرای مجدد."), "error");
    }
  } catch (err) {
    showToast(_tx("Network error.", "خطای شبکه."), "error");
  }
};

// 8. REPORTS LOADER
async function loadReports() {
  if (!State.activeTenant) {
    State.reportsCache = [];
    renderReportsTable();
    return;
  }
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;
    State.reportsCache = data.reports || [];
    renderReportsTable();
  } catch (err) {
    console.error("Error loading reports:", err);
  }
}

function renderReportsTable() {
  const tbody = document.getElementById("reportsTableBody");
  if (!tbody) return;

  // Toggle featured monthly report panel only if monthly report exists for the active project
  const monthlyPanel = document.getElementById("monthlyReportPanel");
  const btnMonthlyHtml = document.getElementById("btnDownloadMonthlyHtml");
  const btnMonthlyMd = document.getElementById("btnDownloadMonthlyMd");
  const hasMonthlyHtml = (State.reportsCache || []).some(r => r.filename === "monthly_seo_report.html");
  const hasMonthlyMd = (State.reportsCache || []).some(r => r.filename === "monthly_seo_report.md");
  if (monthlyPanel) {
    monthlyPanel.style.display = (hasMonthlyHtml || hasMonthlyMd) ? "block" : "none";
  }
  if (btnMonthlyHtml && State.activeTenant) {
    btnMonthlyHtml.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=monthly_seo_report.html`;
    btnMonthlyHtml.style.display = hasMonthlyHtml ? "inline-flex" : "none";
  }
  if (btnMonthlyMd && State.activeTenant) {
    btnMonthlyMd.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=monthly_seo_report.md`;
    btnMonthlyMd.style.display = hasMonthlyMd ? "inline-flex" : "none";
  }

  const f = (State.activeReportFilter || "ALL").toUpperCase();
  const reports = (State.reportsCache || []).filter(r => {
    const ext = (r.extension || "").toLowerCase();
    if (f === "XLSX") return ext === ".xlsx";
    if (f === "MD") return ext === ".md" || ext === ".html";
    if (f === "CSV") return ext === ".csv";
    return true;
  });

  if (reports.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; padding:24px; color:var(--text-muted);">${escapeHtml(_tx("No report files match this filter.", "فایلی با این فیلتر یافت نشد."))}</td></tr>`;
    return;
  }

  tbody.innerHTML = reports.map(r => {
    const isMonthly = r.filename.toLowerCase().includes("monthly");
    const isHtml = r.extension === ".html";
    const isPreviewable = [".md", ".txt", ".json", ".csv"].includes((r.extension || "").toLowerCase());
    const downloadUrl = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=${encodeURIComponent(r.filename)}`;
    const badge = isMonthly ? `<span class="badge-status active" style="margin-inline-start:6px;">${escapeHtml(_tx("Monthly Report", "گزارش ماهانه"))}</span>` : "";

    return `
      <tr>
        <td><strong><bdi dir="ltr">${escapeHtml(r.filename)}</bdi></strong>${badge}</td>
        <td><code>${escapeHtml(r.extension)}</code></td>
        <td>${formatNumber(Math.max(1, Math.round(r.size_bytes / 1024)))} KB</td>
        <td>${formatDate(r.modified_at)}</td>
        <td>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            ${isPreviewable ? `<button type="button" class="btn btn-secondary btn-xs" onclick="viewReport('${escapeHtml(r.filename)}')">${escapeHtml(_tx("View", "مشاهده"))}</button>` : ""}
            <a class="btn btn-primary btn-xs" href="${downloadUrl}" download>${escapeHtml(_tx("Download", "دانلود"))}</a>
            ${isHtml ? `<a class="btn btn-secondary btn-xs" href="${downloadUrl}" target="_blank" rel="noopener noreferrer">${escapeHtml(_tx("Open", "باز کردن"))}</a>` : ""}
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

window.viewReport = async function(filename) {
  openModal("reportViewerModal");
  document.getElementById("reportViewerTitle").textContent = _tx("View Report: {fn}", "مشاهده سند: {fn}", { fn: filename });
  const container = document.getElementById("reportViewerContent");
  container.innerHTML = `<p style="color:var(--text-muted);">${escapeHtml(_tx("Loading document contents...", "در حال دریافت محتوای سند..."))}</p>`;

  const modalDownloadBtn = document.getElementById("btnDownloadReportModal");
  if (modalDownloadBtn) {
    modalDownloadBtn.href = `/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/download?filename=${encodeURIComponent(filename)}`;
    modalDownloadBtn.setAttribute("download", filename);
  }

  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/reports/view?filename=${encodeURIComponent(filename)}`);
    const data = await res.json();
    if (res.ok) {
      const raw = data.content || "";
      const escaped = raw
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^## (.*$)/gim, '<h2>$1</h2>')
        .replace(/^# (.*$)/gim, '<h1>$1</h1>')
        .replace(/\*\*(.*)\*\*/gim, '<strong>$1</strong>')
        .replace(/\n/gim, '<br>');
      container.innerHTML = `<div style="max-height:600px; overflow-y:auto; line-height:1.8;">${escaped}</div>`;
    } else {
      container.innerHTML = `<p style="color:var(--accent-rose);">${escapeHtml(data.detail || _tx("Failed to read report.", "خطا در خواندن گزارش."))}</p>`;
    }
  } catch (err) {
    container.innerHTML = `<p style="color:var(--accent-rose);">${escapeHtml(_tx("Network error loading document.", "خطای شبکه در دریافت سند."))}</p>`;
  }
};

// 9. APPROVALS LOADER
async function loadAIOperations() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/ai-operations?tenant_slug=${encodeURIComponent(State.activeTenant)}&limit=100`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const sum = data.summary || {};
    const grid = document.getElementById("aiOpsStatsGrid");
    if (grid) {
      grid.innerHTML = `
        <div class="stat-card">
          <div class="stat-label">${_tx("Total Logged Operations & Tools", "کل عملیات و ابزارهای ثبت‌شده")}</div>
          <div class="stat-value">${formatNumber(sum.total_logged_operations)}</div>
          <div class="stat-desc">${_tx("Executed by agent & MCP server", "توسط ایجنت و سرور MCP")}</div>
        </div>
        <div class="stat-card emerald">
          <div class="stat-label">${_tx("Successful Operations (SUCCESS)", "عملیات موفق (SUCCESS)")}</div>
          <div class="stat-value">${formatNumber(sum.successful_operations)}</div>
          <div class="stat-desc">${_tx("Deterministic Python script execution", "اجرای قطعی اسکریپت‌های پایتون")}</div>
        </div>
        <div class="stat-card rose">
          <div class="stat-label">${_tx("Failed / Error Operations", "عملیات ناموفق / خطا")}</div>
          <div class="stat-value">${formatNumber(sum.failed_operations)}</div>
          <div class="stat-desc">${_tx("Requires operator review", "نیازمند بازبینی اپراتور")}</div>
        </div>
        <div class="stat-card cyan">
          <div class="stat-label">${_tx("AI Architecture Principle", "اصل معماری هوش مصنوعی")}</div>
          <div class="stat-value" style="font-size:1.1rem; color:var(--accent-cyan);">Script-First, LLM-Second</div>
          <div class="stat-desc">${_tx("Zero fabricated reasoning or guesswork", "پرهیز کامل از شبیه‌سازی افکار ساختگی")}</div>
        </div>
      `;
    }

    const tbody = document.getElementById("aiOpsTableBody");
    const ops = data.operations || [];

    if (tbody) {
      if (ops.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">${_tx("No events logged for this project.", "رویدادی برای این پروژه ثبت نشده است.")}</td></tr>`;
        return;
      }

      tbody.innerHTML = ops.map(o => `
        <tr>
          <td>${formatDate(o.timestamp)}</td>
          <td><code>${escapeHtml(o.tenant_slug)}</code></td>
          <td><strong style="color:#c084fc;">${escapeHtml(o.actor)}</strong></td>
          <td><strong style="color:#fff;">${escapeHtml(o.action)}</strong></td>
          <td>${getBadgeHtml(o.status)}</td>
          <td>
            <pre dir="ltr" style="background:#0b0f19; padding:4px 8px; border-radius:4px; font-size:0.72rem; max-width:320px; max-height:60px; overflow:auto; color:#93c5fd;">${escapeHtml(JSON.stringify(o.details || {}))}</pre>
          </td>
        </tr>
      `).join("");
    }
  } catch (err) {
    console.error("Error loading AI operations:", err);
  }
}

// 11. LOGS & ACTIVITY LOADER
async function loadLogs() {
  if (!State.activeTenant) return;
  loadCommunications();
  loadChanges();
  loadAuditTrail();
}

async function loadCommunications() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/logs/communications?tenant_slug=${encodeURIComponent(State.activeTenant)}`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tbody = document.getElementById("commsTableBody");
    const comms = data.communications || [];
    if (!tbody) return;

    if (comms.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">${_tx("No meetings or logs recorded for this project.", "هیچ جلسه‌ای برای این پروژه ثبت نشده است.")}</td></tr>`;
      return;
    }

    tbody.innerHTML = comms.map(c => `
      <tr>
        <td>${escapeHtml(c.date || "-")}</td>
        <td><span class="badge-intent">${escapeHtml(c.communication_type)}</span></td>
        <td><strong>${escapeHtml(c.subject)}</strong></td>
        <td style="font-size:0.8rem; color:var(--text-main);">${escapeHtml(c.summary || "-")}</td>
        <td style="font-size:0.8rem; color:var(--accent-emerald); font-weight:600;">${escapeHtml(c.decision || "-")}</td>
        <td><code>${escapeHtml(c.follow_up_task_id || "-")}</code></td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Error loading communications:", err);
  }
}

async function loadChanges() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/logs/changes?tenant_slug=${encodeURIComponent(State.activeTenant)}&limit=50`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tbody = document.getElementById("changesTableBody");
    const changes = data.changes || [];
    if (!tbody) return;

    if (changes.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted);">${_tx("No changes recorded yet.", "تغییری ثبت نشده است.")}</td></tr>`;
      return;
    }

    tbody.innerHTML = changes.map(ch => `
      <tr>
        <td>${formatDate(ch.created_at)}</td>
        <td>${escapeHtml(ch.object_type)}</td>
        <td><code>${escapeHtml(ch.object_id)}</code></td>
        <td>${getBadgeHtml(ch.change_type)}</td>
        <td>${escapeHtml(ch.actor || "OPERATOR")}</td>
        <td style="font-size:0.8rem; color:var(--text-muted);">${escapeHtml(ch.change_summary || "-")}</td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Error loading changes:", err);
  }
}

async function loadAuditTrail() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/logs/audit?tenant_slug=${encodeURIComponent(State.activeTenant)}&limit=50`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const tbody = document.getElementById("auditTableBody");
    const logs = data.logs || [];
    if (!tbody) return;

    if (logs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted);">${_tx("No audit events recorded.", "رویدادی ثبت نشده است.")}</td></tr>`;
      return;
    }

    tbody.innerHTML = logs.map(l => `
      <tr>
        <td>${formatDate(l.timestamp)}</td>
        <td><strong style="color:#60a5fa;">${escapeHtml(l.actor)}</strong></td>
        <td><strong style="color:#fff;">${escapeHtml(l.action)}</strong></td>
        <td>${getBadgeHtml(l.status)}</td>
        <td><code>${escapeHtml(l.tenant_slug)}</code></td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Error loading audit trail:", err);
  }
}

async function submitNewCommunication() {
  if (!State.activeTenant) {
    showToast(_tx("Please select or create a project first.", "لطفاً ابتدا یک پروژه انتخاب یا ایجاد کنید."), "error");
    return;
  }
  const cType = document.getElementById("ncType").value;
  const subject = document.getElementById("ncSubject").value.trim();
  const summary = document.getElementById("ncSummary").value.trim();
  const req = document.getElementById("ncCustomerRequest").value.trim();
  const decision = document.getElementById("ncDecision").value.trim();

  if (!subject || !summary) {
    showToast(_tx("Please enter both subject and summary.", "لطفاً موضوع و خلاصه جلسه را وارد کنید."), "error");
    return;
  }

  try {
    const res = await fetch("/api/v1/logs/communications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant_slug: State.activeTenant,
        communication_type: cType,
        subject,
        summary,
        customer_request: req,
        decision
      })
    });
    if (res.ok) {
      showToast(_tx("Communication log saved.", "جلسه با موفقیت ثبت شد."));
      closeModal("newCommModal");
      loadCommunications();
    } else {
      showToast(_tx("Failed to save communication log.", "خطا در ثبت جلسه."), "error");
    }
  } catch (err) {
    showToast(_tx("Network error.", "خطای شبکه."), "error");
  }
}

// 12. INTEGRATIONS LOADER
async function loadIntegrations() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/integrations?tenant_slug=${encodeURIComponent(State.activeTenant)}`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const ints = data.integrations || {};
    const grid = document.getElementById("integrationsGrid");
    if (grid) {
      grid.innerHTML = `
        <div class="stat-card emerald">
          <div class="stat-label">Google Search Console</div>
          <div class="stat-value" style="font-size:1.2rem; color:var(--accent-emerald);">${escapeHtml(ints.google_search_console?.status || "-")}</div>
          <div class="stat-desc">${_tx("Read-only secure access | No page deletion", "دسترسی امن فقط خواندنی | عدم دسترسی به حذف صفحات")}</div>
        </div>
        <div class="stat-card cyan">
          <div class="stat-label">Google Drive Engine</div>
          <div class="stat-value" style="font-size:1.2rem; color:var(--accent-cyan);">${escapeHtml(ints.google_drive?.status || "-")}</div>
          <div class="stat-desc">${_tx("{n} registered artifacts", "{n} سند ثبت‌شده", { n: formatNumber(ints.google_drive?.details?.registered_artifacts_count || 0) })}</div>
        </div>
        <div class="stat-card amber">
          <div class="stat-label">SiteOne Crawler</div>
          <div class="stat-value" style="font-size:1.2rem; color:#fff;">${ints.siteone_crawler?.installed ? _tx("Installed", "نصب شده") : _tx("Optional (Native Active)", "اختیاری (Native فعال است)")}</div>
          <div class="stat-desc">${_tx("Secondary page crawl & rendering engine", "موتور ثانویه خزش صفحات و رندرینگ")}</div>
        </div>
      `;
    }

    // Quotas Table
    const tbody = document.getElementById("quotasTableBody");
    const provs = ints.quotas?.global_providers || {};
    if (tbody) {
      tbody.innerHTML = Object.entries(provs).map(([name, p]) => `
        <tr>
          <td><strong style="text-transform:uppercase;">${escapeHtml(name)}</strong></td>
          <td>${formatNumber(p.daily_limit)}</td>
          <td>${formatNumber(p.current_usage)}</td>
          <td>${formatNumber(p.remaining_balance)}</td>
          <td><strong style="color:${p.utilization_pct >= 80 ? "var(--accent-rose)" : "var(--accent-emerald)"};">${formatNumber(p.utilization_pct)}${_pctSym()}</strong></td>
          <td>${p.is_near_limit ? `<span class="badge-status critical">${_tx("Quota Warning", "هشدار سهمیه")}</span>` : `<span class="badge-status healthy">${_tx("Allowed", "مجاز")}</span>`}</td>
        </tr>
      `).join("");
    }

  } catch (err) {
    console.error("Error loading integrations:", err);
  }
}

// 13. SYSTEM HEALTH LOADER
async function loadSystemHealth() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/system-health?tenant_slug=${encodeURIComponent(State.activeTenant)}`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    const gDb = data.global_database || {};
    const tDb = data.tenant_database || {};
    const grid = document.getElementById("sysHealthStatsGrid");

    if (grid) {
      grid.innerHTML = `
        <div class="stat-card emerald">
          <div class="stat-label">${_tx("Primary Database (SQLite)", "پایگاه داده اصلی (SQLite)")}</div>
          <div class="stat-value" style="font-size:1.2rem; color:var(--accent-emerald);">${_tx("Mode {mode}", "مود {mode}", { mode: escapeHtml(gDb.journal_mode?.toUpperCase() || "WAL") })}</div>
          <div class="stat-desc">${_tx("DB Size: {kb} KB", "حجم دیتابیس: {kb} KB", { kb: formatNumber(Math.round((gDb.size_bytes || 0) / 1024)) })}</div>
        </div>
        <div class="stat-card cyan">
          <div class="stat-label">${_tx("MCP Server Tools", "ابزارهای سرور MCP")}</div>
          <div class="stat-value">${formatNumber(data.mcp_inventory?.total_tools_count || 0)}</div>
          <div class="stat-desc">${_tx("Across {n} operational groups", "در قالب {n} گروه عملیاتی", { n: formatNumber(data.mcp_inventory?.groups_count || 0) })}</div>
        </div>
        <div class="stat-card purple">
          <div class="stat-label">${_tx("Multi-Tenant Isolation", "انزوای امنیتی چندمستأجری")}</div>
          <div class="stat-value" style="font-size:1.2rem; color:var(--accent-purple);">${_tx("PathGuard Active", "PathGuard فعال")}</div>
          <div class="stat-desc">${_tx("Zero cross-project path leakage", "تضمین عدم دسترسی متقابل پروژه‌ها")}</div>
        </div>
      `;
    }

    // Global DB details
    const gContent = document.getElementById("sysGlobalDbContent");
    const gCounts = gDb.row_counts || {};
    if (gContent) {
      gContent.innerHTML = `
        <div style="font-size:0.85rem; line-height:2;">
          <div>${_tx("Database Tables", "تعداد جدول‌های دیتابیس")}: <strong>${formatNumber(gDb.tables_count || 0)}</strong></div>
          <div>${_tx("Workspaces (Tenants)", "فضاهای کاری (Tenants)")}: <strong>${formatNumber(gCounts.tenants || 0)}</strong></div>
          <div>${_tx("Projects", "پروژه‌ها (Projects)")}: <strong>${formatNumber(gCounts.projects || 0)}</strong></div>
          <div>${_tx("Approvals", "درخواست‌های تأیید (Approvals)")}: <strong>${formatNumber(gCounts.approvals || 0)}</strong></div>
          <div>${_tx("Audit Logs", "رویدادهای ممیزی (Audit Logs)")}: <strong>${formatNumber(gCounts.audit_logs || 0)}</strong></div>
          <div>${_tx("Quota Ledger", "تراکنش‌های سهمیه (Quota Ledger)")}: <strong>${formatNumber(gCounts.quota_ledger || 0)}</strong></div>
        </div>
      `;
    }

    // Tenant DB details
    const tContent = document.getElementById("sysTenantDbContent");
    const tCounts = tDb.row_counts || {};
    if (tContent) {
      tContent.innerHTML = `
        <div style="font-size:0.85rem; line-height:2;">
          <div>${_tx("File Path", "مسیر فایل")}: <code dir="ltr">${escapeHtml(tDb.path || "-")}</code></div>
          <div>${_tx("Keywords Bank", "کلمات در بانک (Keywords Bank)")}: <strong>${formatNumber(tCounts.keywords_bank || 0)}</strong></div>
          <div>${_tx("URL Mappings", "نگاشت کلمات به URLها (Mappings)")}: <strong>${formatNumber(tCounts.keyword_mappings || 0)}</strong></div>
          <div>${_tx("SEO Tasks", "اقدامات و تسک‌های سئو (Tasks)")}: <strong>${formatNumber(tCounts.seo_tasks || 0)}</strong></div>
          <div>${_tx("Content Items", "اقلام محتوا (Content Items)")}: <strong>${formatNumber(tCounts.content_items || 0)}</strong></div>
          <div>${_tx("Project DB Size", "حجم دیتابیس پروژه")}: <strong>${formatNumber(Math.round((tDb.size_bytes || 0) / 1024))} KB</strong></div>
        </div>
      `;
    }

    // MCP Tools
    const tbody = document.getElementById("sysMcpTableBody");
    const groups = data.mcp_inventory?.groups || [];
    if (tbody) {
      tbody.innerHTML = groups.map(g => `
        <tr>
          <td><strong>${escapeHtml(g.group)}</strong></td>
          <td><strong style="color:#60a5fa;">${_tx("{n} tools", "{n} ابزار", { n: formatNumber(g.tools_count || 0) })}</strong></td>
          <td>${getBadgeHtml(g.status)}</td>
        </tr>
      `).join("");
    }

  } catch (err) {
    console.error("Error loading system health:", err);
  }
}


// ==========================================================================
// Workboard & Pipeline Implementation
// ==========================================================================
async function loadWorkboard() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/workflows/workboard`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    // Progress pill
    const pill = document.getElementById("workboardSummaryPill");
    if (pill) {
      pill.textContent = _tx(
        "Pipeline Progress: {pct}% ({done} of {total} tasks)",
        "پیشرفت پایپ‌لاین: {pct}٪ ({done} از {total} تسک)",
        {
          pct: formatNumber(data.completion_percentage || 0),
          done: formatNumber(data.summary?.completed_count || 0),
          total: formatNumber(data.total_tasks || 0),
        }
      );
    }

    // Stats Grid
    const statsGrid = document.getElementById("workboardStatsGrid");
    if (statsGrid) {
      statsGrid.innerHTML = `
        <div class="stat-card">
          <div class="stat-header"><span class="stat-title">${_tx("Total Tasks", "کل تسک‌های پروژه")}</span><span class="stat-icon">📋</span></div>
          <div class="stat-value">${formatNumber(data.total_tasks || 0)}</div>
          <div class="stat-meta">${_tx("Structured tasks in database", "وظایف ساختاریافته در دیتابیس")}</div>
        </div>
        <div class="stat-card">
          <div class="stat-header"><span class="stat-title">${_tx("In Progress", "در حال انجام")}</span><span class="stat-icon">⚡</span></div>
          <div class="stat-value" style="color:#60a5fa;">${formatNumber(data.summary?.in_progress_count || 0)}</div>
          <div class="stat-meta">${_tx("Active pipeline stages", "فرآیندهای جاری در پایپ‌لاین")}</div>
        </div>
        <div class="stat-card">
          <div class="stat-header"><span class="stat-title">${_tx("Review Required", "نیازمند بررسی انسانی")}</span><span class="stat-icon">🛡️</span></div>
          <div class="stat-value" style="color:var(--accent-warning);">${formatNumber(data.summary?.review_required_count || 0)}</div>
          <div class="stat-meta">${_tx("Awaiting decision in Review Center", "منتظر تصمیم در Review Center")}</div>
        </div>
        <div class="stat-card">
          <div class="stat-header"><span class="stat-title">${_tx("Blocked", "مسدود شده")}</span><span class="stat-icon">⚠️</span></div>
          <div class="stat-value" style="color:var(--accent-danger);">${formatNumber(data.summary?.blocked_count || 0)}</div>
          <div class="stat-meta">${_tx("Needs access or owner input", "نیازمند دسترسی یا ورودی مالک پروژه")}</div>
        </div>
        <div class="stat-card">
          <div class="stat-header"><span class="stat-title">${_tx("Completed", "تکمیل شده")}</span><span class="stat-icon">✓</span></div>
          <div class="stat-value" style="color:var(--accent-success);">${formatNumber(data.summary?.completed_count || 0)}</div>
          <div class="stat-meta">${_tx("Approved & finalized", "تأییدشده و نهایی")}</div>
        </div>
      `;
    }

    // Populate Kanban Columns
    const kanban = data.kanban || {};
    const cols = ["backlog", "in_progress", "review_required", "blocked", "completed"];

    cols.forEach(col => {
      const countEl = document.getElementById(`kanbanCount-${col}`);
      const cardsEl = document.getElementById(`kanbanCards-${col}`);
      const tasks = kanban[col] || [];

      if (countEl) countEl.textContent = formatNumber(tasks.length);
      if (cardsEl) {
        if (tasks.length === 0) {
          cardsEl.innerHTML = `<p style="color:var(--text-muted); font-size:0.8rem; text-align:center; padding:20px 0;">${_tx("No tasks in this column.", "تسکی در این ستون وجود ندارد.")}</p>`;
        } else {
          cardsEl.innerHTML = tasks.map(t => `
            <div class="kanban-card" onclick="switchTab('approvals')">
              <div class="kanban-card-title">${escapeHtml(t.title || t.task_id)}</div>
              <div class="kanban-card-desc">${t.description ? escapeHtml(t.description.substring(0, 95)) + '...' : '-'}</div>
              <div class="kanban-card-footer">
                <span class="badge-status low">${escapeHtml(t.category || 'SEO')}</span>
                <span>${_tx("Priority: {p}", "اولویت: {p}", { p: escapeHtml(t.priority || _tx("Normal", "عادی")) })}</span>
              </div>
            </div>
          `).join("");
        }
      }
    });

  } catch (err) {
    console.error("Error loading workboard:", err);
  }
}

// ==========================================================================
// Review Center & Granular Feedback Implementation
// ==========================================================================
async function loadApprovals() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/approvals/review-center?tenant_slug=${encodeURIComponent(State.activeTenant)}`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    // Badge on sidebar
    const badge = document.getElementById("approvalsBadge");
    if (badge) {
      badge.textContent = formatNumber(data.pending_count || 0);
      badge.style.display = data.pending_count > 0 ? "inline-block" : "none";
    }

    // Summary pill
    const pill = document.getElementById("reviewCenterSummaryPill");
    if (pill) {
      pill.textContent = _tx(
        "{n} pending items for review & approval",
        "{n} مورد نیازمند بررسی و تأیید",
        { n: formatNumber(data.pending_count || 0) }
      );
    }

    // Render Granular Review Cards
    const cardsContainer = document.getElementById("reviewCardsContainer");
    const reviewItems = data.review_items || [];

    if (cardsContainer) {
      if (reviewItems.length === 0) {
        cardsContainer.innerHTML = `
          <div style="text-align:center; padding:30px; color:var(--text-muted); background:var(--bg-primary); border-radius:8px;">
            <div style="font-size:2rem; margin-bottom:8px;">✓</div>
            <strong>${_tx("All analytical outputs and system actions have been reviewed!", "تمامی خروجی‌های تحلیلی و اقدامات سیستمی بررسی شده‌اند!")}</strong>
            <p style="font-size:0.85rem; margin-top:4px;">${_tx("Nothing is currently waiting for your decision.", "مورد جدیدی در انتظار تصمیم‌گیری شما نیست.")}</p>
          </div>
        `;
      } else {
        cardsContainer.innerHTML = reviewItems.map(item => {
          const safeId = String(item.id || "").replace(/'/g, "\\'");
          const safeType = String(item.item_type || "").replace(/'/g, "\\'");
          const safeTitle = String(item.title || "").replace(/'/g, "\\'");
          return `
          <div class="review-card ${(item.status || "").toLowerCase()}">
            <div class="review-card-header">
              <div>
                <div class="review-card-meta">
                  <span class="badge-status pending">${escapeHtml(item.category || 'SEO')}</span>
                  <span class="badge-status low">${escapeHtml(item.item_type || '-')}</span>
                  <span style="font-size:0.75rem; color:var(--text-muted);">${formatDate(item.created_at)}</span>
                </div>
                <h4 style="margin:8px 0 4px 0; font-size:1rem; font-weight:700;">${escapeHtml(item.title)}</h4>
              </div>
              <span class="provenance-tag measured">FIRST_PARTY_MEASURED</span>
            </div>
            <p style="font-size:0.88rem; color:var(--text-muted); margin:0; line-height:1.6;">${escapeHtml(item.summary)}</p>
            <div class="review-actions-toolbar">
              <button class="btn btn-success btn-sm" onclick="promptReviewAction('${safeId}', '${safeType}', '${safeTitle}', 'APPROVED')">
                ${_tx("✓ Approve", "✓ تأیید نهایی (Approve)")}
              </button>
              <button class="btn btn-primary btn-sm" onclick="promptReviewAction('${safeId}', '${safeType}', '${safeTitle}', 'REVISE_REQUESTED')">
                ${_tx("🔄 Request Revision", "🔄 درخواست بازبینی و اصلاح (Revise)")}
              </button>
              <button class="btn btn-danger btn-sm" onclick="promptReviewAction('${safeId}', '${safeType}', '${safeTitle}', 'REJECTED')">
                ${_tx("✕ Reject", "✕ رد این مورد (Reject)")}
              </button>
            </div>
          </div>
        `;
        }).join("");
      }
    }

    // Render Feedback History (feedback_log.json)
    const fbTbody = document.getElementById("feedbackHistoryTableBody");
    const fbList = data.feedback_history || [];
    if (fbTbody) {
      if (fbList.length === 0) {
        fbTbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted);">${_tx("No feedback recorded yet.", "هنوز بازخوردی در فایل ثبت نشده است.")}</td></tr>`;
      } else {
        fbTbody.innerHTML = fbList.map(fb => `
          <tr>
            <td>${formatDate(fb.timestamp)}</td>
            <td>${getBadgeHtml(fb.decision)}</td>
            <td><strong>${escapeHtml(fb.user_feedback || "-")}</strong></td>
            <td>${escapeHtml(fb.action_taken || "-")}</td>
            <td><code>${escapeHtml((fb.affected_artifacts || []).join(', ') || "-")}</code></td>
          </tr>
        `).join("");
      }
    }

    // Render System Approvals Table
    const apprRes = await fetch(`/api/v1/approvals?tenant_slug=${encodeURIComponent(State.activeTenant)}&limit=50`);
    const apprData = await apprRes.json();
    const appTbody = document.getElementById("approvalsTableBody");
    const apps = apprData.approvals || [];

    if (appTbody) {
      if (apps.length === 0) {
        appTbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted);">${_tx("No approval requests logged.", "درخواستی برای تأیید ثبت نشده است.")}</td></tr>`;
      } else {
        appTbody.innerHTML = apps.map(a => {
          const safeToken = String(a.approval_token || "").replace(/'/g, "\\'");
          const safeAction = String(a.action_type || "").replace(/'/g, "\\'");
          const promptTitle = _tx("Security action request: {a}", "درخواست اقدام امنیتی: {a}", { a: safeAction }).replace(/'/g, "\\'");
          return `
          <tr>
            <td><code>${escapeHtml(a.approval_token)}</code></td>
            <td><strong>${escapeHtml(a.tenant_slug)}</strong></td>
            <td><strong style="color:#60a5fa;">${escapeHtml(a.action_type)}</strong></td>
            <td>${getBadgeHtml(a.status)}</td>
            <td>${formatDate(a.requested_at)}</td>
            <td>${escapeHtml(a.decided_by || "-")}</td>
            <td>
              ${a.status === "PENDING"
                ? `<button class="btn btn-primary btn-sm" onclick="promptReviewAction('${safeToken}', 'SYSTEM_APPROVAL', '${promptTitle}', 'APPROVED')">${_tx("Review & Approve", "بررسی و تأیید")}</button>`
                : `<span style="color:var(--text-muted); font-size:0.8rem;">${_tx("Decided", "تصمیم گرفته شد")}</span>`
              }
            </td>
          </tr>
        `;
        }).join("");
      }
    }

  } catch (err) {
    console.error("Error loading review center:", err);
  }
}

// ==========================================================================
// Google Drive Hub Implementation
// ==========================================================================
async function loadGDriveHub() {
  if (!State.activeTenant) return;
  try {
    const res = await fetch(`/api/v1/integrations/drive/tree?tenant_slug=${encodeURIComponent(State.activeTenant)}`);
    const data = await res.json();
    if (data.status !== "SUCCESS") return;

    // Update Counts
    const totalFilesEl = document.getElementById("gdriveTotalFiles");
    const syncedFilesEl = document.getElementById("gdriveSyncedFiles");
    if (totalFilesEl) totalFilesEl.textContent = formatNumber(data.total_items || 0);
    if (syncedFilesEl) syncedFilesEl.textContent = formatNumber(data.synced_items || 0);

    const container = document.getElementById("driveFoldersContainer");
    const folders = data.folders || [];

    if (container) {
      if (folders.length === 0) {
        container.innerHTML = `<p style="color:var(--text-muted); text-align:center; padding:24px;">${_tx("No Drive folder structure configured for this project yet.", "هنوز ساختار پوشه درایو برای این پروژه تنظیم نشده است.")}</p>`;
        return;
      }
      container.innerHTML = folders.map(f => {
        const items = f.items || [];
        const filesHtml = items.length === 0
          ? `<p style="color:var(--text-muted); font-size:0.75rem; padding:8px 0;">${_tx("No files placed in this folder yet.", "فایلی در این پوشه قرار نگرفته است.")}</p>`
          : items.slice(0, 15).map(it => {
              const safePath = String(it.relative_path || '').replace(/'/g, "\\'");
              return `
              <div class="drive-file-item">
                <span class="drive-file-name" title="${escapeHtml(it.item_name || it.relative_path)}">
                  📄 ${escapeHtml(it.item_name || it.relative_path)}
                </span>
                <span class="badge-status ${it.sync_status === 'SYNCED' ? 'active' : 'pending'}" style="font-size:0.68rem;">
                  ${escapeHtml(it.sync_status || 'STAGED')}
                </span>
                ${it.drive_url
                  ? `<a href="${escapeHtml(it.drive_url)}" target="_blank" rel="noopener noreferrer" class="link-external" style="font-size:0.75rem; color:var(--accent-blue);">${_tx("Open Online ↗", "مشاهده آنلاین ↗")}</a>`
                  : `<button class="btn btn-secondary btn-xs" onclick="promptDriveSync('${escapeHtml(String(it.id || ''))}', '${safePath}')">${_tx("Sync to Cloud", "همگام‌سازی ابری")}</button>`
                }
              </div>
            `;
            }).join("");

        return `
          <div class="drive-folder-card">
            <div class="drive-folder-header">
              <div>
                <strong style="color:#60a5fa; font-size:0.9rem;">${escapeHtml(f.code)}</strong> — ${escapeHtml(f.name)}
                <div style="font-size:0.75rem; color:var(--text-muted); margin-top:2px;">${escapeHtml(f.desc)}</div>
              </div>
              <span class="kanban-count-badge">${_tx("{n} files", "{n} فایل", { n: formatNumber(items.length) })}</span>
            </div>
            <div class="drive-files-list">
              ${filesHtml}
            </div>
          </div>
        `;
      }).join("");
    }

  } catch (err) {
    console.error("Error loading Google Drive hub:", err);
  }
}

// ==========================================================================
// Interactive Action Handlers (Review & Drive Modals)
// ==========================================================================
function promptReviewAction(itemId, itemType, itemName, decision) {
  document.getElementById("ramItemId").value = itemId;
  document.getElementById("ramItemType").value = itemType;
  document.getElementById("ramItemName").value = itemName;
  document.getElementById("ramDecision").value = decision;

  const badge = document.getElementById("ramDecisionBadge");
  if (badge) {
    badge.className = `badge-status ${decision === 'APPROVED' ? 'active' : (decision === 'REJECTED' ? 'failed' : 'pending')}`;
    badge.textContent = decision === 'APPROVED'
      ? _tx('Final Approval', 'تأیید نهایی خروجی')
      : (decision === 'REJECTED'
          ? _tx('Full Rejection', 'رد کامل این خروجی')
          : _tx('Revision Requested', 'درخواست بازبینی با دستور اصلاحی'));
  }

  const notesEl = document.getElementById("ramFeedbackNotes");
  if (notesEl) notesEl.value = "";

  openModal("reviewActionModal");
}

async function submitReviewAction() {
  const itemId = document.getElementById("ramItemId").value;
  const itemType = document.getElementById("ramItemType").value;
  const decision = document.getElementById("ramDecision").value;
  const feedbackNotes = document.getElementById("ramFeedbackNotes").value.trim();

  try {
    let res;
    if (itemId.startsWith("appr_")) {
      // System approval token
      res = await fetch(`/api/v1/approvals/${encodeURIComponent(itemId)}/decide`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision: decision,
          feedback_notes: feedbackNotes,
          decided_by: "HUMAN_OPERATOR_WEB_UI"
        })
      });
    } else {
      // Granular Deliverable item
      res = await fetch("/api/v1/approvals/item-review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item_id: itemId,
          tenant_slug: State.activeTenant,
          decision: decision,
          item_type: itemType,
          feedback_notes: feedbackNotes,
          decided_by: "HUMAN_OPERATOR_WEB_UI"
        })
      });
    }

    const data = await res.json();
    if (data.status === "SUCCESS") {
      closeModal("reviewActionModal");
      showToast(data.message || _tx("Feedback saved and recorded in workspace memory.", "بازخورد شما با موفقیت ثبت شد و در حافظه پروژه قرار گرفت."));
      loadApprovals();
      loadWorkboard();
    } else {
      showToast(data.detail || _tx("Failed to submit feedback.", "خطا در ثبت بازخورد"), "error");
    }
  } catch (err) {
    console.error("Error submitting review action:", err);
    showToast(_tx("Network error communicating with server.", "خطای شبکه در ارتباط با سرور"), "error");
  }
}

function promptDriveSync(itemId, relPath) {
  document.getElementById("dscItemId").value = itemId || "";
  document.getElementById("dscRelPath").value = relPath || "";
  document.getElementById("dscPathDisplay").textContent = relPath || _tx("Unknown path", "مسیر نامشخص");
  openModal("driveSyncConfirmModal");
}

async function confirmDriveSync() {
  const itemId = document.getElementById("dscItemId").value;
  const relPath = document.getElementById("dscRelPath").value;

  try {
    const res = await fetch("/api/v1/integrations/drive/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant_slug: State.activeTenant,
        item_id: itemId ? parseInt(itemId) : null,
        relative_path: relPath,
        confirmed: true
      })
    });

    const data = await res.json();
    if (data.status === "SUCCESS") {
      closeModal("driveSyncConfirmModal");
      showToast(data.message || _tx("File synced to Google Drive.", "فایل با موفقیت با گوگل درایو همگام‌سازی شد."));
      loadGDriveHub();
    } else {
      showToast(data.detail || _tx("Failed to sync file.", "خطا در همگام‌سازی فایل"), "error");
    }
  } catch (err) {
    console.error("Error confirming drive sync:", err);
    showToast(_tx("Network error during Drive sync.", "خطای شبکه در همگام‌سازی با درایو"), "error");
  }
}

// ==========================================================================
// 21-Field Canonical Architecture & Target Page Inspector Alias
// ==========================================================================
function inspectMapping21(mappingId) {
  inspectTargetPage(mappingId);
}

// ==========================================================================
// ARTICLE AUDIT, NON-BLOG SEPARATION & CANNIBALIZATION VIEW
// ==========================================================================
let ArticleAuditState = {
  currentScope: "TRUE_BLOG",
  currentAction: "ALL",
  searchQuery: "",
  items: [],
  summary: null,
  initialized: false
};

function getArticleAuditScopeLabel(scope) {
  const labels = {
    TRUE_BLOG: _tx(
      "Showing true blog articles only (commercial pages & technical loops separated)",
      "نمایش صرفاً مقالات واقعی وبلاگ (صفحات تجاری و لوپ‌های فنی جدا شده‌اند)"
    ),
    NON_BLOG_COMMERCIAL: _tx(
      "Non-blog commercial, spare parts & portfolio pages (published under dated post URLs)",
      "صفحات غیربلاگیِ تجاری، قطعات و نمونه‌کار (اشتباهاً منتشرشده در آدرس تاریخ‌دار پست)"
    ),
    NON_ARTICLE_TECHNICAL: _tx(
      "Relative link crawl traps (301/404), broken image 404s & dead URLs (non-articles)",
      "تله‌های خزش لینک نسبی (۳۰۱/۴۰۴)، فایل تصویر ۴۰۴ و آدرس‌های مرده (اصلاً مقاله نیستند)"
    ),
    ALL: _tx(
      "Unified view of all three layers (Blog articles + Non-blog commercial + Technical traps)",
      "نمایش یکپارچه هر سه لایه (مقالات وبلاگ + صفحات غیربلاگی تجاری + تله‌های فنی)"
    )
  };
  return labels[scope] || "";
}

function getArticleAuditSegmentBadge(segment, pageScope) {
  const map = {
    BLOG_TROUBLESHOOTING: { label: _tx("Blog • Troubleshooting", "وبلاگ • عیب‌یابی"), color: "#2563eb", bg: "rgba(59,130,246,0.12)" },
    BLOG_BUYING_GUIDE: { label: _tx("Blog • Buying Guide", "وبلاگ • راهنمای خرید"), color: "#0284c7", bg: "rgba(14,165,233,0.12)" },
    BLOG_EDUCATIONAL: { label: _tx("Blog • Educational", "وبلاگ • آموزشی"), color: "#0d9488", bg: "rgba(20,184,166,0.12)" },
    BLOG_EMPTY_SHELL_SOFT404: { label: _tx("Blog • Empty Shell (Soft 404)", "وبلاگ • صفحه خالی (Soft 404)"), color: "#dc2626", bg: "rgba(220,38,38,0.16)" },
    BLOG_OFFTOPIC_JUNK: { label: _tx("Blog • Off-topic / Junk", "وبلاگ • بی‌ربط/تبریک"), color: "#e11d48", bg: "rgba(244,63,94,0.12)" },
    NON_BLOG_BRAND_AGENCY: { label: _tx("Non-Blog • Brand Hub", "غیربلاگ • صفحه تخصصی برند"), color: "#059669", bg: "rgba(16,185,129,0.12)" },
    NON_BLOG_SUB_SERVICE: { label: _tx("Non-Blog • Commercial Sub-Service", "غیربلاگ • زیرسرویس تجاری"), color: "#d97706", bg: "rgba(245,158,11,0.12)" },
    NON_BLOG_SPARE_PARTS: { label: _tx("Non-Blog • Spare Parts", "غیربلاگ • قطعات یدکی"), color: "#ea580c", bg: "rgba(234,88,12,0.12)" },
    NON_BLOG_PORTFOLIO: { label: _tx("Non-Blog • Portfolio / Gallery", "غیربلاگ • نمونه‌کار/گالری"), color: "#7c3aed", bg: "rgba(139,92,246,0.12)" },
    TECHNICAL_CRAWL_TRAP_301: { label: _tx("Tech • Relative Trap 301", "فنی • لوپ نسبی ۳۰۱"), color: "#64748b", bg: "rgba(100,116,139,0.14)" },
    TECHNICAL_CRAWL_TRAP_404: { label: _tx("Tech • Relative Trap 404", "فنی • لوپ نسبی ۴۰۴"), color: "#dc2626", bg: "rgba(220,38,38,0.12)" },
    TECHNICAL_ASSET_404: { label: _tx("Tech • Image 404", "فنی • تصویر ۴۰۴"), color: "#dc2626", bg: "rgba(220,38,38,0.12)" },
    TECHNICAL_DEAD_404: { label: _tx("Tech • Dead URL 404", "فنی • آدرس مرده ۴۰۴"), color: "#991b1b", bg: "rgba(153,27,27,0.12)" },
    TECHNICAL_ALREADY_301: { label: _tx("Tech • Existing 301 Redirect", "فنی • ریدایرکت قبلی ۳۰۱"), color: "#475569", bg: "rgba(71,85,105,0.12)" },
    TECHNICAL_ALREADY_301_IN_SITEMAP: { label: _tx("Tech • Active 301 in Sitemap!", "فنی • ۳۰۱ فعال داخل سایت‌مپ!"), color: "#dc2626", bg: "rgba(220,38,38,0.15)" }
  };
  return map[segment] || {
    label: pageScope === "TRUE_BLOG"
      ? _tx("Blog Article", "مقاله وبلاگ")
      : (pageScope === "NON_BLOG_COMMERCIAL" ? _tx("Non-Blog Commercial", "غیربلاگ تجاری") : _tx("Technical / Non-Page", "فنی/غیرصفحه")),
    color: "#475569",
    bg: "rgba(100,116,139,0.12)"
  };
}

async function loadArticleAudit() {
  if (!State.activeTenant) return;
  const tenant = State.activeTenant;
  const tbody = document.getElementById("articleAuditTableBody");

  const csvBtn = document.getElementById("btnDownloadArticleAuditCsv");
  if (csvBtn) {
    csvBtn.href = `/api/v1/projects/${encodeURIComponent(tenant)}/article-audit/export-csv`;
  }

  const scopeBanner = document.getElementById("articleAuditScopeBanner");
  if (scopeBanner) {
    scopeBanner.innerText = getArticleAuditScopeLabel(ArticleAuditState.currentScope);
  }

  if (!ArticleAuditState.initialized) {
    initArticleAuditListeners();
    ArticleAuditState.initialized = true;
  }

  try {
    await Promise.all([
      fetchArticleAuditSummary(tenant),
      fetchArticleAuditItems(tenant)
    ]);
  } catch (err) {
    console.error("Error loading article audit:", err);
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:32px; color:#ef4444;">${_tx("Error loading audit data: {msg}", "خطا در دریافت اطلاعات: {msg}", { msg: escapeHtml(err.message || _tx("Unknown error", "خطای ناشناخته")) })}</td></tr>`;
    }
  }
}

async function fetchArticleAuditSummary(tenant) {
  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(tenant)}/article-audit/summary`);
    if (!res.ok) {
      renderArticleAuditSummary({});
      return;
    }
    const data = await res.json();
    ArticleAuditState.summary = data;
    renderArticleAuditSummary(data);
  } catch (err) {
    console.error("Failed to fetch article audit summary:", err);
    renderArticleAuditSummary({});
  }
}

function renderArticleAuditSummary(data) {
  const trueBlog = Number(data?.true_blog_count || 0);
  const nonBlog = Number(data?.non_blog_commercial_count || 0);
  const techCount = Number(data?.non_article_technical_count || 0);
  const totalUrls = Number(data?.total_urls || (trueBlog + nonBlog + techCount));

  const blogKeep = Number(data?.blog_keep_count || 0);
  const blogMerge = Number(data?.blog_merge_count || 0);
  const blogRemove = Number(data?.blog_remove_count || 0);
  const blogProtect = Number(data?.blog_protect_count || 0);
  const blogVol = Number(data?.blog_keep_search_volume || 0);

  const nbReposition = Number(data?.non_blog_reposition_count || 0);
  const nbMerge = Number(data?.non_blog_merge_count || 0);
  const nbProtect = Number(data?.non_blog_protect_count || 0);
  const nbPortfolio = Number(data?.non_blog_portfolio_count || 0);

  const imp = Number(data?.total_cannibalized_impressions || 0);
  const clk = Number(data?.total_cannibalized_clicks || 0);
  const repVol = Number(data?.total_reposition_search_volume || 0);

  const trap301 = Number(data?.tech_trap_301_count || 0);
  const trap404 = Number(data?.tech_trap_404_count || 0);
  const asset404 = Number(data?.tech_asset_404_count || 0);
  const deadUrls = Number(data?.tech_dead_count || 0);

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.innerText = text;
  };

  // KPI cards
  setText("kpiTotalArticles", _tx("{n} articles", "{n} مقاله", { n: formatNumber(trueBlog) }));
  setText(
    "kpiBlogBreakdown",
    _tx(
      "{keep} keep ({vol} vol/mo) • {merge} merge • {rem} remove 410 • {prot} review",
      "{keep} نگه‌داری ({vol} حجم/ماه) • {merge} ادغام • {rem} حذف ۴۱۰ • {prot} بررسی",
      {
        keep: formatNumber(blogKeep),
        vol: formatNumber(blogVol),
        merge: formatNumber(blogMerge),
        rem: formatNumber(blogRemove),
        prot: formatNumber(blogProtect),
      }
    )
  );

  setText("kpiNonBlogCount", _tx("{n} pages", "{n} صفحه", { n: formatNumber(nonBlog) }));
  setText(
    "kpiNonBlogBreakdown",
    _tx(
      "{rep} landing splits • {merge} merge • {prot} protect (incl. {port} portfolio)",
      "{rep} تفکیک لندینگ • {merge} ادغام • {prot} حفاظت (شامل {port} نمونه‌کار)",
      {
        rep: formatNumber(nbReposition),
        merge: formatNumber(nbMerge),
        prot: formatNumber(nbProtect),
        port: formatNumber(nbPortfolio),
      }
    )
  );

  setText("kpiCannibalizationCount", _tx("{n} landings", "{n} لندینگ", { n: formatNumber(nbReposition) }));
  setText(
    "kpiCannibalizationTraffic",
    _tx(
      "{imp} impressions & {clk} GSC clicks + {vol} vol/mo",
      "{imp} ایمپرشن و {clk} کلیک GSC + {vol} حجم/ماه",
      {
        imp: formatNumber(imp),
        clk: formatNumber(clk),
        vol: formatNumber(repVol),
      }
    )
  );

  setText("kpiTechnicalCount", _tx("{n} URLs", "{n} آدرس", { n: formatNumber(techCount) }));
  setText(
    "kpiTechnicalBreakdown",
    _tx(
      "{traps} relative link loops + {asset} 404 images + {dead} dead/301",
      "{traps} لوپ لینک نسبی + {asset} تصویر ۴۰۴ + {dead} مرده/۳۰۱",
      {
        traps: formatNumber(trap301 + trap404),
        asset: formatNumber(asset404),
        dead: formatNumber(deadUrls),
      }
    )
  );

  // Scope Switcher counts
  setText("scopeCountBlog", formatNumber(trueBlog));
  setText("scopeCountNonBlog", formatNumber(nonBlog));
  setText("scopeCountTech", formatNumber(techCount));
  setText("scopeCountAll", formatNumber(totalUrls));

  // Sidebar badge shows true blog count
  const sidebarBadge = document.getElementById("articleAuditBadge");
  if (sidebarBadge) sidebarBadge.innerText = formatNumber(trueBlog);
}

function updateScopeActionTabCounts(counts) {
  if (!counts) return;
  ArticleAuditState.scopeActionCounts = counts;
  const setText = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.innerText = formatNumber(Number(val || 0));
  };
  setText("tabCountAll", counts.ALL);
  setText("tabCountKeep", counts.KEEP_OPTIMIZE);
  setText("tabCountCannibal", counts.CANNIBALIZATION_SPLIT);
  setText("tabCountMerge", counts.MERGE_301);
  setText("tabCountProtect", counts.PROTECT_REVIEW);
  setText("tabCountRemove", counts.REMOVE_410);
  setText("tabCountTechFix", counts.TECHNICAL_FIX);
}

async function fetchArticleAuditItems(tenant) {
  if (!tenant) return;
  const tbody = document.getElementById("articleAuditTableBody");
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:32px; color:var(--text-muted);">${_tx("Loading audit data...", "در حال دریافت داده‌های ممیزی...")}</td></tr>`;

  try {
    let url = `/api/v1/projects/${encodeURIComponent(tenant)}/article-audit/items?limit=1000`;
    url += `&scope_filter=${encodeURIComponent(ArticleAuditState.currentScope || "TRUE_BLOG")}`;
    if (ArticleAuditState.currentAction && ArticleAuditState.currentAction !== "ALL") {
      url += `&action_filter=${encodeURIComponent(ArticleAuditState.currentAction)}`;
    }
    if (ArticleAuditState.searchQuery) {
      url += `&search=${encodeURIComponent(ArticleAuditState.searchQuery)}`;
    }

    const res = await fetch(url);
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:32px; color:#ef4444;">${_tx("Server returned error ({status}).", "خطا در دریافت اطلاعات از سرور (کد {status}).", { status: formatNumber(res.status) })}</td></tr>`;
      return;
    }
    const data = await res.json();

    if (data.status === "SUCCESS") {
      ArticleAuditState.items = data.items || [];
      ArticleAuditState.totalFiltered = data.total_filtered || 0;
      updateScopeActionTabCounts(data.scope_action_counts);
      renderArticleAuditTable(data.items || [], data.total_filtered || 0);
    } else if (data.status === "NOT_FOUND") {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:36px; color:var(--text-muted);">${_tx('No article audit report recorded for project "{t}" yet.', 'برای پروژه «{t}» هنوز گزارش ممیزی مقالات ثبت نشده است.', { t: escapeHtml(tenant) })}</td></tr>`;
      const counter = document.getElementById("articleAuditCounter");
      if (counter) counter.innerText = _tx("0 items", "۰ مورد");
    } else {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:32px; color:#ef4444;">${_tx("Failed to fetch article audit data.", "خطا در دریافت اطلاعات ممیزی مقالات.")}</td></tr>`;
    }
  } catch (err) {
    console.error("Failed to fetch article audit items:", err);
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:32px; color:#ef4444;">${_tx("Failed to connect to server: {msg}", "عدم برقراری ارتباط با سرور: {msg}", { msg: escapeHtml(err.message || "") })}</td></tr>`;
  }
}

function renderArticleAuditTable(items, totalFiltered) {
  const tbody = document.getElementById("articleAuditTableBody");
  const counter = document.getElementById("articleAuditCounter");
  if (!tbody) return;

  if (counter) {
    counter.innerText = _tx(
      "Showing {shown} of {total} items",
      "نمایش {shown} از {total} مورد",
      { shown: formatNumber(items.length), total: formatNumber(totalFiltered) }
    );
  }

  if (!items || items.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:36px; color:var(--text-muted);">${_tx("No matching items found in this layer/filter.", "هیچ موردی در این لایه و فیلتر انتخابی یافت نشد.")}</td></tr>`;
    return;
  }

  const rowsHtml = items.map((item, idx) => {
    const actKey = String(item.action_key || "");
    let actionBadge = "";
    if (actKey === "KEEP_OPTIMIZE") {
      actionBadge = `<span class="badge-status info" style="background:rgba(59,130,246,0.15); color:#2563eb; border:1px solid rgba(59,130,246,0.3); font-weight:700;">${_tx("✅ Keep & Optimize", "✅ نگه‌داری و بهینه‌سازی")}</span>`;
    } else if (actKey === "CANNIBALIZATION_SPLIT") {
      actionBadge = `<span class="badge-status active" style="background:rgba(16,185,129,0.15); color:#059669; border:1px solid rgba(16,185,129,0.3); font-weight:700;">${_tx("⚡ Split to Landing (301)", "⚡ تفکیک به لندینگ (301)")}</span>`;
    } else if (actKey === "MERGE_301") {
      actionBadge = `<span class="badge-status warning" style="background:rgba(245,158,11,0.15); color:#d97706; border:1px solid rgba(245,158,11,0.3); font-weight:700;">${_tx("🔀 Content Merge (301)", "🔀 ادغام محتوایی (301)")}</span>`;
    } else if (actKey === "PROTECT_REVIEW") {
      actionBadge = `<span class="badge-status" style="background:rgba(139,92,246,0.15); color:#7c3aed; border:1px solid rgba(139,92,246,0.3); font-weight:700;">${_tx("🛡️ Protect / Review", "🛡️ حفاظت / بررسی")}</span>`;
    } else if (actKey === "REMOVE_410") {
      actionBadge = `<span class="badge-status failed" style="background:rgba(244,63,94,0.15); color:#e11d48; border:1px solid rgba(244,63,94,0.3); font-weight:700;">${_tx("❌ Prune (410)", "❌ حذف قطعی (410)")}</span>`;
    } else {
      actionBadge = `<span class="badge-status" style="background:rgba(100,116,139,0.15); color:#475569; border:1px solid rgba(100,116,139,0.3); font-weight:700;">${_tx("🔧 Fix Source Link", "🔧 اصلاح لینک مبدأ")}</span>`;
    }

    const segInfo = getArticleAuditSegmentBadge(item.content_segment, item.page_scope);
    const segChip = `<span style="display:inline-block; font-size:0.7rem; font-weight:700; padding:2px 7px; border-radius:4px; margin-bottom:4px; color:${segInfo.color}; background:${segInfo.bg};">${escapeHtml(segInfo.label)}</span>`;

    const statusCode = item.status_code;
    const statusColor = statusCode === 200 ? "#059669" : (statusCode === 301 ? "#d97706" : "#e11d48");
    const statusPill = statusCode ? `<span style="display:inline-block; font-size:0.68rem; font-weight:700; padding:1px 6px; border-radius:4px; background:rgba(0,0,0,0.06); color:${statusColor}; margin-inline-end:6px;">HTTP ${statusCode}</span>` : "";

    const impVal = Number(item.impressions || 0);
    const clkVal = Number(item.clicks || 0);
    const posStr = item.avg_pos !== null && item.avg_pos !== undefined ? _tx("Pos {p}", "رتبه {p}", { p: formatDecimal(Number(item.avg_pos), 1) }) : "";
    const gscHtml = (impVal > 0 || clkVal > 0)
      ? `<div style="font-size:0.78rem; line-height:1.5;"><strong style="color:#059669;">${formatNumber(impVal)}</strong> ${_tx("impr.", "ایمپرشن")}<br><strong style="color:#0284c7;">${formatNumber(clkVal)}</strong> ${_tx("clicks", "کلیک")}${posStr ? `<br><span style="color:var(--text-muted);">${posStr}</span>` : ""}</div>`
      : `<span style="color:var(--text-muted); font-size:0.78rem;">${formatNumber(0)} / ${formatNumber(0)}</span>`;

    let volHtml = `<span style="color:var(--text-muted); font-size:0.78rem;" title="${_tx("Not yet queried in volume tool (NO_DATA)", "هنوز در ابزار حجم‌سنج استعلام نشده (NO_DATA)")}">${_tx("Unqueried", "استعلام‌نشده")}</span>`;
    if (item.search_volume !== null && item.search_volume !== undefined) {
      const sv = Number(item.search_volume);
      if (sv > 0) {
        volHtml = `<div title="${escapeHtml(item.volume_provenance || "")}"><strong style="color:#2563eb; font-size:0.9rem;">${formatNumber(sv)}</strong><div style="font-size:0.68rem; color:var(--text-muted);">${_tx("searches/mo", "جستجو/ماه")}</div></div>`;
      } else {
        volHtml = `<span style="color:#94a3b8; font-size:0.76rem;" title="${escapeHtml(item.volume_provenance || "")}">${_tx("0 (Tool)", "۰ (ابزار)")}</span>`;
      }
    }

    let targetDisplay = String(item.proposed_target || "-");
    if (targetDisplay.startsWith("http") && !targetDisplay.includes(" ")) {
      let decodedTarget = targetDisplay;
      try { decodedTarget = decodeURI(targetDisplay); } catch (_) {}
      targetDisplay = `<a href="${encodeURI(targetDisplay)}" target="_blank" style="color:var(--accent-blue); font-size:0.8rem; text-decoration:none; word-break:break-all;">${escapeHtml(decodedTarget)}</a>`;
    } else {
      targetDisplay = `<span style="color:var(--text-muted); font-size:0.8rem; word-break:break-word;">${escapeHtml(targetDisplay)}</span>`;
    }

    let decodedUrl = String(item.url || "-");
    try { decodedUrl = decodeURI(decodedUrl); } catch (_) {}

    const serpHtml = item.serp_evidence
      ? `<div style="margin-top:6px; padding:4px 8px; border-radius:4px; background:rgba(16,185,129,0.09); font-size:0.73rem; color:#10b981; line-height:1.5;">🔎 ${escapeHtml(item.serp_evidence)}</div>`
      : "";

    const protHtml = item.protection_checks
      ? `<div style="margin-top:5px; padding:4px 8px; border-radius:4px; background:rgba(139,92,246,0.08); font-size:0.73rem; color:var(--text-muted); line-height:1.5;">🛡️ ${escapeHtml(item.protection_checks)}</div>`
      : "";

    return `
      <tr>
        <td style="text-align:center; color:var(--text-muted); font-size:0.8rem;">${formatNumber(idx + 1)}</td>
        <td>
          ${segChip}
          <div style="font-weight:600; color:var(--text-main); margin-bottom:4px; font-size:0.86rem; word-break:break-word;">${escapeHtml(item.title || _tx("Untitled", "بدون عنوان"))}</div>
          ${item.topic_query ? `<div style="font-size:0.74rem; color:#60a5fa; word-break:break-word;">${_tx("Topic query:", "کوئری موضوع:")} ${escapeHtml(item.topic_query)}</div>` : ""}
          ${item.top_queries ? `<div style="font-size:0.72rem; color:var(--text-muted); word-break:break-word; margin-top:2px;">GSC: ${escapeHtml(item.top_queries)}</div>` : ""}
        </td>
        <td>
          <div style="margin-bottom:3px;">${statusPill}</div>
          <a href="${encodeURI(item.url || "")}" target="_blank" style="color:var(--accent-blue); font-size:0.79rem; text-decoration:none; word-break:break-all;" title="${_tx("View live page", "مشاهده صفحه زنده")}">
            ${escapeHtml(decodedUrl)} ↗
          </a>
        </td>
        <td>${actionBadge}</td>
        <td>${targetDisplay}</td>
        <td style="text-align:center;">${volHtml}</td>
        <td style="text-align:center;">${gscHtml}</td>
        <td style="font-size:0.8rem; line-height:1.6; color:var(--text-main); word-break:break-word;">
          <div>${escapeHtml(item.reason || "-")}</div>
          ${serpHtml}
          ${protHtml}
        </td>
      </tr>
    `;
  }).join("");

  tbody.innerHTML = rowsHtml;
}

function initArticleAuditListeners() {
  // Primary Scope Switcher (TRUE_BLOG vs NON_BLOG_COMMERCIAL vs NON_ARTICLE_TECHNICAL vs ALL)
  const scopeButtons = document.querySelectorAll("#articleAuditScopeTabs button");
  const actionButtons = document.querySelectorAll("#articleAuditFilterTabs button");
  const scopeBanner = document.getElementById("articleAuditScopeBanner");

  scopeButtons.forEach(btn => {
    btn.addEventListener("click", () => {
      scopeButtons.forEach(b => b.classList.remove("active"));
      btn.classList.add("active");

      ArticleAuditState.currentScope = btn.dataset.scope;
      ArticleAuditState.currentAction = "ALL";
      actionButtons.forEach(ab => ab.classList.toggle("active", ab.dataset.action === "ALL"));
      if (scopeBanner) {
        scopeBanner.innerText = getArticleAuditScopeLabel(ArticleAuditState.currentScope);
      }
      fetchArticleAuditItems(State.activeTenant);
    });
  });

  // Secondary Action Filter tabs
  actionButtons.forEach(btn => {
    btn.addEventListener("click", () => {
      actionButtons.forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      ArticleAuditState.currentAction = btn.dataset.action;
      fetchArticleAuditItems(State.activeTenant);
    });
  });

  // Search input with debounce
  const searchInput = document.getElementById("articleAuditSearchInput");
  if (searchInput) {
    let debounceTimer;
    searchInput.addEventListener("input", (e) => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        ArticleAuditState.searchQuery = e.target.value.trim();
        fetchArticleAuditItems(State.activeTenant);
      }, 300);
    });
  }

  // Report Modal Open / Close
  const btnOpenModal = document.getElementById("btnViewArticleAuditReportModal");
  const modal = document.getElementById("articleAuditReportModal");
  const btnCloseModal = document.getElementById("btnCloseArticleAuditReportModal");
  const btnCloseModalBtn = document.getElementById("btnCloseArticleAuditReportModalBtn");
  const reportContent = document.getElementById("articleAuditReportContent");

  if (btnOpenModal && modal) {
    btnOpenModal.addEventListener("click", async () => {
      if (!State.activeTenant) return;
      modal.style.display = "flex";
      if (reportContent) {
        reportContent.innerHTML = _tx("Loading strategic Markdown report...", "در حال بارگذاری گزارش استراتژیک مارک‌داون...");
        try {
          const res = await fetch(`/api/v1/projects/${encodeURIComponent(State.activeTenant)}/article-audit/report-md`);
          if (res.ok) {
            const mdText = await res.text();
            reportContent.innerHTML = `<pre dir="auto" style="white-space:pre-wrap; font-family:inherit; text-align:start;">${escapeHtml(mdText)}</pre>`;
          } else {
            reportContent.innerHTML = _tx("Markdown report not found for this project.", "گزارش مارک‌داون برای این پروژه یافت نشد.");
          }
        } catch (err) {
          reportContent.innerHTML = _tx("Failed to fetch report text.", "خطا در دریافت متن گزارش.");
        }
      }
    });
  }

  const closeModal = () => { if (modal) modal.style.display = "none"; };
  if (btnCloseModal) btnCloseModal.addEventListener("click", closeModal);
  if (btnCloseModalBtn) btnCloseModalBtn.addEventListener("click", closeModal);
}

// ============================================================================
// CONTENT BRIEFS HUB & INLINE WRITER BRIEF VIEWER + DOCX EXPORT
// ============================================================================
const ContentBriefsState = {
  category: "articles",
  search: "",
  viewMode: "seo",
  categories: [],
  briefs: [],
  activeBriefId: null,
  activeBriefPayload: null,
  initialized: false,
};

function _formatDisplayUrl(url) {
  let out = String(url || "").trim();
  try { out = decodeURI(out); } catch (e) {}
  return out;
}

function _renderClickableUrlHtml(url, showCopy = true) {
  const raw = String(url || "").trim();
  if (!raw) return "-";
  if (!/^https?:\/\//i.test(raw)) {
    return `<code dir="ltr">${escapeHtml(raw)}</code>`;
  }
  const pretty = _formatDisplayUrl(raw);
  return `
    <div class="brief-link-cell">
      <a href="${escapeHtml(raw)}" target="_blank" rel="noopener noreferrer" class="link-external brief-url-link" dir="ltr">${escapeHtml(pretty)}&#8288;&#8239;↗</a>
      ${showCopy ? `<button type="button" class="btn btn-secondary btn-xs brief-copy-btn" data-copy-text="${escapeHtml(pretty)}">${_tx("Copy Link", "کپی لینک")}</button>` : ""}
    </div>
  `;
}

function _linkifyMixedTextHtml(text) {
  const str = String(text || "");
  if (!str) return "";
  const urlRe = /https?:\/\/[^\s)»"'>]+/gi;
  let result = "";
  let lastIndex = 0;
  let match;
  while ((match = urlRe.exec(str)) !== null) {
    result += escapeHtml(str.slice(lastIndex, match.index));
    let url = match[0];
    let trailing = "";
    while (/[.,،؛:]$/.test(url)) {
      trailing = url.slice(-1) + trailing;
      url = url.slice(0, -1);
    }
    const pretty = _formatDisplayUrl(url);
    result += `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" class="link-external brief-inline-url" dir="ltr">${escapeHtml(pretty)}&#8288;&#8239;↗</a>${escapeHtml(trailing)}`;
    lastIndex = match.index + match[0].length;
  }
  result += escapeHtml(str.slice(lastIndex));
  return result;
}

function _renderInboundLinkItemHtml(item) {
  if (item && typeof item === "object") {
    const title = item.page_title || item.title || "";
    const url = item.url || item.destination || "";
    const note = item.note || "";
    return `
      <li class="brief-inbound-item">
        <div>
          ${title ? `<strong>${escapeHtml(title)}</strong>` : ""}
          ${note ? `<span class="brief-inbound-note"> — ${escapeHtml(note)}</span>` : ""}
        </div>
        ${url ? _renderClickableUrlHtml(url, true) : ""}
      </li>
    `;
  }
  const rawStr = String(item || "");
  const m = rawStr.match(/https?:\/\/[^\s)»"'>]+/i);
  const copyUrl = m ? _formatDisplayUrl(m[0].replace(/[.,،؛:]+$/, "")) : "";
  return `
    <li class="brief-inbound-item">
      <div>${_linkifyMixedTextHtml(rawStr)}</div>
      ${copyUrl ? `<button type="button" class="btn btn-secondary btn-xs brief-copy-btn" data-copy-text="${escapeHtml(copyUrl)}">${_tx("Copy Link", "کپی لینک")}</button>` : ""}
    </li>
  `;
}

function closeContentBrief() {
  ContentBriefsState.activeBriefId = null;
  ContentBriefsState.activeBriefPayload = null;
  const readerWrap = document.getElementById("briefInlineReader");
  if (readerWrap) readerWrap.style.display = "none";
  renderContentBriefsList();
}

function _briefActionBadgeClass(action) {
  const a = String(action || "").toUpperCase();
  if (a.includes("DELETE")) return "delete";
  if (a.includes("NEW")) return "new";
  if (a.includes("REWRITE")) return "rewrite";
  if (a.includes("EXPAND")) return "expand";
  if (a.includes("TRIM") || a.includes("MERGE") || a.includes("MOVE")) return "trim";
  return "keep";
}

async function refreshContentBriefsBadge() {
  if (!State.activeTenant) {
    const badge = document.getElementById("contentBriefsBadge");
    if (badge) badge.style.display = "none";
    return;
  }
  try {
    const t = State.activeTenant;
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/content-briefs`);
    if (!res.ok) return;
    const data = await res.json();
    const total = Number(data.total_briefs || 0);
    const badge = document.getElementById("contentBriefsBadge");
    if (badge) {
      if (total > 0) {
        badge.textContent = formatNumber(total);
        badge.style.display = "inline-flex";
      } else {
        badge.style.display = "none";
      }
    }
  } catch (err) {
    // Non-blocking sidebar badge update
  }
}

async function loadContentBriefs() {
  initContentBriefsListeners();
  const listWrap = document.getElementById("briefsListContainer");
  const readerWrap = document.getElementById("briefInlineReader");
  if (!State.activeTenant) {
    if (listWrap) {
      listWrap.innerHTML = `<div class="brief-empty-state"><h4>${_tx("No Active Project Selected", "هیچ پروژه‌ای انتخاب نشده است")}</h4><p>${_tx("Create or select a project to inspect content briefs.", "برای مشاهده بریف‌های محتوایی، یک پروژه انتخاب یا ایجاد کنید.")}</p></div>`;
    }
    if (readerWrap) readerWrap.style.display = "none";
    return;
  }
  const t = State.activeTenant;
  if (listWrap) {
    listWrap.innerHTML = `<div class="brief-empty-state">${_tx("Loading content briefs...", "در حال بارگذاری بریف‌های محتوایی...")}</div>`;
  }

  try {
    const params = new URLSearchParams({
      category: ContentBriefsState.category || "articles",
    });
    if (ContentBriefsState.search) {
      params.set("search", ContentBriefsState.search);
    }

    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/content-briefs?${params.toString()}`);
    if (!res.ok) throw new Error("Failed to fetch briefs");
    const data = await res.json();

    ContentBriefsState.categories = data.categories || [];
    ContentBriefsState.briefs = data.briefs || [];

    const totalAll = Number(data.total_briefs || 0);
    ContentBriefsState.totalAll = totalAll;
    const totalBadge = document.getElementById("briefsTotalBadge");
    if (totalBadge) {
      totalBadge.textContent = _tx("{n} saved briefs", "{n} بریف ثبت‌شده", { n: formatNumber(totalAll) });
    }

    const btnAllZip = document.getElementById("btnDownloadAllBriefsZip");
    if (btnAllZip) {
      btnAllZip.disabled = totalAll === 0;
      btnAllZip.textContent = totalAll > 0
        ? _tx("Download All Briefs ({n} ZIP)", "دانلود همه بریف‌ها ({n} فایل ZIP)", { n: formatNumber(totalAll) })
        : _tx("Download All Briefs (ZIP)", "دانلود همه بریف‌ها (ZIP)");
    }

    const sideBadge = document.getElementById("contentBriefsBadge");
    if (sideBadge) {
      if (totalAll > 0) {
        sideBadge.textContent = formatNumber(totalAll);
        sideBadge.style.display = "inline-flex";
      } else {
        sideBadge.style.display = "none";
      }
    }

    renderContentBriefCategories();

    if (ContentBriefsState.activeBriefId && ContentBriefsState.briefs.some(b => b.brief_id === ContentBriefsState.activeBriefId)) {
      renderContentBriefsList();
      await openContentBrief(ContentBriefsState.activeBriefId, false);
    } else {
      ContentBriefsState.activeBriefId = null;
      ContentBriefsState.activeBriefPayload = null;
      if (readerWrap) readerWrap.style.display = "none";
      renderContentBriefsList();
    }
  } catch (err) {
    console.error("Error loading content briefs:", err);
    if (listWrap) {
      listWrap.innerHTML = `<div class="brief-empty-state"><h4>${_tx("Error loading content briefs", "خطا در دریافت بریف‌های محتوایی")}</h4><p>${_tx("Please try again.", "لطفاً دوباره تلاش کنید.")}</p></div>`;
    }
    if (readerWrap) readerWrap.style.display = "none";
  }
}

function _getLocalizedBriefCategoryLabel(cat) {
  if (!cat) return _tx("this section", "این بخش");
  const isFa = _isRtl();
  if (isFa) return cat.label_fa || cat.label_en || cat.label || cat.key;
  return cat.label_en || cat.label || cat.label_fa || cat.key;
}

function renderContentBriefCategories() {
  const cats = ContentBriefsState.categories || [];
  const totalAll = ContentBriefsState.totalAll || 0;
  cats.forEach(c => {
    const cntEl = document.getElementById(`briefCatCount-${c.key}`);
    if (cntEl) cntEl.textContent = formatNumber(c.count || 0);
    const btn = document.querySelector(`#briefCategoryTabs .btn-mode-tab[data-briefcat="${c.key}"]`);
    if (btn) {
      // Hide empty legacy/secondary tabs once a project has briefs unless actively selected
      const show = totalAll === 0 || (c.count || 0) > 0 || c.key === ContentBriefsState.category;
      btn.style.display = show ? "" : "none";
      const lblSpan = btn.querySelector("span[data-i18n]");
      if (lblSpan) lblSpan.textContent = `${_getLocalizedBriefCategoryLabel(c)} (`;
    }
  });

  // If the current category has 0 briefs while another category is populated, switch cleanly to the first populated one
  const activeCat = cats.find(c => c.key === ContentBriefsState.category);
  if (totalAll > 0 && activeCat && (activeCat.count || 0) === 0 && !ContentBriefsState.search) {
    const firstPop = cats.find(c => (c.count || 0) > 0);
    if (firstPop && firstPop.key !== ContentBriefsState.category) {
      ContentBriefsState.category = firstPop.key;
      return loadContentBriefs();
    }
  }

  document.querySelectorAll("#briefCategoryTabs .btn-mode-tab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.briefcat === ContentBriefsState.category);
  });

  const descEl = document.getElementById("briefCategoryDesc");
  if (descEl && activeCat) {
    descEl.textContent = _isRtl()
      ? (activeCat.description || activeCat.description_fa || "")
      : (activeCat.description_en || activeCat.description || "");
  }

  const btnCatZip = document.getElementById("btnDownloadCategoryBriefsZip");
  if (btnCatZip) {
    const visibleCount = (ContentBriefsState.briefs || []).length;
    btnCatZip.disabled = visibleCount === 0;
    const scopeLabel = ContentBriefsState.search
      ? _tx("Filtered Results", "نتایج فیلترشده")
      : _tx("This Category", "این دسته");
    btnCatZip.textContent = visibleCount > 0
      ? _tx("Download {scope} ({n} ZIP)", "دانلود کلی {scope} ({n} فایل ZIP)", { scope: scopeLabel, n: formatNumber(visibleCount) })
      : _tx("Download Category (0 files)", "دانلود کلی این دسته (۰ فایل)");
  }
}

function renderContentBriefsList() {
  const container = document.getElementById("briefsListContainer");
  if (!container) return;

  const items = ContentBriefsState.briefs || [];
  const activeCat = (ContentBriefsState.categories || []).find(c => c.key === ContentBriefsState.category);
  const catLabel = _getLocalizedBriefCategoryLabel(activeCat);

  if (items.length === 0) {
    const emptyMsg = ContentBriefsState.search
      ? _tx('No briefs matching "{q}" found in "{cat}".', 'هیچ بریفی با عبارت «{q}» در بخش «{cat}» یافت نشد.', { q: escapeHtml(ContentBriefsState.search), cat: escapeHtml(catLabel) })
      : _tx('No briefs saved in "{cat}" yet', 'هنوز بریفی در بخش «{cat}» ثبت نشده است', { cat: escapeHtml(catLabel) });
    container.innerHTML = `
      <div class="brief-empty-state">
        <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
          <polyline points="14 2 14 8 20 8"></polyline>
        </svg>
        <h4>${emptyMsg}</h4>
        <p>${_tx("Page briefs for this category will appear here once generated so you can inspect them inline or export writer-ready Word (.docx) files.", "بریف‌های صفحات این دسته پس از تکمیل در همین بخش نمایش داده می‌شوند تا بتوانید مستقیماً در پنل مطالعه کنید یا فایل Word مخصوص نویسنده بسازید.")}</p>
      </div>
    `;
    return;
  }

  const isFa = _isRtl();
  container.innerHTML = `<div class="brief-list-grid">` + items.map(item => {
    const isActive = item.brief_id === ContentBriefsState.activeBriefId;
    let decodedUrl = item.target_url || "";
    try { decodedUrl = decodeURI(decodedUrl); } catch (e) {}
    const typeBadge = isFa ? (item.brief_type_label_fa || item.brief_type) : (item.brief_type_label_en || item.brief_type);
    const statusBadge = isFa ? (item.status_label_fa || item.status) : (item.status_label_en || item.status);

    return `
      <article class="brief-card ${isActive ? "active" : ""}" data-brief-id="${escapeHtml(item.brief_id)}">
        <div class="brief-card-main">
          <div class="brief-card-head">
            <div class="brief-card-title">${escapeHtml(item.title)}</div>
            <span class="badge-status optimize">${escapeHtml(typeBadge)}</span>
            <span class="badge-status active">${escapeHtml(statusBadge)}</span>
            <span class="badge-status high">${escapeHtml(item.priority || "HIGH")}</span>
          </div>

          <div class="brief-card-url">
            <span dir="ltr" style="unicode-bidi:plaintext;">${escapeHtml(decodedUrl)}</span>
          </div>

          <div class="brief-card-meta">
            <span>${_tx("Primary keyword:", "کلمه اصلی:")} <strong>${escapeHtml(item.primary_keyword)}</strong></span>
            <span>${_tx("16m Impressions:", "ایمپرشن ۱۶ماهه:")} <strong>${formatNumber(item.impressions_16m || 0)}</strong></span>
            <span>${_tx("Clicks:", "کلیک:")} <strong>${formatNumber(item.clicks_16m || 0)}</strong></span>
            ${item.avg_position ? `<span>${_tx("Position:", "رتبه:")} <strong>${formatDecimal(item.avg_position, 1)}</strong></span>` : ""}
          </div>
        </div>

        <div class="brief-card-actions">
          <button type="button" class="btn btn-secondary btn-sm btn-open-brief" data-brief-id="${escapeHtml(item.brief_id)}">
            ${isActive ? _tx("Close Brief ×", "بستن بریف ×") : _tx("View Brief", "مشاهده بریف")}
          </button>
          <button type="button" class="btn btn-secondary btn-sm btn-dl-brief-docx" data-brief-id="${escapeHtml(item.brief_id)}">
            ${_tx("Download Word (.docx)", "دانلود Word (.docx)")}
          </button>
        </div>
      </article>
    `;
  }).join("") + `</div>`;

  container.querySelectorAll(".brief-card").forEach(card => {
    card.addEventListener("click", (e) => {
      if (e.target.closest("button, a")) return;
      const id = card.dataset.briefId;
      if (id && id === ContentBriefsState.activeBriefId) {
        closeContentBrief();
      } else {
        openContentBrief(id, true);
      }
    });
  });

  container.querySelectorAll(".btn-open-brief").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const id = btn.dataset.briefId;
      if (id && id === ContentBriefsState.activeBriefId) {
        closeContentBrief();
      } else {
        openContentBrief(id, true);
      }
    });
  });

  container.querySelectorAll(".btn-dl-brief-docx").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      generateAndDownloadBriefDocx(btn.dataset.briefId);
    });
  });
}

async function openContentBrief(briefId, scrollIntoView = false) {
  if (!briefId || !State.activeTenant) return;
  const t = State.activeTenant;
  const readerWrap = document.getElementById("briefInlineReader");
  const contentEl = document.getElementById("briefReaderContent");

  if (ContentBriefsState.activeBriefId !== briefId) {
    ContentBriefsState.viewMode = "seo";
  }
  ContentBriefsState.activeBriefId = briefId;
  renderContentBriefsList();

  if (readerWrap) readerWrap.style.display = "block";
  if (contentEl) {
    contentEl.innerHTML = `<div class="brief-empty-state">${_tx("Loading brief details...", "در حال دریافت جزئیات بریف...")}</div>`;
  }

  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/content-briefs/${encodeURIComponent(briefId)}`);
    if (!res.ok) throw new Error("Failed to load brief detail");
    const data = await res.json();
    ContentBriefsState.activeBriefPayload = data;
    renderBriefReader();
    if (scrollIntoView && readerWrap) {
      readerWrap.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  } catch (err) {
    console.error("Error loading brief detail:", err);
    if (contentEl) {
      contentEl.innerHTML = `<div class="brief-empty-state"><h4>${_tx("Error loading brief", "خطا در بارگذاری بریف")}</h4><p>${_tx("Unable to retrieve brief payload.", "اطلاعات این بریف قابل دریافت نیست.")}</p></div>`;
    }
  }
}

function _briefIsLanding(brief) {
  return Boolean(brief && (brief.landing_brief || (brief.category && brief.category !== "articles")));
}

function renderBriefReader() {
  const payload = ContentBriefsState.activeBriefPayload;
  if (!payload || !payload.brief) return;

  const isFa = _isRtl();
  const brief = payload.brief;
  const isLandingBrief = _briefIsLanding(brief);
  const writer = brief.writer_brief || {};
  const landing = brief.landing_brief || {};
  const landingId = landing.page_identity || {};
  const seo = brief.seo_analysis || {};
  const metrics = brief.metrics_snapshot || {};

  let decodedUrl = brief.target_url || "";
  try { decodedUrl = decodeURI(decodedUrl); } catch (e) {}

  const titleEl = document.getElementById("briefReaderTitle");
  const urlEl = document.getElementById("briefReaderUrl");
  const badgesEl = document.getElementById("briefReaderBadges");
  const docxBadge = document.getElementById("briefDocxStatusBadge");
  const copyBtn = document.getElementById("btnCopyWriterBriefText");
  const docxBtn = document.getElementById("btnGenerateDownloadDocx");
  const sec2Tab = document.querySelector('.brief-mode-btn[data-bmode="writer"]');

  if (titleEl) {
    titleEl.textContent = brief.title || landingId.primary_keyword || writer.primary_keyword || _tx("Content Brief", "بریف محتوایی");
  }
  if (urlEl) {
    urlEl.href = brief.target_url || "#";
    urlEl.innerHTML = `<span dir="ltr" style="unicode-bidi:plaintext;">${escapeHtml(decodedUrl)}</span> ↗`;
  }
  if (badgesEl) {
    const typeLbl = isFa ? (brief.brief_type_label_fa || brief.brief_type) : (brief.brief_type_label_en || brief.brief_type);
    const catLbl = isFa ? (brief.category_label_fa || brief.category) : (brief.category_label_en || brief.category);
    const stLbl = isFa ? (brief.status_label_fa || brief.status) : (brief.status_label_en || brief.status);
    badgesEl.innerHTML = `
      <span class="badge-status optimize">${escapeHtml(typeLbl)}</span>
      <span class="badge-status active">${escapeHtml(catLbl)}</span>
      <span class="badge-status high">${escapeHtml(stLbl)}</span>
      ${(brief.data_provenance || []).map(p => getProvenanceHtml(p)).join("")}
    `;
  }
  if (sec2Tab) {
    sec2Tab.textContent = isLandingBrief
      ? _tx("Landing Writer Brief (Section 2)", "بریف نویسنده لندینگ (بخش ۲)")
      : _tx("Writer Brief (Section 2)", "بریف مخصوص نویسنده (بخش ۲)");
  }
  if (copyBtn) {
    copyBtn.textContent = isLandingBrief
      ? _tx("Copy Landing Writer Brief", "کپی بریف نویسنده لندینگ")
      : _tx("Copy Writer Text", "کپی متن نویسنده");
  }
  if (docxBtn && !docxBtn.disabled) {
    docxBtn.textContent = isLandingBrief
      ? _tx("Generate & Download Landing Word (.docx)", "ساخت و دانلود فایل Word لندینگ (.docx)")
      : _tx("Generate & Download Writer Word (.docx)", "ساخت و دانلود فایل Word نویسنده (.docx)");
  }
  if (docxBadge) {
    if (payload.docx_generated) {
      const kb = Math.max(1, Math.round((payload.docx_size_bytes || 0) / 1024));
      docxBadge.className = "badge-status active";
      docxBadge.textContent = _tx("Word Ready ({kb} KB)", "فایل Word آماده ({kb} کیلوبایت)", { kb: formatNumber(kb) });
    } else {
      docxBadge.className = "badge-status";
      docxBadge.textContent = isLandingBrief
        ? _tx("Ready to generate landing Word file", "آماده تولید فایل Word لندینگ")
        : _tx("Ready to generate writer Word file", "آماده تولید فایل Word نویسنده");
    }
  }

  document.querySelectorAll(".brief-mode-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.bmode === ContentBriefsState.viewMode);
  });

  const contentEl = document.getElementById("briefReaderContent");
  if (!contentEl) return;

  const mode = ContentBriefsState.viewMode || "seo";
  let html = "";

  if (mode === "seo" || mode === "full") {
    html += renderBriefSeoSectionHtml(brief, seo, metrics);
  }
  if (mode === "writer" || mode === "full") {
    html += isLandingBrief ? renderBriefLandingSectionHtml(brief, landing) : renderBriefWriterSectionHtml(brief, writer);
  }

  contentEl.innerHTML = html;

  contentEl.querySelectorAll("[data-copy-text]").forEach(btn => {
    btn.addEventListener("click", () => {
      const txt = btn.getAttribute("data-copy-text") || "";
      navigator.clipboard.writeText(txt).then(() => {
        showToast(_tx("Copied to clipboard.", "در کلیپ‌بورد کپی شد."));
      }).catch(() => showToast(_tx("Copy failed.", "خطا در کپی متن."), "error"));
    });
  });
}

function _cleanBroadSearchIntent(rawIntent) {
  const txt = String(rawIntent || "").trim();
  if (!txt) return _tx("Informational", "اطلاعاتی (Informational)");
  if (txt.includes("تراکنشی") || txt.includes("Transactional")) return _tx("Transactional / Local Service", "تراکنشی / خدماتی محلی (Transactional)");
  if (txt.includes("راهنمای خرید") || txt.includes("خرید")) return _tx("Informational / Buying Guide", "اطلاعاتی / راهنمای خرید (Informational)");
  if (txt.includes("تجاری") || txt.includes("خدماتی") || txt.includes("Commercial")) return _tx("Commercial / Service", "تجاری / خدماتی (Commercial)");
  if (txt.includes("اطلاعاتی") || txt.includes("Informational")) return _tx("Informational", "اطلاعاتی (Informational)");
  return txt.split("همراه")[0].trim();
}

function _cleanPageType(rawType) {
  const txt = String(rawType || "").trim();
  if (!txt || txt.includes("مقاله وبلاگ")) return _tx("Blog Article", "مقاله وبلاگ");
  return txt;
}

function _stripUrlsForAntiOverlap(rawText) {
  return String(rawText || "")
    .replace(/\s*\(?\s*https?:\/\/[^\s)]+\s*\)?/gi, "")
    .replace(/\s*\(?\s*\/[^\s)]+\/\s*\)?/gi, "")
    .replace(/^[\s—\-·]+|[\s—\-·]+$/g, "")
    .trim();
}

function renderBriefWriterSectionHtml(brief, writer) {
  const pf = writer.page_facts || {};
  const seoMeta = writer.seo_metadata || {};

  const primaryKw = pf.primary_keyword || writer.primary_keyword || "-";
  const secKws = pf.secondary_keywords || writer.secondary_keywords || [];
  const titleVal = pf.seo_title || seoMeta.seo_title || "";
  const metaVal = pf.meta_description || seoMeta.meta_description || "";
  const h1Val = pf.h1 || seoMeta.h1 || "";
  const rawPageUrl = pf.url_slug || brief.target_url || "-";
  const slugDisplay = _formatDisplayUrl(rawPageUrl);

  const pageFactsRows = [
    { label: _tx("Page Type", "نوع صفحه"), val: _cleanPageType(pf.page_type || (_isRtl() ? brief.brief_type_label_fa : brief.brief_type_label_en) || _tx("Blog Article", "مقاله وبلاگ")) },
    { label: _tx("Primary Keyword", "کلمه کلیدی اصلی"), val: primaryKw, bold: true },
    { label: _tx("Secondary Keywords", "کلمات کلیدی فرعی"), val: secKws.join(" · ") || "-" },
    { label: "SEO Title", val: titleVal, copy: titleVal, bold: true },
    { label: "Meta Description", val: metaVal, copy: metaVal },
    { label: _tx("H1 (Main Heading)", "H1 (تیتر اصلی صفحه)"), val: h1Val, copy: h1Val, bold: true },
    { label: _tx("Page URL", "آدرس صفحه (URL)"), val: slugDisplay, rawUrl: rawPageUrl, copy: /^https?:\/\//i.test(rawPageUrl) ? slugDisplay : "", ltr: true },
    { label: _tx("Search Intent", "نیت جستجو (Search Intent)"), val: _cleanBroadSearchIntent(pf.search_intent || writer.search_intent_closing || "") },
    { label: _tx("Target Readers", "مخاطبان هدف (Readers)"), val: pf.readers || "-" },
  ];

  const pageFactsTableHtml = pageFactsRows.map(r => `
    <tr>
      <td style="width:210px;"><strong>${escapeHtml(r.label)}</strong></td>
      <td>${r.ltr ? (/^https?:\/\//i.test(r.rawUrl || "") ? _renderClickableUrlHtml(r.rawUrl, false) : `<bdi dir="ltr">${escapeHtml(r.val)}</bdi>`) : (r.bold ? `<strong>${escapeHtml(r.val)}</strong>` : escapeHtml(r.val))}</td>
      <td style="width:74px; text-align:center;">
        ${r.copy ? `<button type="button" class="btn btn-secondary btn-xs" data-copy-text="${escapeHtml(r.copy)}">${_tx("Copy", "کپی")}</button>` : "-"}
      </td>
    </tr>
  `).join("");

  const outlineSections = (writer.outline_sections || []).filter(sec => {
    const h = String(sec.heading || "").trim();
    return !(h.startsWith("H1 ") || h.startsWith("H1—") || h.startsWith("H1 —"));
  });
  const outlineHtml = outlineSections.length > 0 ? outlineSections.map(sec => {
    const rawH = String(sec.heading || "").trim();
    const isIntro = rawH.includes("Intro") || rawH.startsWith("مقدمه");
    const cleanH = isIntro ? _tx("Introduction", "مقدمه") : rawH;
    const hasTable = !!(sec.embedded_table && (sec.embedded_table.rows || []).length > 0);
    const bulletsHtml = (isIntro || hasTable) ? (sec.bullets || []).map(b => `<li>${escapeHtml(b)}</li>`).join("") : "";
    let tableHtml = "";
    if (hasTable) {
      const emb = sec.embedded_table;
      const embTitle = String(emb.title || "").trim();
      tableHtml = `
        <div style="margin-top:10px;">
          ${embTitle ? `<div style="font-size:0.84rem; font-weight:700; color:var(--text-main); margin-bottom:6px;">${escapeHtml(embTitle)}</div>` : ""}
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr>${(emb.columns || []).map(c => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
              <tbody>${(emb.rows || []).map(r => `<tr>${r.map(cell => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      `;
    }
    return `
      <div class="brief-instruction-card" style="padding:${(bulletsHtml || tableHtml) ? "12px 14px" : "8px 14px"};">
        <div class="brief-instruction-head">
          <strong>${(_isRtl() && /^[A-Za-z]/.test(cleanH)) ? "\u200f" : ""}${escapeHtml(cleanH)}${sec.action ? ` - [${escapeHtml(sec.action)}]` : ""}</strong>
        </div>
        ${bulletsHtml ? `<ul class="brief-list" style="margin-top:6px;">${bulletsHtml}</ul>` : ""}
        ${tableHtml}
      </div>
    `;
  }).join("") : (writer.section_instructions || []).map(sec => `
    <div class="brief-instruction-card" style="padding:8px 14px;">
      <div class="brief-instruction-head"><strong>${escapeHtml(sec.heading)}</strong></div>
    </div>
  `).join("");

  const faqsHtml = (writer.faqs || []).map(f => {
    const q = (typeof f === "string" ? f : (f.question || "")).trim().replace(/:+$/, "").trim();
    return q ? `<li>${escapeHtml(q)}</li>` : "";
  }).join("");

  const unifiedLinkRows = [];
  (writer.internal_links_to_add || []).forEach(l => {
    unifiedLinkRows.push({
      displayAnchor: l.anchor_text || "",
      copyAnchor: l.anchor_text || "",
      dest: l.destination || "",
      status: _tx("New Link (Add)", "لینک جدید (افزودن)"),
    });
  });
  (writer.internal_links_to_keep || []).forEach(l => {
    unifiedLinkRows.push({
      displayAnchor: l.anchor_text || "",
      copyAnchor: l.anchor_text || "",
      dest: l.destination || "",
      status: _tx("Keep Existing Link", "حفظ لینک موجود"),
    });
  });
  (writer.internal_links_to_edit || []).forEach(l => {
    const newA = (l.new_anchor || l.anchor_text || "").trim();
    if (!newA) return;
    unifiedLinkRows.push({
      displayAnchor: newA,
      copyAnchor: newA,
      dest: l.destination || "",
      status: _tx("Edit Link", "ویرایش لینک"),
    });
  });

  const unifiedLinksTableHtml = unifiedLinkRows.map(r => `
    <tr>
      <td>
        <div class="brief-anchor-cell">
          <strong>${escapeHtml(r.displayAnchor)}</strong>
          ${r.copyAnchor ? `<button type="button" class="btn btn-secondary btn-xs brief-copy-btn" data-copy-text="${escapeHtml(r.copyAnchor)}">${_tx("Copy Anchor", "کپی انکر")}</button>` : ""}
        </div>
      </td>
      <td>${_renderClickableUrlHtml(r.dest, true)}</td>
      <td style="width:140px;"><span class="brief-mono-status">${escapeHtml(r.status)}</span></td>
    </tr>
  `).join("");

  const overlapHtml = (writer.do_not_overlap_with || [])
    .map(x => _stripUrlsForAntiOverlap(x))
    .filter(Boolean)
    .map(x => `<li>${escapeHtml(x)}</li>`)
    .join("");

  let secIdx = 1;
  const secFactsTitle = `${formatNumber(secIdx++)}. ${_tx("Page Facts & Execution Guide", "مشخصات صفحه و راهنمای اجرا")}`;
  const secOutlineTitle = `${formatNumber(secIdx++)}. ${_tx("Heading Structure", "ساختار هدینگ‌ها")}`;
  const secFaqTitle = faqsHtml ? `${formatNumber(secIdx++)}. ${_tx("Frequently Asked Questions (FAQs)", "سوالات متداول (FAQs)")}` : "";
  const secLinksTitle = unifiedLinksTableHtml ? `${formatNumber(secIdx++)}. ${_tx("Internal Linking", "لینک‌سازی داخلی")}` : "";
  const secOverlapTitle = overlapHtml ? `${formatNumber(secIdx++)}. ${_tx("Do Not Overlap With These Pages", "تداخل ممنوع با این صفحات")}` : "";

  return `<div class="brief-writer-monochrome">
    <div class="brief-section-divider">${_tx("Section 2 — Writer Execution Brief", "بخش ۲ — بریف اجرایی نویسنده")}</div>

    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${escapeHtml(secFactsTitle)}</span>
      </div>
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Field", "فیلد")}</th>
              <th>${_tx("Value & Guidance", "مقدار و راهنما")}</th>
              <th style="width:74px; text-align:center;">${_tx("Copy", "کپی")}</th>
            </tr>
          </thead>
          <tbody>${pageFactsTableHtml}</tbody>
        </table>
      </div>
    </div>

    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${escapeHtml(secOutlineTitle)}</span>
      </div>
      ${outlineHtml}
    </div>

    ${faqsHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${escapeHtml(secFaqTitle)}</span>
      </div>
      <ul class="brief-list">${faqsHtml}</ul>
    </div>` : ""}

    ${unifiedLinksTableHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${escapeHtml(secLinksTitle)}</span>
      </div>
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Anchor Text", "انکرتکست")}</th>
              <th>${_tx("Target Page (Click & Copy)", "صفحه مقصد واقعی (کلیک و کپی)")}</th>
              <th style="width:140px;">${_tx("Status", "وضعیت")}</th>
            </tr>
          </thead>
          <tbody>${unifiedLinksTableHtml}</tbody>
        </table>
      </div>
    </div>` : ""}

    ${overlapHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${escapeHtml(secOverlapTitle)}</span>
      </div>
      <ul class="brief-list">${overlapHtml}</ul>
    </div>` : ""}
  </div>`;
}

function renderBriefLandingSectionHtml(brief, lb) {
  const idSpec = lb.page_identity || lb.page_facts || {};
  const rawPageUrl = idSpec.url_slug || brief.target_url || "-";
  const slugDisplay = _formatDisplayUrl(rawPageUrl);
  const secKws = idSpec.secondary_keywords || lb.secondary_keywords || [];

  const identityRows = [
    { label: _tx("Page Type", "نوع صفحه"), val: idSpec.page_type || (_isRtl() ? brief.brief_type_label_fa : brief.brief_type_label_en) || _tx("Service Landing (Transactional)", "لندینگ خدمات (تراکنشی)") },
    { label: _tx("Primary Keyword", "کلمه کلیدی اصلی"), val: idSpec.primary_keyword || "-", bold: true },
    { label: _tx("Secondary Keywords", "کلمات کلیدی فرعی"), val: secKws.join(" · ") || "-" },
    { label: "SEO Title", val: idSpec.seo_title || "", copy: idSpec.seo_title || "", bold: true },
    { label: "Meta Description", val: idSpec.meta_description || "", copy: idSpec.meta_description || "" },
    { label: _tx("H1 (Main Heading)", "H1 (تیتر اصلی صفحه)"), val: idSpec.h1 || "", copy: idSpec.h1 || "", bold: true },
    { label: _tx("Page URL", "آدرس صفحه (URL)"), val: slugDisplay, rawUrl: rawPageUrl, copy: /^https?:\/\//i.test(rawPageUrl) ? slugDisplay : "", ltr: true },
    { label: _tx("Search Intent", "نیت کاربر (Intent)"), val: idSpec.search_intent || idSpec.commercial_intent || "-" },
    { label: _tx("Target Word Count", "حجم کل هدف"), val: idSpec.total_word_count || idSpec.content_density_rule || "-", bold: true },
  ];

  const identityTableHtml = identityRows.map(r => `
    <tr>
      <td style="width:200px;"><strong>${escapeHtml(r.label)}</strong></td>
      <td>${r.ltr ? (/^https?:\/\//i.test(r.rawUrl || "") ? _renderClickableUrlHtml(r.rawUrl, false) : `<bdi dir="ltr">${escapeHtml(r.val)}</bdi>`) : (r.bold ? `<strong>${escapeHtml(r.val)}</strong>` : escapeHtml(r.val))}</td>
      <td style="width:74px; text-align:center;">
        ${r.copy ? `<button type="button" class="btn btn-secondary btn-xs" data-copy-text="${escapeHtml(r.copy)}">${_tx("Copy", "کپی")}</button>` : "-"}
      </td>
    </tr>
  `).join("");

  const rules = lb.writing_rules || {};
  const ruleDefs = [
    { key: "must_say", title: _tx("Must Include", "چی رو حتماً باید بگی") },
    { key: "must_not_say", title: _tx("Must Avoid", "چی رو نباید بگی") },
    { key: "how_to_write", title: _tx("Tone & Style Guide", "چجوری باید بنویسی") },
    { key: "how_not_to_write", title: _tx("Writing Anti-Patterns", "چجوری ننویسی") },
  ];
  const rulesCardsHtml = ruleDefs
    .filter(def => (rules[def.key] || []).length > 0)
    .map(def => `
      <div class="brief-rule-card">
        <h4>${escapeHtml(def.title)}</h4>
        <ul class="brief-list">${(rules[def.key] || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
      </div>
    `).join("");

  const sections = lb.sections || lb.page_blocks || [];
  const sectionsHtml = sections.map((sec, idx) => {
    const topic = sec.topic || sec.title || "";
    const headingTxt = sec.heading || sec.html_heading || "";
    const goalTxt = sec.goal || sec.conversion_goal || "";
    const wcTxt = sec.word_count || sec.word_budget || "";
    const pointsHtml = (sec.what_to_write || sec.copy_guidance || []).map(p => `<li>${escapeHtml(p)}</li>`).join("");

    const cta = sec.cta || null;
    const hasCta = Boolean(cta && cta.has_cta);
    let ctaHtml = "";
    if (hasCta) {
      const place = cta.placement ? `<strong>${_tx("CTA Placement:", "محل درج کال تو اکشن:")}</strong> ${escapeHtml(cta.placement)}` : "";
      const copyPart = cta.copy ? `<div style="margin-top:4px;"><strong>${_tx("Suggested CTA Copy:", "متن پیشنهادی:")}</strong> ${escapeHtml(cta.copy)}</div>` : "";
      ctaHtml = `<div class="brief-cta-inline">${place}${copyPart}</div>`;
    }

    let tableHtml = "";
    const emb = sec.embedded_table;
    if (emb && (emb.rows || []).length > 0) {
      tableHtml = `
        <div style="margin-top:10px;">
          ${emb.title ? `<div style="font-size:0.84rem; font-weight:700; color:var(--text-main); margin-bottom:6px;">${escapeHtml(emb.title)}</div>` : ""}
          <div class="table-responsive">
            <table class="data-table">
              <thead><tr>${(emb.columns || []).map(c => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
              <tbody>${(emb.rows || []).map(r => `<tr>${r.map(cell => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      `;
    }

    return `
      <div class="brief-landing-block-card">
        <div class="brief-instruction-head">
          <strong>${_tx("Section {n}", "سکشن {n}", { n: formatNumber(idx + 1) })} — ${escapeHtml(topic)}</strong>
        </div>
        <div class="brief-landing-block-meta">
          ${headingTxt ? `<span class="brief-landing-pill">${escapeHtml(headingTxt)}</span>` : ""}
          ${wcTxt ? `<span class="brief-landing-pill">${_tx("Words:", "تعداد کلمه:")} ${escapeHtml(wcTxt)}</span>` : ""}
          <span class="brief-landing-pill">${hasCta ? _tx("Includes CTA", "دارای کال تو اکشن") : _tx("No CTA", "بدون کال تو اکشن")}</span>
        </div>
        ${goalTxt ? `<div class="brief-landing-kv"><strong>${_tx("Section Goal:", "هدف سکشن:")}</strong> ${escapeHtml(goalTxt)}</div>` : ""}
        ${pointsHtml ? `<div class="brief-landing-kv"><strong>${_tx("What to Write:", "چه بنویسی:")}</strong></div><ul class="brief-list" style="margin-top:4px;">${pointsHtml}</ul>` : ""}
        ${tableHtml}
        ${ctaHtml}
      </div>
    `;
  }).join("");

  const faqsRowsHtml = (lb.faqs || []).map(f => {
    if (typeof f === "string") {
      const q = f.trim().replace(/:+$/, "").trim();
      return q ? `<tr><td><strong>${escapeHtml(q)}</strong></td><td>-</td></tr>` : "";
    }
    const q = String(f.question || "").trim().replace(/:+$/, "").trim();
    if (!q) return "";
    const hint = f.answer_hint || f.answer_guidance || "-";
    return `
      <tr>
        <td style="width:42%;">
          <div class="brief-anchor-cell">
            <strong>${escapeHtml(q)}</strong>
            <button type="button" class="btn btn-secondary btn-xs brief-copy-btn" data-copy-text="${escapeHtml(q)}">${_tx("Copy", "کپی")}</button>
          </div>
        </td>
        <td>${escapeHtml(hint)}</td>
      </tr>
    `;
  }).join("");

  const linksObj = lb.internal_links || lb.internal_link_architecture || {};
  const _renderLinkGroupRows = (arr, fallbackRole) => (arr || []).map(l => `
    <tr>
      <td>
        <div class="brief-anchor-cell">
          <strong>${escapeHtml(l.anchor_text || "")}</strong>
          ${l.anchor_text ? `<button type="button" class="btn btn-secondary btn-xs brief-copy-btn" data-copy-text="${escapeHtml(l.anchor_text)}">${_tx("Copy", "کپی")}</button>` : ""}
        </div>
      </td>
      <td>${_renderClickableUrlHtml(l.destination || "", true)}</td>
      <td style="width:150px;"><span class="brief-mono-status">${escapeHtml(l.status_label || fallbackRole)}</span></td>
    </tr>
  `).join("");

  const convLinksRows = _renderLinkGroupRows(linksObj.conversion_and_sibling || linksObj.conversion_and_sibling_links, _tx("Landing / Conversion Page", "لندینگ / صفحه تبدیل"));
  const brandRows = _renderLinkGroupRows(linksObj.brand_pages || linksObj.child_brand_grid, _tx("Sub-Page Landing", "لندینگ زیرصفحه"));
  const relatedLandingRows = _renderLinkGroupRows(linksObj.related_landings, _tx("Related Landing", "لندینگ مرتبط"));

  const overlapHtml = (lb.do_not_overlap_with || [])
    .map(x => _stripUrlsForAntiOverlap(x))
    .filter(Boolean)
    .map(x => `<li>${escapeHtml(x)}</li>`)
    .join("");

  let secIdx = 1;
  return `<div class="brief-writer-monochrome">
    <div class="brief-section-divider">${_tx("Section 2 — Landing Page Writer Brief", "بخش ۲ — بریف نوشتن صفحه لندینگ (خلاصه و ویژه نویسنده)")}</div>

    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Page Specifications", "مشخصات صفحه")}</span>
        <span class="brief-landing-pill">${_tx("Landing Standard", "استاندارد لندینگ نویسنده")} ${escapeHtml(lb.brief_standard_version || "landing-2.1")}</span>
      </div>
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Field", "فیلد")}</th>
              <th>${_tx("Value", "مقدار")}</th>
              <th style="width:74px; text-align:center;">${_tx("Copy", "کپی")}</th>
            </tr>
          </thead>
          <tbody>${identityTableHtml}</tbody>
        </table>
      </div>
    </div>

    ${rulesCardsHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Editorial Rules for Landing Copy", "الزامات محتوایی صفحه لندینگ برای نویسنده")}</span>
      </div>
      <div class="brief-rules-grid">${rulesCardsHtml}</div>
    </div>` : ""}

    ${sectionsHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Section Structure, Word Budgets & CTAs", "ساختار سکشن‌ها، تعداد کلمه و محل کال تو اکشن")}</span>
      </div>
      ${sectionsHtml}
    </div>` : ""}

    ${faqsRowsHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Frequently Asked Questions (FAQs)", "سوالات متداول (FAQs)")}</span>
      </div>
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Question", "سوال")}</th>
              <th>${_tx("Key Answer Hint", "نکته کلیدی پاسخ")}</th>
            </tr>
          </thead>
          <tbody>${faqsRowsHtml}</tbody>
        </table>
      </div>
    </div>` : ""}

    ${(convLinksRows || brandRows || relatedLandingRows) ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Internal Linking (Landing & Conversion Pages Only)", "لینک‌سازی داخلی (فقط به صفحات لندینگ و ثبت سفارش)")}</span>
      </div>
      ${convLinksRows ? `
      <div style="font-size:0.85rem; font-weight:700; margin-bottom:6px;">${_tx("A) Conversion & Sibling Landings", "الف) لینک‌های ثبت سفارش و لندینگ هم‌خانواده")}</div>
      <div class="table-responsive" style="margin-bottom:12px;">
        <table class="data-table">
          <thead><tr><th>${_tx("Anchor Text", "انکرتکست")}</th><th>${_tx("Target URL", "آدرس مقصد")}</th><th>${_tx("Placement", "محل درج")}</th></tr></thead>
          <tbody>${convLinksRows}</tbody>
        </table>
      </div>` : ""}
      ${brandRows ? `
      <div style="font-size:0.85rem; font-weight:700; margin-bottom:6px;">${_tx("B) Specialized Child Landing Links", "ب) لینک لندینگ‌ها و زیرصفحات تخصصی")}</div>
      <div class="table-responsive" style="margin-bottom:${relatedLandingRows ? "12px" : "0"};">
        <table class="data-table">
          <thead><tr><th>${_tx("Anchor Text", "انکرتکست")}</th><th>${_tx("Target URL", "آدرس مقصد")}</th><th>${_tx("Placement", "محل درج")}</th></tr></thead>
          <tbody>${brandRows}</tbody>
        </table>
      </div>` : ""}
      ${relatedLandingRows ? `
      <div style="font-size:0.85rem; font-weight:700; margin-bottom:6px;">${_tx("Related Landings", "لندینگ‌های مرتبط")}</div>
      <div class="table-responsive">
        <table class="data-table">
          <thead><tr><th>${_tx("Anchor Text", "انکرتکست")}</th><th>${_tx("Target URL", "آدرس مقصد")}</th><th>${_tx("Placement", "محل درج")}</th></tr></thead>
          <tbody>${relatedLandingRows}</tbody>
        </table>
      </div>` : ""}
    </div>` : ""}

    ${overlapHtml ? `
    <div class="brief-block">
      <div class="brief-block-header">
        <span class="brief-block-title">${formatNumber(secIdx++)}. ${_tx("Do Not Overlap With These Pages", "تداخل ممنوع با این صفحات")}</span>
      </div>
      <ul class="brief-list">${overlapHtml}</ul>
    </div>` : ""}
  </div>`;
}

function renderBriefSeoSectionHtml(brief, seo, metrics) {
  const snapshot = seo.current_page_snapshot || {};
  const opts = seo.optimizations || {};
  const tmDiag = seo.title_meta_diagnosis || {};
  const overflow = seo.overflow_requirements || {};
  const linkContainer = seo.link_audit || brief.landing_brief?.internal_link_architecture || brief.writer_brief || {};
  const gscTables = seo.gsc_tables || {};
  const uxAudit = seo.customer_journey_ux_audit || {};

  const gscRows = (seo.gsc_queries || []).map(q => `
    <tr>
      <td><strong>${escapeHtml(q.query)}</strong></td>
      <td>${formatNumber(q.impressions)}</td>
      <td>${formatNumber(q.clicks)}</td>
      <td>${formatDecimal(q.ctr_pct, 1)}${_pctSym()}</td>
      <td>${formatDecimal(q.position, 1)}</td>
      <td><span class="badge-status optimize">${escapeHtml(q.tag)}</span></td>
    </tr>
  `).join("");

  const kwVolRows = (seo.keyword_volumes || []).map(kv => `
    <tr>
      <td><strong>${escapeHtml(kv.keyword)}</strong></td>
      <td>${kv.monthly_volume != null ? formatNumber(kv.monthly_volume) : "—"}</td>
      <td>${getProvenanceHtml(kv.provenance || "THIRD_PARTY_ESTIMATE")}</td>
      <td>${escapeHtml(kv.source || "-")}</td>
    </tr>
  `).join("");

  const seoLinkEdits = (linkContainer.internal_links_to_edit || []).map(l => `
    <li>
      <strong>${escapeHtml(l.current_anchor || "-")}</strong> ${_isRtl() ? "←" : "→"} <strong>${_isRtl() ? `«${escapeHtml(l.new_anchor || "")}»` : `"${escapeHtml(l.new_anchor || "")}"`}</strong>
      ${l.current_raw_href ? `(<code dir="ltr">${escapeHtml(l.current_raw_href)}</code>)` : ""}
      ${l.reason ? ` — ${escapeHtml(l.reason)}` : ""}
    </li>
  `).join("");

  const seoLinkRemovals = (linkContainer.internal_links_to_remove || []).map(l => `
    <li>
      <strong>${_isRtl() ? `«${escapeHtml(l.anchor_text || l.current_anchor || "-")}»` : `"${escapeHtml(l.anchor_text || l.current_anchor || "-")}"`}</strong>
      ${l.current_url ? ` (<code dir="ltr">${escapeHtml(_formatDisplayUrl(l.current_url))}</code>)` : ""}
      ${l.reason ? ` — ${escapeHtml(l.reason)}` : ""}
    </li>
  `).join("");

  const gscBucketItems = [
    ...(gscTables.protected || []).map(x => `<li><strong>[Protected] ${escapeHtml(x.query)}</strong> (${_tx("{imp} impr., pos {pos}", "{imp} ایمپرشن، رتبه {pos}", { imp: formatNumber(x.impressions), pos: formatDecimal(x.position, 1) })}): ${escapeHtml(x.action || "")}</li>`),
    ...(gscTables.low_ctr || []).map(x => `<li><strong>[Low CTR] ${escapeHtml(x.query)}</strong> (${_tx("{imp} impr., pos {pos}", "{imp} ایمپرشن، رتبه {pos}", { imp: formatNumber(x.impressions), pos: formatDecimal(x.position, 1) })}): ${escapeHtml(x.note || "")}</li>`),
    ...(gscTables.striking_distance || []).map(x => `<li><strong>[Striking Distance] ${escapeHtml(x.query)}</strong> (${_tx("{imp} impr., pos {pos}", "{imp} ایمپرشن، رتبه {pos}", { imp: formatNumber(x.impressions), pos: formatDecimal(x.position, 1) })}): ${escapeHtml(x.action || "")}</li>`),
    ...(gscTables.uncovered_demand || []).map(x => `<li><strong>[Uncovered] ${escapeHtml(x.query)}</strong> (${_tx("{imp} impr., pos {pos}", "{imp} ایمپرشن، رتبه {pos}", { imp: formatNumber(x.impressions), pos: formatDecimal(x.position, 1) })}): ${escapeHtml(x.action || "")}</li>`),
  ].join("");
  const gscCannibalItems = (gscTables.cannibalization_signal || []).map(c => `<li>${escapeHtml(c)}</li>`).join("");
  const gscNoiseItems = (gscTables.excluded_noise || []).map(n => `<li>${escapeHtml(n)}</li>`).join("");

  const secInventoryRows = (snapshot.current_section_inventory || []).map(s => `
    <tr>
      <td><strong>${escapeHtml(s.section)}</strong></td>
      <td>${escapeHtml(s.word_share || "-")}</td>
      <td>${escapeHtml(s.defect || "-")}</td>
    </tr>
  `).join("");

  const addList = (opts.add || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
  const impList = (opts.improve || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
  const remList = (opts.remove || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
  const curHeads = (snapshot.current_headings || []).map(h => `<li>${escapeHtml(h)}</li>`).join("");
  const checklist = (overflow.implementation_checklist || []).map(c => `<li>${escapeHtml(c)}</li>`).join("");
  const mediaAlts = (overflow.media_alt_texts || []).map(m => `<li><strong>${escapeHtml(m.subject)}:</strong> <code>${escapeHtml(m.alt)}</code></li>`).join("");
  const inbound = (overflow.inbound_links || []).map(l => _renderInboundLinkItemHtml(l)).join("");

  const titleOptsHtml = (tmDiag.title_options || []).map(opt => `<li>${escapeHtml(opt)}</li>`).join("");
  const metaOptsHtml = (tmDiag.meta_options || []).map(opt => `<li>${escapeHtml(opt)}</li>`).join("");
  const posNum = Number(metrics.gsc_avg_position || 0);
  const posDesc = (posNum > 0 && posNum <= 10)
    ? _tx("Google Page 1 (CTR lift opportunity)", "صفحه اول گوگل (فرصت جهش CTR)")
    : _tx("16m average across queries (Rank & CTR lift)", "میانگین کل کوئری‌های ۱۶ماهه (فرصت جهش رتبه و CTR)");
  const priorityEntityLabel = (!brief.category || brief.category === "articles")
    ? _tx("Article Priority", "اولویت مقاله")
    : _tx("Page Priority", "اولویت صفحه");

  return `
    <div class="brief-section-divider">${_tx("Section 1 — SEO Analysis, GSC Telemetry & Optimization Strategy (SEO Lead)", "بخش ۱ — تحلیل سئو، آمار سرچ کنسول و استراتژی بهینه‌سازی (ویژه مدیر سئو)")}</div>

    <div class="stats-grid" style="margin-bottom:0;">
      <div class="stat-card">
        <div class="stat-label">${_tx("16m Impressions (GSC)", "ایمپرشن ۱۶ماهه (GSC)")}</div>
        <div class="stat-value">${formatNumber(metrics.gsc_impressions_16m || 0)}</div>
        <div class="stat-desc">${escapeHtml(priorityEntityLabel)}: ${escapeHtml(brief.priority || "HIGH")}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">${_tx("16m Clicks", "کلیک ۱۶ماهه")}</div>
        <div class="stat-value">${formatNumber(metrics.gsc_clicks_16m || 0)}</div>
        <div class="stat-desc">${_tx("Current CTR:", "CTR فعلی:")} ${formatDecimal(metrics.gsc_ctr_pct || 0, 1)}${_pctSym()}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">${_tx("Average Position", "میانگین رتبه")}</div>
        <div class="stat-value">${formatDecimal(metrics.gsc_avg_position || 0, 1)}</div>
        <div class="stat-desc">${escapeHtml(posDesc)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">${_tx("Live Structural Status", "نقص ساختاری زنده")}</div>
        <div class="stat-value" style="font-size:1.15rem; color:var(--accent-rose);">${escapeHtml(snapshot.current_h1 || _tx("Missing H1", "فاقد H1"))}</div>
        <div class="stat-desc">${_tx("Current H2: {h2} | Current Words: {wc}", "H2 فعلی: {h2} | کلمات فعلی: {wc}", { h2: formatNumber(metrics.current_h2_count || 0), wc: formatNumber(metrics.current_word_count_crawl || 0) })}</div>
      </div>
    </div>

    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Key Finding & Conversion Goal", "یافته کلیدی و هدف تبدیل")}</span></div>
      <div class="brief-callout warning" style="margin-bottom:10px;">${escapeHtml(seo.headline_finding || "-")}</div>
      <div class="brief-callout"><strong>${_tx("Conversion Goal & CTA (SEO Team):", "هدف تبدیل و CTA (تیم سئو):")}</strong> ${escapeHtml(seo.conversion_goal || "-")} — ${escapeHtml(seo.primary_cta || "")}</div>
    </div>

    ${(uxAudit.mobile_speed_to_action || uxAudit.form_friction_issues || uxAudit.trust_and_differentiation_gap) ? `
    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Customer Journey, Form & UX Audit", "ممیزی سفر مشتری، فرم و UX صفحه فعلی")}</span></div>
      ${uxAudit.mobile_speed_to_action ? `<div class="brief-callout" style="margin-bottom:8px;"><strong>${_tx("Mobile Customer Journey:", "سفر مشتری در موبایل:")}</strong> ${escapeHtml(uxAudit.mobile_speed_to_action)}</div>` : ""}
      ${uxAudit.form_friction_issues ? `<div class="brief-callout warning" style="margin-bottom:8px;"><strong>${_tx("Form Friction Issues:", "اصطکاک فرم فعلی:")}</strong> ${escapeHtml(uxAudit.form_friction_issues)}</div>` : ""}
      ${uxAudit.trust_and_differentiation_gap ? `<div class="brief-callout"><strong>${_tx("Trust & Differentiation Gap:", "شکاف اعتماد و تمایز:")}</strong> ${escapeHtml(uxAudit.trust_and_differentiation_gap)}</div>` : ""}
    </div>` : ""}

    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Real Search Console Queries (16m)", "کوئری‌های واقعی سرچ کنسول (۱۶ماهه)")}</span></div>
      ${gscTables.date_range_note ? `<div class="brief-callout" style="margin-bottom:10px;">${escapeHtml(gscTables.date_range_note)}</div>` : ""}
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Search Query", "کوئری جستجو")}</th>
              <th>${_tx("Impressions", "ایمپرشن")}</th>
              <th>${_tx("Clicks", "کلیک")}</th>
              <th>CTR</th>
              <th>${_tx("Position", "رتبه")}</th>
              <th>${_tx("Tag / Status", "وضعیت")}</th>
            </tr>
          </thead>
          <tbody>${gscRows}</tbody>
        </table>
      </div>
      ${gscBucketItems ? `<div style="font-size:0.84rem; font-weight:700; margin:12px 0 6px 0;">${_tx("Decision Buckets (Protected / Low CTR / Striking Distance / Uncovered):", "طبقه‌بندی تصمیم‌سازی کوئری‌ها (Protected / Low CTR / Striking Distance / Uncovered):")}</div><ul class="brief-list">${gscBucketItems}</ul>` : ""}
      ${gscCannibalItems ? `<div style="font-size:0.84rem; font-weight:700; margin:10px 0 4px 0;">${_tx("Cannibalization Signals:", "سیگنال تداخل (Cannibalization):")}</div><ul class="brief-list">${gscCannibalItems}</ul>` : ""}
      ${gscNoiseItems ? `<div style="font-size:0.84rem; font-weight:700; margin:10px 0 4px 0;">${_tx("Out-of-market / noise queries (filtered):", "کوئری‌های نویز و خارج از بازار هدف (حذف‌شده):")}</div><ul class="brief-list">${gscNoiseItems}</ul>` : ""}
    </div>

    ${kwVolRows ? `
    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Keyword Search Volumes", "احجام جستجوی کلیدواژه")}</span></div>
      ${seo.live_seosignal_note ? `<div class="brief-callout" style="margin-bottom:10px;">${escapeHtml(seo.live_seosignal_note)}</div>` : ""}
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>${_tx("Keyword", "کلیدواژه")}</th>
              <th>${_tx("Monthly Volume", "حجم ماهانه")}</th>
              <th>${_tx("Data Provenance", "اصالت داده")}</th>
              <th>${_tx("Source", "منبع")}</th>
            </tr>
          </thead>
          <tbody>${kwVolRows}</tbody>
        </table>
      </div>
    </div>` : ""}

    ${(seoLinkEdits || seoLinkRemovals) ? `
    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Technical Internal Link Audit (SEO Team)", "ممیزی فنی لینک‌های داخلی صفحه زنده (ویژه تیم سئو)")}</span></div>
      <div class="brief-links-grid">
        ${seoLinkEdits ? `<div class="brief-tri-card improve"><h4>${_tx("↻ 404/301/Legacy Links Requiring Anchor or URL Fix", "↻ لینک‌های ۴۰۴/۳۰۱/قدیمی نیازمند اصلاح انکر یا آدرس")}</h4><ul class="brief-list">${seoLinkEdits}</ul></div>` : ""}
        ${seoLinkRemovals ? `<div class="brief-tri-card remove"><h4>${_tx("× Links Recommended for Removal", "× لینک‌های نیازمند حذف از صفحه فعلی")}</h4><ul class="brief-list">${seoLinkRemovals}</ul></div>` : ""}
      </div>
    </div>` : ""}

    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Editorial Action Plan (ADD / IMPROVE / REMOVE)", "تصمیمات سه‌گانه سئو (ADD / IMPROVE / REMOVE)")}</span></div>
      <div class="brief-tri-grid">
        <div class="brief-tri-card add">
          <h4>${_tx("+ Add (ADD)", "+ افزودن (ADD)")}</h4>
          <ul class="brief-list">${addList}</ul>
        </div>
        <div class="brief-tri-card improve">
          <h4>${_tx("↻ Improve (IMPROVE)", "↻ بهبود (IMPROVE)")}</h4>
          <ul class="brief-list">${impList}</ul>
        </div>
        <div class="brief-tri-card remove">
          <h4>${_tx("× Remove / Merge (REMOVE)", "× حذف / ادغام (REMOVE)")}</h4>
          <ul class="brief-list">${remList}</ul>
        </div>
      </div>
    </div>

    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Live Page Snapshot & Title / Meta / H1 Diagnosis", "وضعیت فعلی صفحه زنده و تشخیص Title / Meta / H1")}</span></div>
      <div class="brief-callout" style="margin-bottom:8px;"><strong>${_tx("Current Title:", "Title فعلی:")}</strong> ${escapeHtml(snapshot.current_title || "-")} — <span style="color:var(--text-muted);">${escapeHtml(tmDiag.title_problem || "")}</span></div>
      <div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("Current Meta:", "Meta فعلی:")}</strong> ${escapeHtml(snapshot.current_meta_description || "-")} — <span style="color:var(--text-muted);">${escapeHtml(tmDiag.meta_problem || "")}</span></div>
      ${tmDiag.h1_verdict ? `<div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("H1 Diagnosis:", "تشخیص H1:")}</strong> ${escapeHtml(tmDiag.h1_verdict)}</div>` : ""}
      ${titleOptsHtml ? `<div style="font-size:0.84rem; font-weight:700; margin-bottom:4px;">${_tx("Title Options:", "گزینه‌های پیشنهادی Title:")}</div><ul class="brief-list" style="margin-bottom:10px;">${titleOptsHtml}</ul>` : ""}
      ${metaOptsHtml ? `<div style="font-size:0.84rem; font-weight:700; margin-bottom:4px;">${_tx("Meta Description Options:", "گزینه‌های پیشنهادی Meta Description:")}</div><ul class="brief-list" style="margin-bottom:10px;">${metaOptsHtml}</ul>` : ""}
      ${tmDiag.word_count_delta ? `<div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("Target Word Count Delta:", "تغییر هدفمند حجم کلمات:")}</strong> ${escapeHtml(tmDiag.word_count_delta)}</div>` : ""}
      ${tmDiag.measurement_rule ? `<div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("Change Measurement Protocol:", "انضباط پایش تغییر:")}</strong> ${escapeHtml(tmDiag.measurement_rule)}</div>` : ""}
      ${secInventoryRows ? `
      <div style="font-size:0.84rem; font-weight:700; margin-bottom:6px;">${_tx("Section-by-Section Live Content Audit:", "ممیزی بخش‌به‌بخش محتوای زنده فعلی:")}</div>
      <div class="table-responsive" style="margin-bottom:10px;">
        <table class="data-table">
          <thead><tr><th>${_tx("Current Section", "بخش فعلی صفحه")}</th><th>${_tx("Text Share", "سهم تقریبی متن")}</th><th>${_tx("Detected Issue", "ایراد تشخیص‌داده‌شده")}</th></tr></thead>
          <tbody>${secInventoryRows}</tbody>
        </table>
      </div>` : ""}
      <div style="font-size:0.84rem; font-weight:700; margin-bottom:6px;">${_tx("Current Live Headings:", "هدینگ‌های زنده فعلی روی صفحه:")}</div>
      <ul class="brief-list">${curHeads}</ul>
    </div>

    <div class="brief-block">
      <div class="brief-block-header"><span class="brief-block-title">${_tx("Cannibalization, Schema, Media & Launch Checklist", "کانیبالیزیشن، اسکیما، تصاویر و چک‌لیست اجرا")}</span></div>
      <div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("Keyword Overlap:", "تداخل کلمات:")}</strong> ${escapeHtml(seo.cannibalization_note || "-")}</div>
      <div class="brief-callout" style="margin-bottom:10px;"><strong>${_tx("Schema:", "اسکیما:")}</strong> ${escapeHtml(overflow.schema || "-")}</div>
      <div style="font-size:0.84rem; font-weight:700; margin-bottom:4px;">${_tx("Images & Suggested Alt Text:", "تصاویر و Alt Text پیشنهادی:")}</div>
      <ul class="brief-list" style="margin-bottom:10px;">${mediaAlts}</ul>
      <div style="font-size:0.84rem; font-weight:700; margin-bottom:4px;">${_tx("Recommended Inbound Links:", "لینک‌های ورودی پیشنهادی (Inbound):")}</div>
      <ul class="brief-list" style="margin-bottom:10px;">${inbound}</ul>
      <div style="font-size:0.84rem; font-weight:700; margin-bottom:4px;">${_tx("Pre-Publish Checklist:", "چک‌لیست نهایی انتشار:")}</div>
      <ul class="brief-list">${checklist}</ul>
    </div>
  `;
}

function buildPlainLandingBriefText(brief) {
  const lb = brief.landing_brief || {};
  const idSpec = lb.page_identity || {};
  const rules = lb.writing_rules || {};
  const sections = lb.sections || lb.page_blocks || [];
  const linksObj = lb.internal_links || lb.internal_link_architecture || {};

  const lines = [
    `${_tx("Landing Page Writer Brief", "بریف نوشتن صفحه لندینگ")} — ${brief.title || idSpec.primary_keyword || ""}`,
    "",
    `${formatNumber(1)}. ${_tx("Page Specifications", "مشخصات صفحه")}`,
    `${_tx("Page Type", "نوع صفحه")}: ${idSpec.page_type || ""}`,
    `${_tx("Primary Keyword", "کلمه کلیدی اصلی")}: ${idSpec.primary_keyword || ""}`,
    `${_tx("Secondary Keywords", "کلمات کلیدی فرعی")}: ${(idSpec.secondary_keywords || []).join(" · ")}`,
    `SEO Title: ${idSpec.seo_title || ""}`,
    `Meta Description: ${idSpec.meta_description || ""}`,
    `${_tx("H1 (Main Heading)", "H1 (تیتر اصلی صفحه)")}: ${idSpec.h1 || ""}`,
    `${_tx("Page URL", "آدرس صفحه (URL)")}: ${_formatDisplayUrl(idSpec.url_slug || brief.target_url || "")}`,
    `${_tx("Search Intent", "نیت کاربر")}: ${idSpec.search_intent || idSpec.commercial_intent || ""}`,
    `${_tx("Target Word Count", "حجم کل هدف")}: ${idSpec.total_word_count || idSpec.content_density_rule || ""}`,
  ];

  const ruleDefs = [
    ["must_say", _tx("Must Include", "چی رو حتماً باید بگی")],
    ["must_not_say", _tx("Must Avoid", "چی رو نباید بگی")],
    ["how_to_write", _tx("Tone & Style Guide", "چجوری باید بنویسی")],
    ["how_not_to_write", _tx("Writing Anti-Patterns", "چجوری ننویسی")],
  ];
  if (ruleDefs.some(([k]) => (rules[k] || []).length > 0)) {
    lines.push("", `${formatNumber(2)}. ${_tx("Editorial Rules for Landing Copy", "الزامات محتوایی صفحه لندینگ برای نویسنده")}`);
    ruleDefs.forEach(([k, title]) => {
      const items = rules[k] || [];
      if (items.length) {
        lines.push(`${title}:`);
        items.forEach(item => lines.push(`  • ${item}`));
      }
    });
  }

  if (sections.length) {
    lines.push("", `${formatNumber(3)}. ${_tx("Section Structure, Word Budgets & CTAs", "ساختار سکشن‌ها، تعداد کلمه و محل کال تو اکشن")}`);
    sections.forEach((sec, idx) => {
      const topic = sec.topic || sec.title || "";
      const wc = sec.word_count || sec.word_budget || "";
      lines.push(`${_tx("Section", "سکشن")} ${formatNumber(idx + 1)} — ${topic}${wc ? ` (${wc})` : ""}`);
      if (sec.heading || sec.html_heading) lines.push(`  • ${_tx("Heading", "تیتر")}: ${sec.heading || sec.html_heading}`);
      if (sec.goal || sec.conversion_goal) lines.push(`  • ${_tx("Goal", "هدف")}: ${sec.goal || sec.conversion_goal}`);
      (sec.what_to_write || sec.copy_guidance || []).forEach(p => lines.push(`  • ${_tx("Write", "چه بنویسی")}: ${p}`));
      const cta = sec.cta;
      if (cta && cta.has_cta) {
        lines.push(`  • ${_tx("CTA (placement:", "کال تو اکشن (محل درج:")} ${cta.placement || "-"}): ${cta.copy || ""}`);
      } else if (cta && cta.has_cta === false) {
        lines.push(`  • ${_tx("CTA: None", "کال تو اکشن: ندارد")}`);
      }
    });
  }

  const faqs = lb.faqs || [];
  if (faqs.length) {
    lines.push("", `${formatNumber(4)}. ${_tx("Frequently Asked Questions (FAQs)", "سوالات متداول (FAQs)")}`);
    faqs.forEach(f => {
      if (typeof f === "string") {
        lines.push(`- ${f.trim().replace(/:+$/, "")}`);
      } else {
        const hint = f.answer_hint || f.answer_guidance || "";
        const arrow = _isRtl() ? "←" : "→";
        lines.push(`- ${String(f.question || "").trim().replace(/:+$/, "")}${hint ? ` ${arrow} ${hint}` : ""}`);
      }
    });
  }

  const linkLines = [
    ...(linksObj.conversion_and_sibling || linksObj.conversion_and_sibling_links || []).map(l => `${l.anchor_text} | ${_formatDisplayUrl(l.destination)} | ${l.status_label || ""}`),
    ...(linksObj.brand_pages || linksObj.child_brand_grid || []).map(l => `${l.anchor_text} | ${_formatDisplayUrl(l.destination)} | ${l.status_label || _tx("Sub-Page Landing", "لندینگ زیرصفحه")}`),
    ...(linksObj.related_landings || []).map(l => `${l.anchor_text} | ${_formatDisplayUrl(l.destination)} | ${l.status_label || _tx("Related Landing", "لندینگ مرتبط")}`),
  ];
  if (linkLines.length) {
    lines.push("", `${formatNumber(5)}. ${_tx("Internal Linking (Landing & Conversion Pages Only)", "لینک‌سازی داخلی (فقط به صفحات لندینگ و ثبت سفارش)")}`, ...linkLines);
  }

  const overlap = (lb.do_not_overlap_with || []).map(x => `- ${_stripUrlsForAntiOverlap(x)}`).filter(Boolean);
  if (overlap.length) {
    lines.push("", `${formatNumber(6)}. ${_tx("Do Not Overlap With These Pages", "تداخل ممنوع با این صفحات")}`, ...overlap);
  }
  return lines.join("\n");
}

function buildPlainWriterBriefText(brief) {
  if (_briefIsLanding(brief)) {
    return buildPlainLandingBriefText(brief);
  }
  const w = brief.writer_brief || {};
  const pf = w.page_facts || {};
  const m = w.seo_metadata || {};
  const titleVal = pf.seo_title || m.seo_title || "";
  const metaVal = pf.meta_description || m.meta_description || "";
  const h1Val = pf.h1 || m.h1 || "";
  const outlineLines = (w.outline_sections || [])
    .filter(s => !(String(s.heading || "").trim().startsWith("H1 ") || String(s.heading || "").trim().startsWith("H1 —")))
    .flatMap(s => {
      const rawH = String(s.heading || "").trim();
      const isIntro = rawH.includes("Intro") || rawH.startsWith("مقدمه");
      const cleanH = isIntro ? _tx("Introduction", "مقدمه") : rawH;
      const hasTable = !!(s.embedded_table && (s.embedded_table.rows || []).length > 0);
      return [
        `${cleanH}${s.action ? ` - [${s.action}]` : ""}`,
        ...((isIntro || hasTable) ? (s.bullets || []).map(b => `  • ${b}`) : []),
      ];
    });
  const faqLines = (w.faqs || []).map(f => `- ${(typeof f === "string" ? f : (f.question || "")).trim().replace(/:+$/, "").trim()}`).filter(Boolean);
  const linkLines = [
    ...(w.internal_links_to_add || []).map(l => `${l.anchor_text} | ${_formatDisplayUrl(l.destination)} | ${_tx("New Link (Add)", "لینک جدید (افزودن)")}`),
    ...(w.internal_links_to_keep || []).map(l => `${l.anchor_text} | ${_formatDisplayUrl(l.destination)} | ${_tx("Keep Existing Link", "حفظ لینک موجود")}`),
    ...(w.internal_links_to_edit || []).filter(l => (l.new_anchor || l.anchor_text)).map(l => `${(l.new_anchor || l.anchor_text).trim()} | ${_formatDisplayUrl(l.destination)} | ${_tx("Edit Link", "ویرایش لینک")}`),
  ];
  const overlapLines = (w.do_not_overlap_with || []).map(x => `- ${_stripUrlsForAntiOverlap(x)}`).filter(Boolean);

  let sNum = 1;
  const lines = [
    `${_tx("Writer Content Brief", "بریف محتوایی نویسنده")} — ${brief.title || ""}`,
    "",
    `${formatNumber(sNum++)}. ${_tx("Page Facts & Execution Guide", "مشخصات صفحه و راهنمای اجرا")}`,
    `${_tx("Page Type", "نوع صفحه")}: ${_cleanPageType(pf.page_type || (_isRtl() ? brief.brief_type_label_fa : brief.brief_type_label_en) || _tx("Blog Article", "مقاله وبلاگ"))}`,
    `${_tx("Primary Keyword", "کلمه کلیدی اصلی")}: ${pf.primary_keyword || w.primary_keyword || ""}`,
    `${_tx("Secondary Keywords", "کلمات کلیدی فرعی")}: ${(pf.secondary_keywords || w.secondary_keywords || []).join(" · ")}`,
    `SEO Title: ${titleVal}`,
    `Meta Description: ${metaVal}`,
    `${_tx("H1 (Main Heading)", "H1 (تیتر اصلی صفحه)")}: ${h1Val}`,
    `${_tx("Page URL", "آدرس صفحه (URL)")}: ${_formatDisplayUrl(pf.url_slug || brief.target_url || "")}`,
    `${_tx("Search Intent", "نیت جستجو (Search Intent)")}: ${_cleanBroadSearchIntent(pf.search_intent || w.search_intent_closing || "")}`,
    `${_tx("Target Readers", "مخاطبان هدف (Readers)")}: ${pf.readers || ""}`,
    "",
    `${formatNumber(sNum++)}. ${_tx("Heading Structure", "ساختار هدینگ‌ها")}`,
    ...outlineLines,
  ];
  if (faqLines.length) {
    lines.push("", `${formatNumber(sNum++)}. ${_tx("Frequently Asked Questions (FAQs)", "سوالات متداول (FAQs)")}`, ...faqLines);
  }
  if (linkLines.length) {
    lines.push("", `${formatNumber(sNum++)}. ${_tx("Internal Linking", "لینک‌سازی داخلی")}`, ...linkLines);
  }
  if (overlapLines.length) {
    lines.push("", `${formatNumber(sNum++)}. ${_tx("Do Not Overlap With These Pages", "تداخل ممنوع با این صفحات")}`, ...overlapLines);
  }
  return lines.filter(l => l !== undefined).join("\n");
}

async function generateAndDownloadBriefDocx(briefId) {
  if (!briefId || !State.activeTenant) return;
  const t = State.activeTenant;
  const btn = document.getElementById("btnGenerateDownloadDocx");
  const prevText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = _tx("Generating Word file...", "در حال ساخت فایل Word...");
  }

  try {
    const res = await fetch(`/api/v1/projects/${encodeURIComponent(t)}/content-briefs/${encodeURIComponent(briefId)}/generate-docx`, {
      method: "POST",
    });
    if (!res.ok) throw new Error("Failed to generate DOCX");
    const data = await res.json();

    showToast(_tx('Word file (<bdi dir="auto">{fn}</bdi>) generated and downloading.', 'فایل Word (<bdi dir="auto">{fn}</bdi>) ساخته شد و در حال دانلود است.', { fn: escapeHtml(data.filename) }));

    const a = document.createElement("a");
    a.href = data.download_url;
    a.download = data.filename || `${briefId}_brief.docx`;
    document.body.appendChild(a);
    a.click();
    a.remove();

    if (ContentBriefsState.activeBriefId === briefId && ContentBriefsState.activeBriefPayload) {
      ContentBriefsState.activeBriefPayload.docx_generated = true;
      ContentBriefsState.activeBriefPayload.docx_size_bytes = data.size_bytes;
      renderBriefReader();
    }
  } catch (err) {
    console.error("DOCX generation error:", err);
    showToast(_tx("Failed to generate Word file.", "خطا در ساخت فایل Word."), "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevText || _tx("Generate & Download Word (.docx)", "ساخت و دانلود فایل Word (.docx)");
    }
  }
}

async function downloadBulkBriefsZip(scopeCategory, triggerBtn) {
  if (!State.activeTenant) return;
  const t = State.activeTenant;
  const btn = triggerBtn || null;
  const prevText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = _tx("Building ZIP archive...", "در حال ساخت فایل ZIP...");
  }

  try {
    const params = new URLSearchParams({
      category: scopeCategory || "ALL",
    });
    if (scopeCategory && scopeCategory !== "ALL" && ContentBriefsState.search) {
      params.set("search", ContentBriefsState.search);
    }

    const url = `/api/v1/projects/${encodeURIComponent(t)}/content-briefs/download-all-docx?${params.toString()}`;
    const res = await fetch(url);
    if (!res.ok) {
      let errMsg = _tx("Failed to build ZIP archive of briefs.", "خطا در ساخت فایل ZIP بریف‌ها.");
      try {
        const errJson = await res.json();
        if (errJson && errJson.detail) errMsg = errJson.detail;
      } catch (e) {}
      throw new Error(errMsg);
    }

    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const countHdr = Number(res.headers.get("X-Briefs-Count") || 0);
    let filename = scopeCategory === "ALL" ? "all_content_briefs.zip" : `content_briefs_${scopeCategory}.zip`;
    const utf8Match = cd.match(/filename\*=UTF-8''([^;\n]+)/i);
    const asciiMatch = cd.match(/filename="([^"]+)"/i);
    if (utf8Match && utf8Match[1]) {
      try { filename = decodeURIComponent(utf8Match[1].trim()); } catch (e) {}
    } else if (asciiMatch && asciiMatch[1]) {
      filename = asciiMatch[1].trim();
    }

    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 2500);

    const countNote = countHdr > 0 ? ` (${_tx("{n} Word files", "{n} فایل Word", { n: formatNumber(countHdr) })})` : "";
    showToast(_tx("Briefs ZIP bundle{note} is ready and downloading.", "بسته ZIP بریف‌ها{note} با موفقیت آماده و دانلود شد.", { note: countNote }));
  } catch (err) {
    console.error("Bulk ZIP download error:", err);
    showToast(err && err.message ? err.message : _tx("Failed to download ZIP bundle.", "خطا در دانلود کلی فایل ZIP."), "error");
  } finally {
    if (btn) {
      btn.textContent = prevText || _tx("Download All (ZIP)", "دانلود کلی (ZIP)");
      btn.disabled = false;
      renderContentBriefCategories();
      const btnAllZip = document.getElementById("btnDownloadAllBriefsZip");
      if (btnAllZip) {
        const totalAll = Number(ContentBriefsState.totalAll || 0);
        btnAllZip.disabled = totalAll === 0;
      }
    }
  }
}

function initContentBriefsListeners() {
  if (ContentBriefsState.initialized) return;
  ContentBriefsState.initialized = true;

  document.querySelectorAll("#briefCategoryTabs .btn-mode-tab").forEach(btn => {
    btn.addEventListener("click", () => {
      ContentBriefsState.category = btn.dataset.briefcat || "articles";
      ContentBriefsState.activeBriefId = null;
      loadContentBriefs();
    });
  });

  const searchInp = document.getElementById("briefSearchInput");
  if (searchInp) {
    let timer;
    searchInp.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        ContentBriefsState.search = searchInp.value.trim();
        loadContentBriefs();
      }, 220);
    });
  }

  document.querySelectorAll(".brief-mode-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      ContentBriefsState.viewMode = btn.dataset.bmode || "seo";
      renderBriefReader();
    });
  });

  const btnCloseReader = document.getElementById("btnCloseBriefReader");
  if (btnCloseReader) {
    btnCloseReader.addEventListener("click", () => {
      closeContentBrief();
    });
  }

  const btnCopyWriter = document.getElementById("btnCopyWriterBriefText");
  if (btnCopyWriter) {
    btnCopyWriter.addEventListener("click", () => {
      const brief = ContentBriefsState.activeBriefPayload?.brief;
      if (!brief) return;
      const txt = buildPlainWriterBriefText(brief);
      navigator.clipboard.writeText(txt).then(() => {
        showToast(_briefIsLanding(brief)
          ? _tx("Full landing brief copied to clipboard.", "متن کامل بریف لندینگ در کلیپ‌بورد کپی شد.")
          : _tx("Full writer brief copied to clipboard.", "متن کامل بریف نویسنده در کلیپ‌بورد کپی شد."));
      }).catch(() => showToast(_tx("Copy failed.", "خطا در کپی متن."), "error"));
    });
  }

  const btnGenDocx = document.getElementById("btnGenerateDownloadDocx");
  if (btnGenDocx) {
    btnGenDocx.addEventListener("click", () => {
      if (ContentBriefsState.activeBriefId) {
        generateAndDownloadBriefDocx(ContentBriefsState.activeBriefId);
      }
    });
  }

  const btnCatZip = document.getElementById("btnDownloadCategoryBriefsZip");
  if (btnCatZip) {
    btnCatZip.addEventListener("click", () => {
      downloadBulkBriefsZip(ContentBriefsState.category || "articles", btnCatZip);
    });
  }

  const btnAllZip = document.getElementById("btnDownloadAllBriefsZip");
  if (btnAllZip) {
    btnAllZip.addEventListener("click", () => {
      downloadBulkBriefsZip("ALL", btnAllZip);
    });
  }
}

// App Initialization
document.addEventListener("DOMContentLoaded", async () => {
  initNavigation();
  await fetchTenants();
  refreshContentBriefsBadge();
  if (window.refreshGscSidebarStatus) window.refreshGscSidebarStatus();
  loadCurrentView();

  if (window.SerpTectI18n && typeof window.SerpTectI18n.onLangChange === "function") {
    window.SerpTectI18n.onLangChange(() => {
      // Update sidebar toggle label
      const collapsed = document.body.classList.contains("sidebar-collapsed");
      const toggleBtn = document.getElementById("sidebarToggleBtn");
      if (toggleBtn) {
        const lbl = collapsed ? _tx("Expand sidebar", "باز کردن منوی کناری") : _tx("Collapse sidebar", "بستن منوی کناری");
        toggleBtn.setAttribute("aria-label", lbl);
        toggleBtn.setAttribute("title", lbl);
      }

      // Refresh tenant select fallback option when empty
      const sel = document.getElementById("tenantSelect");
      if (sel && sel.options.length === 1 && !sel.value) {
        sel.options[0].textContent = _tx("No project created", "پروژه‌ای ایجاد نشده");
      }

      // Re-render command palette if open
      const palette = document.getElementById("commandPaletteOverlay");
      if (palette && palette.style.display === "flex" && typeof renderCommandPalette === "function") {
        const q = document.getElementById("cmdInput")?.value || "";
        renderCommandPalette(q);
      }

      // Re-render cached views in the active view / background
      if (ArticleAuditState.summary) renderArticleAuditSummary(ArticleAuditState.summary);
      if (ArticleAuditState.scopeActionCounts) updateScopeActionTabCounts(ArticleAuditState.scopeActionCounts);
      const scopeBanner = document.getElementById("articleAuditScopeBanner");
      if (scopeBanner) scopeBanner.innerText = getArticleAuditScopeLabel(ArticleAuditState.currentScope);
      if (ArticleAuditState.items && ArticleAuditState.items.length) {
        renderArticleAuditTable(ArticleAuditState.items, ArticleAuditState.totalFiltered || ArticleAuditState.items.length);
      }
      if (ContentBriefsState.categories && ContentBriefsState.categories.length) {
        renderContentBriefCategories();
        renderContentBriefsList();
      }
      if (ContentBriefsState.activeBriefPayload) {
        renderBriefReader();
      }

      refreshContentBriefsBadge();
      if (typeof loadCurrentView === "function") loadCurrentView();
    });
  }
});

