"""
SerpTect — SiteOne Crawler Integration Adapter (v2.5.1)
Encapsulates execution of official SiteOne Crawler as a secondary crawling engine.
Ensures process safety, timeouts, non-destructive fallback, and unified normalization.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from core.crawler.live_crawler import LiveCrawlResult
from .normalizer import SiteOneNormalizer

logger = logging.getLogger(__name__)


@dataclass
class SiteOneCrawlExecution:
    """Execution output container for a SiteOne crawl run."""
    success: bool
    exit_code: int
    engine_source: str  # SITEONE_HTTP or SITEONE_BROWSER
    crawl_results: List[LiveCrawlResult] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""
    error_message: Optional[str] = None
    report_json_path: Optional[str] = None
    execution_time_sec: float = 0.0


class SiteOneAdapter:
    """
    Subprocess-safe adapter for the official SiteOne Crawler CLI (v2.5.1).
    Acts as a secondary, complementary engine to Native Crawler.
    """

    DEFAULT_TIMEOUT_SEC = 120
    DEFAULT_MAX_URLS = 50

    def __init__(self, workspace_root: Optional[Path] = None, custom_binary_path: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self._custom_binary_path = custom_binary_path
        self._cached_executable: Optional[Path] = None

    def get_executable_path(self) -> Optional[Path]:
        """Resolves the SiteOne executable path in local tools or system PATH."""
        if self._cached_executable and self._cached_executable.exists():
            return self._cached_executable

        if self._custom_binary_path is not None:
            if self._custom_binary_path.exists():
                self._cached_executable = self._custom_binary_path
                return self._cached_executable
            return None

        # Candidate paths within workspace tools directory (case-safe across Windows/Linux)
        tool_dirs = [self.workspace_root / "tools", self.workspace_root / "TOOLS"]
        candidates = []
        if os.name == "nt":
            for td in tool_dirs:
                candidates.extend([
                    td / "siteone-crawler" / "siteone-crawler.exe",
                    td / "siteone-crawler" / "siteone-crawler" / "siteone-crawler.exe",
                ])
        for td in tool_dirs:
            candidates.extend([
                td / "siteone-crawler" / "siteone-crawler",
                td / "siteone-crawler" / "siteone-crawler" / "siteone-crawler",
            ])

        for p in candidates:
            if p.exists() and p.is_file() and (os.name == "nt" or os.access(p, os.X_OK)):
                self._cached_executable = p
                return p

        # Check system PATH
        which_path = shutil.which("siteone-crawler") or shutil.which("crawler")
        if which_path:
            resolved = Path(which_path).resolve()
            self._cached_executable = resolved
            return resolved

        return None

    def detect_installation(self) -> bool:
        """Checks whether the official SiteOne executable is installed and runnable."""
        exe = self.get_executable_path()
        return exe is not None and exe.exists()

    def get_installed_version(self) -> Optional[str]:
        """Queries the executable for its exact version string."""
        exe = self.get_executable_path()
        if not exe:
            return None

        try:
            res = subprocess.run(
                [str(exe), "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10
            )
            output = (res.stdout or res.stderr).strip()
            # Example output: "Version: 2.5.1.20260627"
            m = re.search(r"Version:\s*([0-9\.\w]+)", output, re.IGNORECASE)
            if m:
                return m.group(1)
            first_line = output.splitlines()[0] if output else None
            return first_line
        except Exception as e:
            logger.warning("Failed to check SiteOne version: %s", e)
            return None

    def check_health(self) -> Dict[str, Any]:
        """Provides comprehensive health and feature diagnostics for SiteOne."""
        exe = self.get_executable_path()
        installed = self.detect_installation()
        version = self.get_installed_version() if installed else None

        # Check browser availability
        browser_info = self._detect_local_browser()

        return {
            "status": "HEALTHY" if installed else "NOT_INSTALLED",
            "installed": installed,
            "executable_path": str(exe) if exe else None,
            "version": version,
            "target_version": "v2.5.1",
            "is_target_version": version.startswith("2.5.1") if version else False,
            "browser_rendering_supported": browser_info["available"],
            "browser_supported": browser_info["available"],
            "detected_browser": browser_info["path"],
            "platform": os.name,
        }

    def _detect_local_browser(self) -> Dict[str, Any]:
        """Checks for local Chrome, Edge, Chromium, Brave, or Playwright Chromium installations."""
        if os.name == "nt":
            browser_candidates = [
                os.environ.get("PROGRAMFILES", r"C:\Program Files") + r"\Google\Chrome\Application\chrome.exe",
                os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)") + r"\Google\Chrome\Application\chrome.exe",
                os.environ.get("LOCALAPPDATA", "") + r"\Google\Chrome\Application\chrome.exe",
                os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)") + r"\Microsoft\Edge\Application\msedge.exe",
                os.environ.get("PROGRAMFILES", r"C:\Program Files") + r"\Microsoft\Edge\Application\msedge.exe",
                os.environ.get("PROGRAMFILES", r"C:\Program Files") + r"\BraveSoftware\Brave-Browser\Application\brave.exe",
            ]
            for p in browser_candidates:
                if p and Path(p).exists():
                    return {"available": True, "path": p}

        # Prefer non-Snap browsers in PATH across Linux/macOS/Windows
        snap_fallback = None
        for name in [
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
            "chrome",
            "brave-browser",
            "brave",
            "microsoft-edge",
            "msedge",
        ]:
            w = shutil.which(name)
            if w:
                if "/snap/" in w:
                    if not snap_fallback:
                        snap_fallback = w
                else:
                    return {"available": True, "path": w}

        # Check Playwright browser cache (non-Snap Chromium binary)
        from core.crawler.engines.playwright_renderer import find_playwright_chromium
        pw_chrome = find_playwright_chromium()
        if pw_chrome:
            return {"available": True, "path": pw_chrome}

        if snap_fallback:
            return {"available": True, "path": snap_fallback}

        return {"available": False, "path": None}

    def crawl(
        self,
        url: str,
        browser: bool = False,
        max_urls: int = DEFAULT_MAX_URLS,
        max_depth: int = 0,
        timeout_sec: int = DEFAULT_TIMEOUT_SEC,
        respect_robots_txt: bool = True,
        user_agent: Optional[str] = None,
        extra_args: Optional[List[str]] = None,
        output_dir: Optional[Path] = None,
    ) -> SiteOneCrawlExecution:
        """
        Executes a crawl using SiteOne CLI in HTTP or Browser-rendered mode.

        Args:
            url: Target URL to crawl.
            browser: If True, uses Chromium headless CDP rendering (--browser).
            max_urls: Maximum number of URLs to crawl (--max-visited-urls).
            max_depth: Maximum link depth (--max-depth, 0 = unlimited).
            timeout_sec: Subprocess timeout in seconds.
            respect_robots_txt: Whether to honor robots.txt.
            user_agent: Custom User-Agent string.
            extra_args: Additional CLI arguments array (safe flags only).
            output_dir: Custom directory for JSON output report.

        Returns:
            SiteOneCrawlExecution dataclass containing parsed crawl results and findings.
        """
        start_time = time.time()
        exe = self.get_executable_path()
        engine_source = "SITEONE_BROWSER" if browser else "SITEONE_HTTP"

        if not exe or not exe.exists():
            return SiteOneCrawlExecution(
                success=False,
                exit_code=-1,
                engine_source=engine_source,
                error_message="SiteOne executable not found. Please verify tools/siteone-crawler installation."
            )

        # Setup output report directory and path
        out_folder = output_dir or (self.workspace_root / "tmp" / "siteone_runs")
        out_folder.mkdir(parents=True, exist_ok=True)
        run_id = f"run_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        json_report_path = out_folder / f"{run_id}.json"

        # Build command arguments array (NEVER shell concatenate)
        cmd: List[str] = [
            str(exe),
            f"--url={url}",
            f"--output-json-file={json_report_path}",
            "--output-html-report=",  # Disable unwanted HTML file clutter
            "--output-text-file=",    # Disable unwanted TXT report clutter
            f"--max-visited-urls={max_urls}",
            f"--max-depth={max_depth}",
            "--max-heading-level=6",
            "--extra-columns=Title,Canonical,X-Robots-Tag",
            "--hide-progress-bar",
            "--no-color",
        ]

        if browser:
            cmd.append("--browser")
            browser_info = self._detect_local_browser()
            if browser_info.get("path"):
                cmd.append(f"--browser-path={browser_info['path']}")
            if os.name != "nt":
                cmd.append("--browser-no-sandbox")

        if not respect_robots_txt:
            cmd.append("--ignore-robots-txt")

        if user_agent:
            cmd.append(f"--user-agent={user_agent}")

        if extra_args:
            for arg in extra_args:
                if arg not in cmd:
                    cmd.append(arg)

        logger.info("Executing SiteOne Crawler (%s) for %s...", engine_source, url)

        proc = None
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec
            )
            elapsed = round(time.time() - start_time, 2)
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            exit_code = proc.returncode

            # SiteOne return codes:
            # 0: OK
            # Non-zero (e.g. 1 or 3): Error, suspension, or severe network issue
            if not json_report_path.exists():
                return SiteOneCrawlExecution(
                    success=False,
                    exit_code=exit_code,
                    engine_source=engine_source,
                    stdout=stdout,
                    stderr=stderr,
                    error_message=f"SiteOne completed with code {exit_code} but produced no JSON output file.",
                    execution_time_sec=elapsed
                )

            # Read and parse generated JSON report
            try:
                raw_json = json.loads(json_report_path.read_text(encoding="utf-8"))
            except Exception as e:
                return SiteOneCrawlExecution(
                    success=False,
                    exit_code=exit_code,
                    engine_source=engine_source,
                    stdout=stdout,
                    stderr=stderr,
                    error_message=f"Failed to parse SiteOne JSON output: {str(e)}",
                    report_json_path=str(json_report_path),
                    execution_time_sec=elapsed
                )

            # Normalize data
            normalizer = SiteOneNormalizer(primary_domain=url, engine_source=engine_source)
            crawl_results, findings, summary = normalizer.normalize(raw_json)

            # A crawl is deemed successful if results were captured
            is_success = len(crawl_results) > 0 or exit_code == 0

            return SiteOneCrawlExecution(
                success=is_success,
                exit_code=exit_code,
                engine_source=engine_source,
                crawl_results=crawl_results,
                findings=findings,
                summary=summary,
                stdout=stdout,
                stderr=stderr,
                report_json_path=str(json_report_path),
                execution_time_sec=elapsed
            )

        except subprocess.TimeoutExpired as e:
            elapsed = round(time.time() - start_time, 2)
            logger.error("SiteOne crawler timed out after %s seconds.", timeout_sec)
            return SiteOneCrawlExecution(
                success=False,
                exit_code=-2,
                engine_source=engine_source,
                error_message=f"SiteOne crawl timed out after {timeout_sec}s.",
                execution_time_sec=elapsed
            )
        except Exception as e:
            elapsed = round(time.time() - start_time, 2)
            logger.error("SiteOne crawler execution failure: %s", e)
            return SiteOneCrawlExecution(
                success=False,
                exit_code=-3,
                engine_source=engine_source,
                error_message=f"Subprocess invocation failure: {str(e)}",
                execution_time_sec=elapsed
            )
