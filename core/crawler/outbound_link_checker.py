"""
SerpTect — High-Speed Outbound External Link Checker
Checks external URLs discovered during a site crawl using:
1. Official `lychee` Rust CLI binary (Apache-2.0) when available in `TOOLS/lychee/` or PATH
2. Built-in async `httpx` SSRF-safe fallback when `lychee` is not installed

Maps every broken, timed-out, or bot-gated external URL back to the exact source
pages (`inlinks`) on the crawled site — closing a core Screaming Frog parity gap.
"""

import asyncio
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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.crawler.models import LinkEdge, UnifiedCrawlPage
from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)

_DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Status codes frequently returned to automated checkers by bot-gated platforms (LinkedIn 999, WAF 403/429)
_BOT_GATED_STATUS_CODES = {401, 403, 405, 429, 999}


@dataclass
class OutboundLinkIssue:
    url: str
    status_code: Optional[int]
    status_text: str
    classification: str  # BROKEN | TIMEOUT | BOT_GATED
    severity: str        # HIGH | MEDIUM | LOW
    inlinks: List[str] = field(default_factory=list)
    inlinks_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "status_code": self.status_code,
            "status_text": self.status_text,
            "classification": self.classification,
            "severity": self.severity,
            "inlinks": self.inlinks[:25],
            "inlinks_count": self.inlinks_count,
        }


@dataclass
class OutboundCheckReport:
    success: bool
    engine: str  # LYCHEE_RUST | HTTPX_FALLBACK | SKIPPED
    engine_version: Optional[str] = None
    total_external_checked: int = 0
    successful_count: int = 0
    broken_links: List[OutboundLinkIssue] = field(default_factory=list)
    timed_out_links: List[OutboundLinkIssue] = field(default_factory=list)
    bot_gated_links: List[OutboundLinkIssue] = field(default_factory=list)
    skipped_ssrf_count: int = 0
    findings: List[Dict[str, Any]] = field(default_factory=list)
    execution_time_sec: float = 0.0
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "engine": self.engine,
            "engine_version": self.engine_version,
            "total_external_checked": self.total_external_checked,
            "successful_count": self.successful_count,
            "broken_count": len(self.broken_links),
            "timeout_count": len(self.timed_out_links),
            "bot_gated_count": len(self.bot_gated_links),
            "skipped_ssrf_count": self.skipped_ssrf_count,
            "broken_links": [b.to_dict() for b in self.broken_links],
            "timed_out_links": [t.to_dict() for t in self.timed_out_links],
            "bot_gated_links": [g.to_dict() for g in self.bot_gated_links],
            "execution_time_sec": self.execution_time_sec,
            "error_message": self.error_message,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }


class OutboundLinkChecker:
    """Checks external outbound URLs with `lychee` Rust CLI (primary) or async `httpx` (fallback)."""

    def __init__(
        self,
        workspace_root: Optional[Path] = None,
        custom_binary_path: Optional[Path] = None,
    ):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self._custom_binary_path = custom_binary_path
        self._cached_exe: Optional[Path] = None

    def get_executable_path(self) -> Optional[Path]:
        if self._cached_exe and self._cached_exe.exists():
            return self._cached_exe

        if self._custom_binary_path is not None:
            if self._custom_binary_path.exists():
                self._cached_exe = self._custom_binary_path
                return self._cached_exe
            return None

        tool_dirs: List[Path] = []
        env_tools = os.environ.get("SERPTECT_TOOLS_DIR")
        if env_tools:
            tool_dirs.append(Path(env_tools) / "lychee")
        env_home = os.environ.get("SERPTECT_HOME")
        if env_home:
            tool_dirs.extend([Path(env_home) / "tools" / "lychee", Path(env_home) / "TOOLS" / "lychee"])
        tool_dirs.extend([
            self.workspace_root / "tools" / "lychee",
            self.workspace_root / "TOOLS" / "lychee",
        ])
        names = ["lychee.exe", "lychee"] if os.name == "nt" else ["lychee"]
        for td in tool_dirs:
            for name in names:
                cand = td / name
                if cand.exists() and cand.is_file() and (os.name == "nt" or os.access(cand, os.X_OK)):
                    self._cached_exe = cand
                    return cand

        which_path = shutil.which("lychee")
        if which_path:
            self._cached_exe = Path(which_path).resolve()
            return self._cached_exe
        return None

    def get_version(self) -> Optional[str]:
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
                timeout=8,
            )
            out = (res.stdout or res.stderr).strip()
            return out.splitlines()[0] if out else None
        except Exception:
            return None

    def check_health(self) -> Dict[str, Any]:
        exe = self.get_executable_path()
        ver = self.get_version() if exe else None
        return {
            "status": "HEALTHY" if exe else "FALLBACK_ONLY",
            "lychee_installed": exe is not None,
            "executable_path": str(exe) if exe else None,
            "version": ver,
            "fallback_engine": "httpx",
        }

    @staticmethod
    def build_external_inlinks_map(
        pages: Sequence[UnifiedCrawlPage],
        edges: Optional[Sequence[LinkEdge]] = None,
    ) -> Dict[str, List[str]]:
        """Maps each unique external HTTP(S) URL to the sorted list of internal source pages linking to it."""
        inlinks: Dict[str, List[str]] = {}
        seen_pairs = set()

        def _add(ext_url: str, src_url: str) -> None:
            clean_ext = (ext_url or "").split("#")[0].strip()
            if not clean_ext.startswith(("http://", "https://")):
                return
            pair = (clean_ext, src_url)
            if pair in seen_pairs:
                return
            seen_pairs.add(pair)
            inlinks.setdefault(clean_ext, []).append(src_url)

        if edges:
            for e in edges:
                if not e.is_internal and e.target_url:
                    _add(e.target_url, e.source_url)

        for p in pages:
            for ext_u in p.external_links or []:
                _add(ext_u, p.url)

        for k in inlinks:
            inlinks[k] = sorted(inlinks[k])
        return inlinks

    @staticmethod
    def _classify_failure(
        url: str,
        status_code: Optional[int],
        status_text: str,
        inlinks: List[str],
        is_timeout: bool = False,
    ) -> OutboundLinkIssue:
        if is_timeout or "timeout" in (status_text or "").lower() or "timed out" in (status_text or "").lower():
            return OutboundLinkIssue(
                url=url,
                status_code=status_code,
                status_text=status_text or "Request timed out",
                classification="TIMEOUT",
                severity="MEDIUM",
                inlinks=inlinks,
                inlinks_count=len(inlinks),
            )
        if status_code in _BOT_GATED_STATUS_CODES:
            return OutboundLinkIssue(
                url=url,
                status_code=status_code,
                status_text=status_text or f"HTTP {status_code} (bot-gated/rate-limited)",
                classification="BOT_GATED",
                severity="LOW",
                inlinks=inlinks,
                inlinks_count=len(inlinks),
            )
        return OutboundLinkIssue(
            url=url,
            status_code=status_code,
            status_text=status_text or f"HTTP {status_code}",
            classification="BROKEN",
            severity="HIGH",
            inlinks=inlinks,
            inlinks_count=len(inlinks),
        )

    @staticmethod
    def _issues_to_findings(
        broken: List[OutboundLinkIssue],
        timed_out: List[OutboundLinkIssue],
        bot_gated: List[OutboundLinkIssue],
        engine: str,
    ) -> List[Dict[str, Any]]:
        ts = datetime.now(timezone.utc).isoformat()
        findings: List[Dict[str, Any]] = []

        for item in broken:
            sample_src = item.inlinks[0] if item.inlinks else ""
            more = f" (+{item.inlinks_count - 1} more)" if item.inlinks_count > 1 else ""
            findings.append({
                "finding_id": f"OUTBOUND-{len(findings)+1:03d}",
                "issue_id": "TECH-OUTBOUND-BROKEN",
                "category": "LINKS",
                "issue_type": "BROKEN_EXTERNAL_LINK",
                "severity": "HIGH",
                "url": item.url,
                "status_code": item.status_code or 0,
                "issue_summary": (
                    f"Broken external link ({item.status_text}) linked from {sample_src}{more}: {item.url}"
                ),
                "inlinks": item.inlinks[:15],
                "inlinks_count": item.inlinks_count,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                "source": engine,
                "fetch_timestamp": ts,
                "remediation_recommendation": "Update or remove the broken external link across all referencing pages.",
            })

        for item in timed_out:
            sample_src = item.inlinks[0] if item.inlinks else ""
            findings.append({
                "finding_id": f"OUTBOUND-{len(findings)+1:03d}",
                "issue_id": "TECH-OUTBOUND-TIMEOUT",
                "category": "LINKS",
                "issue_type": "EXTERNAL_LINK_TIMEOUT",
                "severity": "MEDIUM",
                "url": item.url,
                "status_code": item.status_code or 0,
                "issue_summary": f"External link timed out ({item.status_text}) linked from {sample_src}: {item.url}",
                "inlinks": item.inlinks[:15],
                "inlinks_count": item.inlinks_count,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                "source": engine,
                "fetch_timestamp": ts,
                "remediation_recommendation": "Verify destination availability manually and replace dead or chronically slow external targets.",
            })

        for item in bot_gated:
            sample_src = item.inlinks[0] if item.inlinks else ""
            findings.append({
                "finding_id": f"OUTBOUND-{len(findings)+1:03d}",
                "issue_id": "TECH-OUTBOUND-BOTGATED",
                "category": "LINKS",
                "issue_type": "EXTERNAL_LINK_BOT_GATED",
                "severity": "LOW",
                "url": item.url,
                "status_code": item.status_code or 0,
                "issue_summary": (
                    f"External link returned HTTP {item.status_code} (likely bot-gated/WAF) linked from {sample_src}: {item.url}"
                ),
                "inlinks": item.inlinks[:15],
                "inlinks_count": item.inlinks_count,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                "source": engine,
                "fetch_timestamp": ts,
                "remediation_recommendation": "Spot-check in a regular browser; HTTP 403/429/999 is commonly triggered by anti-bot WAFs.",
            })

        return findings

    def check_external_links(
        self,
        external_inlinks: Dict[str, List[str]],
        max_urls: int = 250,
        timeout_sec: int = 12,
        max_concurrency: int = 24,
        allow_localhost: bool = False,
        force_fallback: bool = False,
    ) -> OutboundCheckReport:
        """
        Validates unique external URLs (SSRF-filtered) via `lychee` CLI or `httpx` fallback.
        """
        t0 = time.perf_counter()
        if not external_inlinks:
            return OutboundCheckReport(success=True, engine="SKIPPED", execution_time_sec=0.0)

        # SSRF pre-filter so neither lychee nor httpx ever probes private/loopback networks unless allowed
        safe_urls: List[str] = []
        skipped_ssrf = 0
        for ext_url in list(external_inlinks.keys()):
            if len(safe_urls) >= max_urls:
                break
            parsed = urllib.parse.urlparse(ext_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                skipped_ssrf += 1
                continue
            try:
                SSRFGuard.validate_domain_safety(parsed.hostname, allow_localhost=allow_localhost)
                SSRFGuard.resolve_and_verify_ip(parsed.hostname, allow_localhost=allow_localhost)
                safe_urls.append(ext_url)
            except SecurityCrawlerError:
                skipped_ssrf += 1

        if not safe_urls:
            return OutboundCheckReport(
                success=True,
                engine="SKIPPED",
                skipped_ssrf_count=skipped_ssrf,
                execution_time_sec=round(time.perf_counter() - t0, 2),
            )

        exe = None if force_fallback else self.get_executable_path()
        if exe:
            report = self._run_lychee(
                exe=exe,
                urls=safe_urls,
                inlinks_map=external_inlinks,
                timeout_sec=timeout_sec,
                max_concurrency=max_concurrency,
                skipped_ssrf=skipped_ssrf,
                t0=t0,
            )
            if report.success:
                return report
            logger.warning("lychee failed (%s); falling back to async httpx checker.", report.error_message)

        return self._run_httpx_fallback(
            urls=safe_urls,
            inlinks_map=external_inlinks,
            timeout_sec=timeout_sec,
            max_concurrency=min(max_concurrency, 16),
            skipped_ssrf=skipped_ssrf,
            t0=t0,
        )

    def _run_lychee(
        self,
        exe: Path,
        urls: List[str],
        inlinks_map: Dict[str, List[str]],
        timeout_sec: int,
        max_concurrency: int,
        skipped_ssrf: int,
        t0: float,
    ) -> OutboundCheckReport:
        cmd = [
            str(exe),
            "--format", "json",
            "--no-progress",
            "--timeout", str(timeout_sec),
            "--max-retries", "1",
            "--max-concurrency", str(max_concurrency),
            "--user-agent", _DEFAULT_UA,
            "--accept", "200..=299,301,302,303,307,308",
            "-",
        ]
        stdin_payload = "\n".join(urls) + "\n"
        try:
            proc = subprocess.run(
                cmd,
                input=stdin_payload,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(30, timeout_sec * 6),
            )
        except Exception as exc:
            return OutboundCheckReport(
                success=False,
                engine="LYCHEE_RUST",
                error_message=str(exc),
                execution_time_sec=round(time.perf_counter() - t0, 2),
            )

        # lychee exit codes: 0 = all ok, 2 = broken links detected, 1 = fatal config/runtime error
        if proc.returncode not in (0, 2) or not (proc.stdout or "").strip():
            return OutboundCheckReport(
                success=False,
                engine="LYCHEE_RUST",
                error_message=(proc.stderr or proc.stdout or f"exit code {proc.returncode}")[:400],
                execution_time_sec=round(time.perf_counter() - t0, 2),
            )

        try:
            data = json.loads(proc.stdout)
        except Exception as exc:
            return OutboundCheckReport(
                success=False,
                engine="LYCHEE_RUST",
                error_message=f"JSON parse error: {exc}",
                execution_time_sec=round(time.perf_counter() - t0, 2),
            )

        broken: List[OutboundLinkIssue] = []
        timed_out: List[OutboundLinkIssue] = []
        bot_gated: List[OutboundLinkIssue] = []

        for entries in (data.get("error_map") or {}).values():
            for entry in entries or []:
                u = entry.get("url", "")
                st = entry.get("status") or {}
                code = st.get("code")
                text = st.get("text") or ""
                issue = self._classify_failure(u, code, text, inlinks_map.get(u, []), is_timeout=False)
                if issue.classification == "BOT_GATED":
                    bot_gated.append(issue)
                elif issue.classification == "TIMEOUT":
                    timed_out.append(issue)
                else:
                    broken.append(issue)

        for entries in (data.get("timeout_map") or {}).values():
            for entry in entries or []:
                u = entry.get("url", "")
                st = entry.get("status") or {}
                issue = self._classify_failure(
                    u, st.get("code"), st.get("text") or "Timeout", inlinks_map.get(u, []), is_timeout=True
                )
                timed_out.append(issue)

        findings = self._issues_to_findings(broken, timed_out, bot_gated, "LYCHEE_RUST")
        return OutboundCheckReport(
            success=True,
            engine="LYCHEE_RUST",
            engine_version=self.get_version(),
            total_external_checked=len(urls),
            successful_count=int(data.get("successful", 0)),
            broken_links=broken,
            timed_out_links=timed_out,
            bot_gated_links=bot_gated,
            skipped_ssrf_count=skipped_ssrf,
            findings=findings,
            execution_time_sec=round(time.perf_counter() - t0, 2),
        )

    def _run_httpx_fallback(
        self,
        urls: List[str],
        inlinks_map: Dict[str, List[str]],
        timeout_sec: int,
        max_concurrency: int,
        skipped_ssrf: int,
        t0: float,
    ) -> OutboundCheckReport:
        import httpx

        async def _check_all() -> Tuple[int, List[OutboundLinkIssue], List[OutboundLinkIssue], List[OutboundLinkIssue]]:
            sem = asyncio.Semaphore(max(1, max_concurrency))
            ok = 0
            broken: List[OutboundLinkIssue] = []
            timed_out: List[OutboundLinkIssue] = []
            bot_gated: List[OutboundLinkIssue] = []

            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(timeout_sec),
                headers={"User-Agent": _DEFAULT_UA},
            ) as client:
                async def _one(u: str) -> None:
                    nonlocal ok
                    async with sem:
                        try:
                            resp = await client.head(u)
                            if resp.status_code in (405, 403, 400, 501):
                                resp = await client.get(u)
                            if 200 <= resp.status_code < 400:
                                ok += 1
                            else:
                                issue = self._classify_failure(
                                    u, resp.status_code, f"HTTP {resp.status_code}", inlinks_map.get(u, [])
                                )
                                if issue.classification == "BOT_GATED":
                                    bot_gated.append(issue)
                                else:
                                    broken.append(issue)
                        except httpx.TimeoutException as exc:
                            timed_out.append(
                                self._classify_failure(u, None, str(exc) or "Timeout", inlinks_map.get(u, []), is_timeout=True)
                            )
                        except Exception as exc:
                            broken.append(
                                self._classify_failure(u, None, str(exc)[:180], inlinks_map.get(u, []))
                            )

                await asyncio.gather(*(_one(u) for u in urls))
            return ok, broken, timed_out, bot_gated

        try:
            asyncio.get_running_loop()
            import threading

            holder: Dict[str, Any] = {}

            def _worker():
                holder["res"] = asyncio.run(_check_all())

            th = threading.Thread(target=_worker, daemon=True)
            th.start()
            th.join()
            ok_cnt, broken, timed_out, bot_gated = holder["res"]
        except RuntimeError:
            ok_cnt, broken, timed_out, bot_gated = asyncio.run(_check_all())

        findings = self._issues_to_findings(broken, timed_out, bot_gated, "HTTPX_FALLBACK")
        return OutboundCheckReport(
            success=True,
            engine="HTTPX_FALLBACK",
            engine_version=getattr(httpx, "__version__", None),
            total_external_checked=len(urls),
            successful_count=ok_cnt,
            broken_links=broken,
            timed_out_links=timed_out,
            bot_gated_links=bot_gated,
            skipped_ssrf_count=skipped_ssrf,
            findings=findings,
            execution_time_sec=round(time.perf_counter() - t0, 2),
        )
