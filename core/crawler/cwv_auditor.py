"""
SerpTect — Local Core Web Vitals & Lighthouse Auditor
Runs official Google Lighthouse (Apache-2.0) locally using Playwright's installed Chromium binary
with zero external PSI API key or quota dependency.
Extracts real LCP, CLS, TBT, FCP, TTFB, Speed Index, and 4 category scores per sampled template URL.
"""

import json
import logging
import os
import shutil
import subprocess
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from core.crawler.engines.playwright_renderer import find_playwright_chromium
from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)


@dataclass
class CwvPageResult:
    url: str
    form_factor: str
    success: bool
    performance_score: Optional[int] = None
    seo_score: Optional[int] = None
    accessibility_score: Optional[int] = None
    best_practices_score: Optional[int] = None
    lcp_ms: Optional[float] = None
    cls: Optional[float] = None
    tbt_ms: Optional[float] = None
    fcp_ms: Optional[float] = None
    ttfb_ms: Optional[float] = None
    speed_index_ms: Optional[float] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "form_factor": self.form_factor,
            "success": self.success,
            "performance_score": self.performance_score,
            "seo_score": self.seo_score,
            "accessibility_score": self.accessibility_score,
            "best_practices_score": self.best_practices_score,
            "lcp_ms": self.lcp_ms,
            "cls": self.cls,
            "tbt_ms": self.tbt_ms,
            "fcp_ms": self.fcp_ms,
            "ttfb_ms": self.ttfb_ms,
            "speed_index_ms": self.speed_index_ms,
            "error": self.error,
        }


@dataclass
class CwvAuditReport:
    success: bool
    executed: bool
    engine: str = "LIGHTHOUSE_LOCAL"
    engine_version: Optional[str] = None
    form_factor: str = "mobile"
    results: List[CwvPageResult] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    execution_time_sec: float = 0.0
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        ok = [r for r in self.results if r.success]
        perfs = [r.performance_score for r in ok if r.performance_score is not None]
        lcps = [r.lcp_ms for r in ok if r.lcp_ms is not None]
        clss = [r.cls for r in ok if r.cls is not None]
        tbts = [r.tbt_ms for r in ok if r.tbt_ms is not None]

        return {
            "success": self.success,
            "executed": self.executed,
            "engine": self.engine,
            "engine_version": self.engine_version,
            "form_factor": self.form_factor,
            "urls_audited": len(ok),
            "avg_performance_score": round(sum(perfs) / len(perfs), 1) if perfs else None,
            "avg_lcp_ms": round(sum(lcps) / len(lcps), 1) if lcps else None,
            "avg_cls": round(sum(clss) / len(clss), 4) if clss else None,
            "avg_tbt_ms": round(sum(tbts) / len(tbts), 1) if tbts else None,
            "results": [r.to_dict() for r in self.results],
            "execution_time_sec": self.execution_time_sec,
            "error_message": self.error_message,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }


class LocalCwvAuditor:
    """Runs local Google Lighthouse CLI over Playwright Chromium for zero-quota Core Web Vitals."""

    def __init__(
        self,
        workspace_root: Optional[Path] = None,
        custom_lighthouse_path: Optional[Path] = None,
    ):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self._custom_path = custom_lighthouse_path
        self._cached_exe: Optional[Path] = None

    def get_executable_path(self) -> Optional[Path]:
        if self._cached_exe and self._cached_exe.exists():
            return self._cached_exe
        if self._custom_path is not None:
            if self._custom_path.exists():
                self._cached_exe = self._custom_path
                return self._cached_exe
            return None

        bin_name = "lighthouse.cmd" if os.name == "nt" else "lighthouse"
        candidates: List[Path] = []
        env_tools = os.environ.get("SERPTECT_TOOLS_DIR")
        if env_tools:
            candidates.append(Path(env_tools) / "lighthouse" / "node_modules" / ".bin" / bin_name)
        env_home = os.environ.get("SERPTECT_HOME")
        if env_home:
            candidates.extend([
                Path(env_home) / "tools" / "lighthouse" / "node_modules" / ".bin" / bin_name,
                Path(env_home) / "TOOLS" / "lighthouse" / "node_modules" / ".bin" / bin_name,
            ])
        candidates.extend([
            self.workspace_root / "tools" / "lighthouse" / "node_modules" / ".bin" / bin_name,
            self.workspace_root / "TOOLS" / "lighthouse" / "node_modules" / ".bin" / bin_name,
        ])
        for c in candidates:
            if c.exists() and c.is_file():
                self._cached_exe = c
                return c

        w = shutil.which("lighthouse")
        if w:
            self._cached_exe = Path(w).resolve()
            return self._cached_exe
        return None

    def is_available(self) -> bool:
        return self.get_executable_path() is not None and find_playwright_chromium() is not None

    def get_version(self) -> Optional[str]:
        exe = self.get_executable_path()
        if not exe:
            return None
        try:
            res = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=10)
            out = (res.stdout or res.stderr).strip()
            return out.splitlines()[0] if out else None
        except Exception:
            return None

    def check_health(self) -> Dict[str, Any]:
        exe = self.get_executable_path()
        chrome = find_playwright_chromium()
        return {
            "status": "HEALTHY" if (exe and chrome) else "NOT_INSTALLED",
            "lighthouse_installed": exe is not None,
            "executable_path": str(exe) if exe else None,
            "version": self.get_version() if exe else None,
            "chromium_path": chrome,
        }

    def audit_urls(
        self,
        urls: Sequence[str],
        form_factor: str = "mobile",
        timeout_per_url_sec: int = 45,
        allow_localhost: bool = False,
    ) -> CwvAuditReport:
        t0 = time.perf_counter()
        exe = self.get_executable_path()
        chrome_path = find_playwright_chromium()
        if not exe or not chrome_path:
            return CwvAuditReport(
                success=False,
                executed=False,
                form_factor=form_factor,
                error_message="Local Lighthouse CLI or Chromium binary not available.",
            )

        results: List[CwvPageResult] = []
        findings: List[Dict[str, Any]] = []
        ts = datetime.now(timezone.utc).isoformat()

        env = os.environ.copy()
        env["CHROME_PATH"] = chrome_path

        for u in urls:
            parsed = urllib.parse.urlparse(u)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                continue
            try:
                SSRFGuard.validate_domain_safety(parsed.hostname, allow_localhost=allow_localhost)
                SSRFGuard.resolve_and_verify_ip(parsed.hostname, allow_localhost=allow_localhost)
            except SecurityCrawlerError as exc:
                results.append(CwvPageResult(url=u, form_factor=form_factor, success=False, error=str(exc)))
                continue

            cmd = [
                str(exe),
                u,
                "--output=json",
                "--output-path=stdout",
                "--quiet",
                "--only-categories=performance,accessibility,best-practices,seo",
                '--chrome-flags=--headless=new --no-sandbox --disable-dev-shm-usage --disable-gpu',
            ]
            if form_factor == "desktop":
                cmd.append("--preset=desktop")

            try:
                proc = subprocess.run(
                    cmd,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_per_url_sec,
                )
                if proc.returncode != 0 or not (proc.stdout or "").strip():
                    err_txt = (proc.stderr or proc.stdout or f"exit {proc.returncode}")[:300]
                    results.append(CwvPageResult(url=u, form_factor=form_factor, success=False, error=err_txt))
                    continue

                data = json.loads(proc.stdout)
                cats = data.get("categories") or {}
                audits = data.get("audits") or {}

                def _cat_score(key: str) -> Optional[int]:
                    s = (cats.get(key) or {}).get("score")
                    return int(round(float(s) * 100)) if s is not None else None

                def _num_val(key: str, digits: int = 1) -> Optional[float]:
                    v = (audits.get(key) or {}).get("numericValue")
                    return round(float(v), digits) if v is not None else None

                pr = CwvPageResult(
                    url=u,
                    form_factor=form_factor,
                    success=True,
                    performance_score=_cat_score("performance"),
                    seo_score=_cat_score("seo"),
                    accessibility_score=_cat_score("accessibility"),
                    best_practices_score=_cat_score("best-practices"),
                    lcp_ms=_num_val("largest-contentful-paint", 1),
                    cls=_num_val("cumulative-layout-shift", 4),
                    tbt_ms=_num_val("total-blocking-time", 1),
                    fcp_ms=_num_val("first-contentful-paint", 1),
                    ttfb_ms=_num_val("server-response-time", 1),
                    speed_index_ms=_num_val("speed-index", 1),
                )
                results.append(pr)

                # Translate CWV threshold breaches into actionable SEO findings
                if pr.lcp_ms is not None and pr.lcp_ms > 2500:
                    sev = "HIGH" if pr.lcp_ms > 4000 else "MEDIUM"
                    findings.append({
                        "finding_id": f"CWV-{len(findings)+1:03d}",
                        "issue_id": "CWV-LCP",
                        "category": "PERFORMANCE",
                        "issue_type": "POOR_LCP" if sev == "HIGH" else "NEEDS_IMPROVEMENT_LCP",
                        "severity": sev,
                        "url": u,
                        "status_code": 200,
                        "issue_summary": f"Core Web Vitals LCP is {pr.lcp_ms} ms ({form_factor}; target <= 2500 ms): {u}",
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                        "source": "LIGHTHOUSE_LOCAL",
                        "fetch_timestamp": ts,
                        "remediation_recommendation": "Preload hero/LCP image with fetchpriority='high', optimize server TTFB, and remove render-blocking resources.",
                    })
                if pr.cls is not None and pr.cls > 0.10:
                    sev = "HIGH" if pr.cls > 0.25 else "MEDIUM"
                    findings.append({
                        "finding_id": f"CWV-{len(findings)+1:03d}",
                        "issue_id": "CWV-CLS",
                        "category": "PERFORMANCE",
                        "issue_type": "POOR_CLS" if sev == "HIGH" else "NEEDS_IMPROVEMENT_CLS",
                        "severity": sev,
                        "url": u,
                        "status_code": 200,
                        "issue_summary": f"Core Web Vitals CLS is {pr.cls} ({form_factor}; target <= 0.10): {u}",
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                        "source": "LIGHTHOUSE_LOCAL",
                        "fetch_timestamp": ts,
                        "remediation_recommendation": "Set explicit width/height on images/embeds, reserve hero/ad containers, and calibrate webfont fallbacks.",
                    })
                if pr.tbt_ms is not None and pr.tbt_ms > 200:
                    sev = "HIGH" if pr.tbt_ms > 600 else "MEDIUM"
                    findings.append({
                        "finding_id": f"CWV-{len(findings)+1:03d}",
                        "issue_id": "CWV-TBT",
                        "category": "PERFORMANCE",
                        "issue_type": "POOR_TBT" if sev == "HIGH" else "NEEDS_IMPROVEMENT_TBT",
                        "severity": sev,
                        "url": u,
                        "status_code": 200,
                        "issue_summary": f"Total Blocking Time (INP proxy) is {pr.tbt_ms} ms ({form_factor}; target <= 200 ms): {u}",
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                        "source": "LIGHTHOUSE_LOCAL",
                        "fetch_timestamp": ts,
                        "remediation_recommendation": "Reduce main-thread JS execution, defer non-critical third-party scripts, and code-split large bundles.",
                    })
            except Exception as exc:
                results.append(CwvPageResult(url=u, form_factor=form_factor, success=False, error=str(exc)[:300]))

        return CwvAuditReport(
            success=any(r.success for r in results),
            executed=True,
            engine="LIGHTHOUSE_LOCAL",
            engine_version=self.get_version(),
            form_factor=form_factor,
            results=results,
            findings=findings,
            execution_time_sec=round(time.perf_counter() - t0, 2),
        )
