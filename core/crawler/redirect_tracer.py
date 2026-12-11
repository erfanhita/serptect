#!/usr/bin/env python3
"""
SerpTect — Deterministic Native Redirect Chain Tracer
Traces URL redirect hops without external dependencies or heavy GUI apps.
Detects redirect chains, loops, temporary redirects, and broken endpoints.
"""

import sys
import os
import csv
import json
import time
import ssl
import urllib.request
import urllib.parse

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional, Set, Tuple

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 SerpTectRedirectTracer/1.0"
MAX_HOPS = 10
DEFAULT_TIMEOUT = 10

@dataclass
class Hop:
    hop_number: int
    url: str
    status_code: int
    location: Optional[str] = None
    response_time_ms: float = 0.0

@dataclass
class ChainResult:
    initial_url: str
    final_url: str
    total_hops: int
    final_status_code: int
    is_chain: bool
    has_loop: bool
    has_temporary_redirect: bool
    is_broken: bool
    recommended_action: str
    action_detail: str
    hops: List[Hop] = field(default_factory=list)

class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Custom handler to stop auto-following redirects so we can record every hop."""
    def http_error_301(self, req, fp, code, msg, headers):
        return fp
    def http_error_302(self, req, fp, code, msg, headers):
        return fp
    def http_error_303(self, req, fp, code, msg, headers):
        return fp
    def http_error_307(self, req, fp, code, msg, headers):
        return fp
    def http_error_308(self, req, fp, code, msg, headers):
        return fp

def trace_single_url(start_url: str, max_hops: int = MAX_HOPS, timeout: int = DEFAULT_TIMEOUT) -> ChainResult:
    """Trace a single URL hop by hop."""
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_ctx),
        NoRedirectHandler()
    )

    current_url = start_url
    visited: List[str] = [current_url]
    hops: List[Hop] = []
    has_loop = False
    has_temporary = False
    final_status = 0

    for hop_idx in range(1, max_hops + 1):
        req = urllib.request.Request(
            current_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "*/*"
            }
        )

        t0 = time.time()
        try:
            resp = opener.open(req, timeout=timeout)
            status_code = resp.status if hasattr(resp, "status") else (resp.getcode() if hasattr(resp, "getcode") else 200)
            elapsed_ms = round((time.time() - t0) * 1000, 1)

            location = resp.headers.get("Location") if hasattr(resp, "headers") else None
            if location:
                location = urllib.parse.urljoin(current_url, location.strip())

            hops.append(Hop(
                hop_number=hop_idx,
                url=current_url,
                status_code=status_code,
                location=location,
                response_time_ms=elapsed_ms
            ))

            if status_code in (302, 307):
                has_temporary = True

            if status_code in (301, 302, 303, 307, 308) and location:
                # Check for loop
                if location in visited:
                    has_loop = True
                    final_status = status_code
                    current_url = location
                    break

                visited.append(location)
                current_url = location
                final_status = status_code
            else:
                final_status = status_code
                break

        except urllib.error.HTTPError as he:
            elapsed_ms = round((time.time() - t0) * 1000, 1)
            final_status = he.code
            hops.append(Hop(
                hop_number=hop_idx,
                url=current_url,
                status_code=he.code,
                location=None,
                response_time_ms=elapsed_ms
            ))
            break
        except Exception as e:
            elapsed_ms = round((time.time() - t0) * 1000, 1)
            final_status = 0
            hops.append(Hop(
                hop_number=hop_idx,
                url=current_url,
                status_code=0,
                location=f"ERROR: {str(e)}",
                response_time_ms=elapsed_ms
            ))
            break

    total_hops = len(hops) - 1 if len(hops) > 0 and final_status == 200 else max(0, len(hops) - 1)
    is_chain = total_hops >= 2
    is_broken = final_status in (404, 410, 500, 502, 503, 0)

    # Determine recommended action
    if has_loop:
        rec_action = "BREAK_LOOP"
        detail = "Redirect loop detected across URLs. Remove the conflicting loop rule."
    elif is_broken:
        rec_action = "FIX_DEAD_TARGET"
        detail = f"Final redirect target returned HTTP {final_status}. Point the redirect to a healthy page or remove it."
    elif is_chain:
        rec_action = "RETARGET_TO_FINAL"
        detail = f"{total_hops}-hop redirect chain detected. Point source ({start_url}) directly to final target ({current_url})."
    elif has_temporary:
        rec_action = "CHANGE_TO_301"
        detail = "Temporary redirect (302/307) detected. Switch to a permanent 301 redirect to consolidate SEO equity."
    else:
        rec_action = "NONE"
        detail = "Standard single-hop redirect with no issues."

    return ChainResult(
        initial_url=start_url,
        final_url=current_url,
        total_hops=total_hops,
        final_status_code=final_status,
        is_chain=is_chain,
        has_loop=has_loop,
        has_temporary_redirect=has_temporary,
        is_broken=is_broken,
        recommended_action=rec_action,
        action_detail=detail,
        hops=hops
    )

def trace_batch_urls(urls: List[str], max_workers: int = 5) -> List[ChainResult]:
    """Trace a list of URLs concurrently."""
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(trace_single_url, u): u for u in urls}
        for future in as_completed(future_map):
            try:
                res = future.result()
                results.append(res)
            except Exception as e:
                u = future_map[future]
                results.append(ChainResult(
                    initial_url=u,
                    final_url=u,
                    total_hops=0,
                    final_status_code=0,
                    is_chain=False,
                    has_loop=False,
                    has_temporary_redirect=False,
                    is_broken=True,
                    recommended_action="ERROR",
                    action_detail=str(e),
                    hops=[]
                ))
    return results

def export_to_csv(results: List[ChainResult], out_path: str):
    """Export results to an audit-ready CSV file."""
    fieldnames = [
        "initial_url", "final_url", "total_hops", "final_status_code",
        "is_chain", "has_loop", "has_temporary_redirect", "is_broken",
        "recommended_action", "action_detail", "hops_trace"
    ]
    with open(out_path, mode="w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            hops_str = " -> ".join([f"[{h.status_code}] {h.url}" for h in r.hops])
            row = asdict(r)
            del row["hops"]
            row["hops_trace"] = hops_str
            writer.writerow(row)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python redirect_tracer.py <url_or_file> [--out output.csv]")
        sys.exit(1)

    target = sys.argv[1]
    out_csv = "redirect_chains_report.csv"
    if "--out" in sys.argv:
        out_idx = sys.argv.index("--out")
        if out_idx + 1 < len(sys.argv):
            out_csv = sys.argv[out_idx + 1]

    if target.startswith("http://") or target.startswith("https://"):
        print(f"Tracing single URL: {target}")
        res = trace_single_url(target)
        print(f"Total Hops: {res.total_hops} | Final Status: {res.final_status_code} | Final URL: {res.final_url}")
        print(f"Action: {res.recommended_action} -> {res.action_detail}")
        for h in res.hops:
            print(f"  Hop {h.hop_number}: [{h.status_code}] {h.url} ({h.response_time_ms}ms)")
    elif os.path.exists(target):
        print(f"Reading URLs from file: {target}")
        with open(target, encoding="utf-8") as f:
            urls = [line.strip() for line in f if line.strip().startswith("http")]
        print(f"Loaded {len(urls)} URLs. Starting trace...")
        results = trace_batch_urls(urls)
        export_to_csv(results, out_csv)
        print(f"Audit completed. Exported {len(results)} rows to {out_csv}")
