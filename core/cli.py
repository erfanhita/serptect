#!/usr/bin/env python3
"""
SerpTect — Unified Command-Line Interface
Provides a zero-config one-line technical SEO & GEO audit command alongside
project demo, bilingual Web UI launcher, and MCP server shortcuts.

Usage:
    serptect audit https://example.com --geo --html report.html
    serptect audit https://example.com --geo --json report.json
    serptect demo
    serptect web --host 127.0.0.1 --port 8000 --lang en
    serptect mcp
    serptect version
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from bs4 import BeautifulSoup

from core.crawler.schema_geo_analyzer import SchemaGeoAnalyzer
from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.providers.provenance import DataProvenance

CLI_VERSION = "1.3.0"
USER_AGENT = f"SerpTect/{CLI_VERSION} (+https://github.com/erfanhita/serptect)"


def _estimate_pixel_width(text: str, font_px: float = 18.0) -> int:
    """Fast heuristic pixel width estimate for desktop SERP titles and descriptions."""
    if not text:
        return 0
    total = 0.0
    for ch in text:
        if ch in "ilI1|.,:;'!":
            total += font_px * 0.28
        elif ch in "mwMW@":
            total += font_px * 0.82
        elif ch.isspace():
            total += font_px * 0.28
        elif ord(ch) > 127:
            # Wider average glyph advance for RTL/Persian/Unicode scripts
            total += font_px * 0.52
        elif ch.isupper():
            total += font_px * 0.62
        else:
            total += font_px * 0.50
    return int(round(total))


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that re-validates every hop through SSRFGuard."""

    def __init__(self, allow_localhost: bool = False, max_hops: int = 10):
        super().__init__()
        self.allow_localhost = allow_localhost
        self.max_hops = max_hops
        self.chain: List[Dict[str, Any]] = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if len(self.chain) >= self.max_hops:
            raise SecurityCrawlerError(f"Exceeded maximum redirect hops ({self.max_hops}).")
        abs_url = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            raise SecurityCrawlerError(f"Blocked redirect to unsupported scheme: {parsed.scheme}")
        SSRFGuard.validate_domain_safety(parsed.hostname or "", allow_localhost=self.allow_localhost)
        SSRFGuard.resolve_and_verify_ip(parsed.hostname or "", allow_localhost=self.allow_localhost)
        self.chain.append({"from": req.full_url, "to": abs_url, "status": code})
        return urllib.request.Request(abs_url, headers=dict(req.header_items()))


def _safe_fetch(
    url: str,
    timeout: float = 15.0,
    allow_localhost: bool = False,
    max_bytes: int = 2_500_000,
) -> Dict[str, Any]:
    """Fetches a URL safely with SSRF validation on the initial target and every redirect hop."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SecurityCrawlerError(f"Unsupported URL scheme '{parsed.scheme}'. Use http:// or https://.")
    if not parsed.hostname:
        raise SecurityCrawlerError(f"Invalid URL (missing hostname): {url}")

    SSRFGuard.validate_domain_safety(parsed.hostname, allow_localhost=allow_localhost)
    SSRFGuard.resolve_and_verify_ip(parsed.hostname, allow_localhost=allow_localhost)

    redirect_handler = _SafeRedirectHandler(allow_localhost=allow_localhost)
    opener = urllib.request.build_opener(redirect_handler)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8"})

    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes)
            charset = resp.headers.get_content_charset() or "utf-8"
            body = raw.decode(charset, errors="replace")
            return {
                "requested_url": url,
                "final_url": resp.geturl(),
                "status_code": resp.status,
                "content_type": resp.headers.get("Content-Type", ""),
                "redirect_chain": redirect_handler.chain,
                "body": body,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(max_bytes).decode("utf-8", errors="replace")
        except Exception:
            pass
        return {
            "requested_url": url,
            "final_url": exc.geturl() or url,
            "status_code": exc.code,
            "content_type": exc.headers.get("Content-Type", "") if exc.headers else "",
            "redirect_chain": redirect_handler.chain,
            "body": body,
            "error": f"HTTP {exc.code}: {exc.reason}",
        }
    except SecurityCrawlerError:
        raise
    except Exception as exc:
        return {
            "requested_url": url,
            "final_url": url,
            "status_code": 0,
            "content_type": "",
            "redirect_chain": redirect_handler.chain,
            "body": "",
            "error": str(exc),
        }


def _add_issue(
    issues: List[Dict[str, str]],
    severity: str,
    code: str,
    message: str,
    recommendation: str,
) -> None:
    issues.append(
        {
            "severity": severity,
            "code": code,
            "message": message,
            "recommendation": recommendation,
        }
    )


def analyze_html_audit(
    url: str,
    html_text: str,
    status_code: int = 200,
    redirect_chain: Optional[List[Dict[str, Any]]] = None,
    include_geo: bool = True,
    robots_txt: str = "",
    llms_txt_exists: bool = False,
) -> Dict[str, Any]:
    """Deterministically analyzes a single page HTML snapshot and optional GEO signals."""
    redirect_chain = redirect_chain or []
    soup = BeautifulSoup(html_text or "", "html.parser")
    parsed_base = urllib.parse.urlparse(url)
    base_host = (parsed_base.hostname or "").lower()

    title_text = soup.title.get_text(" ", strip=True) if soup.title else ""
    title_px = _estimate_pixel_width(title_text, font_px=18.0)

    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = (meta_desc_tag.get("content") or "").strip() if meta_desc_tag else ""
    meta_desc_px = _estimate_pixel_width(meta_desc, font_px=14.0)

    robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    robots_meta = (robots_tag.get("content") or "").strip() if robots_tag else ""

    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in (v if isinstance(v, list) else [v])})
    canonical = (canonical_tag.get("href") or "").strip() if canonical_tag else ""

    html_tag = soup.find("html")
    lang_attr = (html_tag.get("lang") or "").strip() if html_tag else ""
    dir_attr = (html_tag.get("dir") or "").strip() if html_tag else ""

    h1_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(" ", strip=True)]
    h2_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(" ", strip=True)]

    internal_links: List[str] = []
    external_links: List[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        resolved = urllib.parse.urljoin(url, href)
        rp = urllib.parse.urlparse(resolved)
        if rp.scheme not in ("http", "https"):
            continue
        if (rp.hostname or "").lower() == base_host:
            internal_links.append(resolved)
        else:
            external_links.append(resolved)

    imgs = soup.find_all("img")
    missing_alt = sum(1 for im in imgs if not (im.get("alt") or "").strip())

    # Visible body word count (excluding scripts/styles)
    body_clone = BeautifulSoup(html_text or "", "html.parser")
    for tag in body_clone(["script", "style", "noscript", "svg"]):
        tag.decompose()
    visible_text = body_clone.get_text(" ", strip=True)
    word_count = len(visible_text.split())

    issues: List[Dict[str, str]] = []
    if status_code >= 400 or status_code == 0:
        _add_issue(issues, "CRITICAL", "HTTP_ERROR", f"Page returned status {status_code}.", "Ensure the target URL serves HTTP 200 or redirects cleanly via a single 301.")
    if len(redirect_chain) > 1:
        _add_issue(issues, "HIGH", "REDIRECT_CHAIN", f"Multi-hop redirect chain detected ({len(redirect_chain)} hops).", "Collapse intermediate redirects into a single direct 301 hop.")
    if not title_text:
        _add_issue(issues, "CRITICAL", "MISSING_TITLE", "Missing <title> tag.", "Add a unique, descriptive <title> within ~580px.")
    elif title_px > 580:
        _add_issue(issues, "MEDIUM", "TITLE_TOO_WIDE", f"Title is estimated at {title_px}px (recommended <= 580px).", "Tighten the title so it does not truncate on desktop SERPs.")
    if not meta_desc:
        _add_issue(issues, "MEDIUM", "MISSING_META_DESC", "Missing meta description.", "Write a concise summary (~920px or 140-160 characters).")
    elif meta_desc_px > 920:
        _add_issue(issues, "LOW", "META_DESC_TOO_WIDE", f"Meta description is estimated at {meta_desc_px}px (recommended <= 920px).", "Shorten the meta description to prevent truncation.")
    if not canonical:
        _add_issue(issues, "HIGH", "MISSING_CANONICAL", "Missing rel=\"canonical\" link tag.", "Add a self-referencing canonical URL on indexable pages.")
    if len(h1_tags) == 0:
        _add_issue(issues, "HIGH", "MISSING_H1", "No <h1> heading found in raw HTML.", "Include exactly one clear <h1> describing the main topic in server-rendered HTML.")
    elif len(h1_tags) > 1:
        _add_issue(issues, "LOW", "MULTIPLE_H1", f"Found {len(h1_tags)} <h1> headings.", "Keep a single primary <h1> and use <h2>/<h3> for subsections.")
    if "noindex" in robots_meta.lower():
        _add_issue(issues, "HIGH", "NOINDEX_DIRECTIVE", f"Meta robots contains '{robots_meta}'.", "Confirm whether this page should be excluded from search indexes.")
    if not lang_attr:
        _add_issue(issues, "LOW", "MISSING_HTML_LANG", "Missing lang attribute on <html>.", "Set lang='en', lang='fa', or the page's BCP-47 language code.")
    if missing_alt > 0:
        _add_issue(issues, "LOW", "IMAGES_MISSING_ALT", f"{missing_alt} of {len(imgs)} image(s) lack alt text.", "Add concise, descriptive alt attributes to meaningful images.")

    result: Dict[str, Any] = {
        "url": url,
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        "status_code": status_code,
        "redirect_chain": redirect_chain,
        "onpage": {
            "title": title_text,
            "title_length": len(title_text),
            "title_px_est": title_px,
            "meta_description": meta_desc,
            "meta_description_length": len(meta_desc),
            "meta_description_px_est": meta_desc_px,
            "canonical": canonical,
            "robots_meta": robots_meta,
            "lang": lang_attr,
            "dir": dir_attr,
            "h1": h1_tags,
            "h2_count": len(h2_tags),
            "word_count": word_count,
            "internal_links_count": len(set(internal_links)),
            "external_links_count": len(set(external_links)),
            "images_total": len(imgs),
            "images_missing_alt": missing_alt,
        },
        "issues": issues,
        "geo": None,
    }

    if include_geo:
        structured = SchemaGeoAnalyzer.extract_structured_data(html_text, base_url=url)
        ai_bots = SchemaGeoAnalyzer.audit_ai_bots_in_robotstxt(robotstxt_content=robots_txt)
        citability = SchemaGeoAnalyzer.evaluate_geo_citability(
            html=html_text,
            structured_data=structured,
            llms_txt_exists=llms_txt_exists,
            ai_bots_audit=ai_bots,
        )
        geo_score = citability.get("geo_score", citability.get("citability_score", citability.get("score", 0)))
        geo_tier = citability.get("tier", citability.get("citability_grade", "UNRATED"))
        result["geo"] = {
            "score": geo_score,
            "tier": geo_tier,
            "checks": citability.get("checks", {}),
            "recommendations": citability.get("recommendations", []),
            "schema_types": sorted(structured.get("schema_types", [])),
            "llms_txt_exists": llms_txt_exists,
            "ai_bots": {
                "total": ai_bots.get("total_bots", 0),
                "allowed_count": len(ai_bots.get("allowed_bots", [])),
                "blocked_count": len(ai_bots.get("blocked_bots", [])),
                "access_rate": ai_bots.get("bot_access_rate", 0.0),
                "blocked_bots": ai_bots.get("blocked_bots", []),
            },
        }
        if not llms_txt_exists:
            _add_issue(issues, "LOW", "MISSING_LLMS_TXT", "No /llms.txt file found on origin.", "Consider publishing /llms.txt to guide AI answer engines to canonical documentation.")
        if not structured.get("schema_types"):
            _add_issue(issues, "MEDIUM", "MISSING_STRUCTURED_DATA", "No JSON-LD or Microdata schema detected.", "Add Organization/WebSite and page-specific schema (Article, Product, Service, FAQPage).")

    return result


def run_live_audit(
    url: str,
    include_geo: bool = True,
    timeout: float = 15.0,
    allow_localhost: bool = False,
) -> Dict[str, Any]:
    """Fetches a live URL (plus optional robots.txt & llms.txt) and runs a complete audit."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    page = _safe_fetch(url, timeout=timeout, allow_localhost=allow_localhost)
    final_url = page["final_url"]
    parsed = urllib.parse.urlparse(final_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    robots_txt = ""
    llms_exists = False
    if include_geo and parsed.scheme in ("http", "https") and parsed.netloc:
        robots_res = _safe_fetch(f"{origin}/robots.txt", timeout=min(timeout, 6.0), allow_localhost=allow_localhost, max_bytes=200_000)
        if robots_res["status_code"] == 200 and not robots_res["error"]:
            robots_txt = robots_res["body"]
        llms_res = _safe_fetch(f"{origin}/llms.txt", timeout=min(timeout, 6.0), allow_localhost=allow_localhost, max_bytes=100_000)
        if llms_res["status_code"] == 200 and len(llms_res["body"].strip()) > 20:
            llms_exists = True

    report = analyze_html_audit(
        url=final_url,
        html_text=page["body"],
        status_code=page["status_code"],
        redirect_chain=page["redirect_chain"],
        include_geo=include_geo,
        robots_txt=robots_txt,
        llms_txt_exists=llms_exists,
    )
    report["requested_url"] = url
    if page["error"]:
        report["fetch_error"] = page["error"]
    return report


def render_html_report(report: Dict[str, Any]) -> str:
    """Renders a clean, standalone, zero-CDN HTML report for sharing with teams or clients."""
    esc = html_lib.escape
    onpage = report.get("onpage", {})
    geo = report.get("geo")
    issues = report.get("issues", [])
    status = report.get("status_code", 0)
    sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for it in issues:
        sev = str(it.get("severity", "LOW")).upper()
        sev_counts[sev] = sev_counts.get(sev, 0) + 1

    issue_rows = []
    for it in issues:
        sev = esc(str(it.get("severity", "LOW")).upper())
        issue_rows.append(
            f"<tr>"
            f"<td><span class='badge badge-{sev.lower()}'>{sev}</span></td>"
            f"<td><code>{esc(it.get('code', ''))}</code></td>"
            f"<td>{esc(it.get('message', ''))}</td>"
            f"<td>{esc(it.get('recommendation', ''))}</td>"
            f"</tr>"
        )
    issues_table = (
        "\n".join(issue_rows)
        if issue_rows
        else "<tr><td colspan='4' class='empty'>No technical or GEO issues detected on this URL.</td></tr>"
    )

    geo_section = ""
    if geo:
        schema_badges = " ".join(f"<span class='chip'>{esc(s)}</span>" for s in geo.get("schema_types", [])) or "<span class='muted'>None detected</span>"
        blocked_list = ", ".join(esc(b) for b in geo.get("ai_bots", {}).get("blocked_bots", [])) or "None"
        checks_rows = "".join(
            f"<li><span class='{'ok' if v is True else 'warn'}'>{'PASS' if v is True else str(v).upper()}</span> {esc(k.replace('_', ' '))}</li>"
            for k, v in (geo.get("checks") or {}).items()
        )
        geo_section = f"""
        <section class="card">
          <h2>AI Visibility &amp; GEO Readiness</h2>
          <div class="kpi-row">
            <div class="kpi"><strong>{esc(str(geo.get('score', 0)))}/100</strong><span>GEO Score ({esc(str(geo.get('tier', 'UNRATED')))})</span></div>
            <div class="kpi"><strong>{esc(str(geo.get('ai_bots', {}).get('allowed_count', 0)))}/{esc(str(geo.get('ai_bots', {}).get('total', 27)))}</strong><span>AI Bots Allowed</span></div>
            <div class="kpi"><strong>{'Found' if geo.get('llms_txt_exists') else 'Missing'}</strong><span>/llms.txt</span></div>
          </div>
          <p class="sub"><strong>Detected Schema Types:</strong> {schema_badges}</p>
          <p class="sub"><strong>Blocked AI Bots:</strong> {blocked_list}</p>
          <ul class="check-grid">{checks_rows}</ul>
        </section>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>SerpTect Audit — {esc(report.get('url', ''))}</title>
  <style>
    :root {{ --bg:#f7f7f5; --card:#ffffff; --ink:#15181c; --muted:#5c6470; --line:#e4e6eb; --accent:#1e4656; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--ink); line-height:1.5; }}
    .wrap {{ max-width:1040px; margin:0 auto; padding:28px 20px 60px; }}
    header {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:12px; align-items:flex-end; border-bottom:2px solid var(--accent); padding-bottom:14px; margin-bottom:22px; }}
    h1 {{ margin:0; font-size:22px; letter-spacing:-0.01em; }}
    h2 {{ margin:0 0 14px; font-size:16px; color:var(--accent); }}
    .meta {{ font-size:12.5px; color:var(--muted); }}
    .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:18px 20px; margin-bottom:18px; }}
    .kpi-row {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:14px; }}
    .kpi {{ background:#f9fafb; border:1px solid var(--line); border-radius:8px; padding:12px 14px; }}
    .kpi strong {{ display:block; font-size:22px; color:var(--accent); }}
    .kpi span {{ font-size:12px; color:var(--muted); }}
    table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
    th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
    th {{ font-size:12px; text-transform:uppercase; color:var(--muted); }}
    .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
    .badge-critical {{ background:#fee2e2; color:#991b1b; }}
    .badge-high {{ background:#ffedd5; color:#9a3412; }}
    .badge-medium {{ background:#fef3c7; color:#92400e; }}
    .badge-low {{ background:#e0f2fe; color:#075985; }}
    .chip {{ display:inline-block; background:#eef2f6; border:1px solid var(--line); border-radius:6px; padding:2px 8px; font-size:12px; margin:2px 4px 2px 0; }}
    .check-grid {{ list-style:none; padding:0; margin:12px 0 0; display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:8px; font-size:13px; }}
    .ok {{ color:#166534; font-weight:700; margin-right:6px; }}
    .warn {{ color:#9a3412; font-weight:700; margin-right:6px; }}
    .kv {{ display:grid; grid-template-columns:180px 1fr; gap:8px 14px; font-size:13.5px; }}
    .kv dt {{ color:var(--muted); font-weight:600; }}
    .kv dd {{ margin:0; word-break:break-word; }}
    .sub {{ font-size:13px; margin:6px 0; }}
    .muted, .empty {{ color:var(--muted); }}
    footer {{ text-align:center; font-size:12px; color:var(--muted); margin-top:26px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>SerpTect Technical SEO &amp; GEO Report</h1>
        <div class="meta">Target: <a href="{esc(report.get('url', ''))}">{esc(report.get('url', ''))}</a></div>
      </div>
      <div class="meta">Generated {esc(report.get('audited_at', '')[:19].replace('T', ' '))} UTC · Provenance: <code>{esc(report.get('data_provenance', 'FIELD_OBSERVED'))}</code></div>
    </header>

    <section class="card">
      <div class="kpi-row">
        <div class="kpi"><strong>{esc(str(status))}</strong><span>HTTP Status</span></div>
        <div class="kpi"><strong>{sev_counts['CRITICAL'] + sev_counts['HIGH']}</strong><span>Critical / High Issues</span></div>
        <div class="kpi"><strong>{esc(str(onpage.get('word_count', 0)))}</strong><span>Visible Words</span></div>
        <div class="kpi"><strong>{esc(str(onpage.get('internal_links_count', 0)))} / {esc(str(onpage.get('external_links_count', 0)))}</strong><span>Internal / External Links</span></div>
      </div>
      <dl class="kv">
        <dt>Title</dt><dd>{esc(onpage.get('title', '—') or '—')} <span class="muted">({onpage.get('title_length', 0)} chars · ~{onpage.get('title_px_est', 0)}px)</span></dd>
        <dt>Meta Description</dt><dd>{esc(onpage.get('meta_description', '—') or '—')} <span class="muted">({onpage.get('meta_description_length', 0)} chars · ~{onpage.get('meta_description_px_est', 0)}px)</span></dd>
        <dt>Canonical</dt><dd>{esc(onpage.get('canonical', '—') or '—')}</dd>
        <dt>Meta Robots</dt><dd>{esc(onpage.get('robots_meta', '—') or '—')}</dd>
        <dt>H1</dt><dd>{esc(' | '.join(onpage.get('h1', [])) or '—')}</dd>
        <dt>Language / Dir</dt><dd>{esc(onpage.get('lang', '—') or '—')} / {esc(onpage.get('dir', '—') or '—')}</dd>
        <dt>Images Missing Alt</dt><dd>{onpage.get('images_missing_alt', 0)} / {onpage.get('images_total', 0)}</dd>
      </dl>
    </section>

    {geo_section}

    <section class="card">
      <h2>Issues &amp; Recommendations ({len(issues)})</h2>
      <table>
        <thead><tr><th>Severity</th><th>Check</th><th>Finding</th><th>Recommendation</th></tr></thead>
        <tbody>{issues_table}</tbody>
      </table>
    </section>

    <footer>Generated locally with <strong>SerpTect v{CLI_VERSION}</strong> (Apache 2.0) · Zero external CDN dependencies</footer>
  </div>
</body>
</html>
"""


def _print_audit_summary(report: Dict[str, Any]) -> None:
    onpage = report["onpage"]
    geo = report.get("geo")
    issues = report.get("issues", [])
    print("=" * 68)
    print(f"  SerpTect Audit — {report['url']}")
    print("=" * 68)
    print(f"  HTTP Status:   {report['status_code']} (Redirects: {len(report.get('redirect_chain', []))})")
    print(f"  Title:         {onpage['title'] or '—'} ({onpage['title_length']} chars, ~{onpage['title_px_est']}px)")
    print(f"  Meta Desc:     {onpage['meta_description_length']} chars (~{onpage['meta_description_px_est']}px)")
    print(f"  Canonical:     {onpage['canonical'] or 'MISSING'}")
    print(f"  H1 Count:      {len(onpage['h1'])} | Words: {onpage['word_count']} | Links (int/ext): {onpage['internal_links_count']}/{onpage['external_links_count']}")
    if geo:
        print(f"  GEO Score:     {geo['score']}/100 ({geo['tier']}) | llms.txt: {'YES' if geo['llms_txt_exists'] else 'NO'} | AI Bots: {geo['ai_bots']['allowed_count']}/{geo['ai_bots']['total']}")
        print(f"  Schema Types:  {', '.join(geo['schema_types']) or 'None'}")
    print("-" * 68)
    if not issues:
        print("  [PASS] No technical or GEO issues detected.")
    else:
        print(f"  Issues Found ({len(issues)}):")
        for it in issues:
            print(f"    [{it['severity']:<8}] {it['code']}: {it['message']}")
    print("=" * 68)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="serptect",
        description="SerpTect — Local Technical SEO, 21-Field Architecture & GEO Readiness CLI",
    )
    sub = parser.add_subparsers(dest="command")

    # audit
    p_audit = sub.add_parser("audit", help="Run a one-line technical SEO & GEO audit on a live URL")
    p_audit.add_argument("url", help="Target URL to audit (e.g. https://erfanhita.com/)")
    p_audit.add_argument("--geo", action="store_true", help="Include Schema, /llms.txt, and 27 AI bot checks")
    p_audit.add_argument("--html", type=str, default=None, help="Write standalone offline HTML report to this path")
    p_audit.add_argument("--json", type=str, default=None, help="Write structured JSON report to this path")
    p_audit.add_argument("--timeout", type=float, default=15.0, help="HTTP request timeout in seconds (default: 15)")
    p_audit.add_argument("--allow-localhost", action="store_true", help="Allow auditing localhost/127.0.0.1 for staging")

    # full-audit (5-layer pipeline: Scrapy + Mobile Playwright + SiteOne + lychee/httpx + Lighthouse + GEO)
    p_fa = sub.add_parser("full-audit", help="Run the 5-layer full-site technical SEO audit and export XLSX, JSON, and Markdown")
    p_fa.add_argument("url", help="Target website URL (e.g. https://example.org/)")
    p_fa.add_argument("--out", required=True, help="Output directory for audit_report.xlsx, audit_report.json, and audit_report.md")
    p_fa.add_argument("--max-urls", type=int, default=500, help="Max HTML URLs for Scrapy backbone (default: 500)")
    p_fa.add_argument("--max-depth", type=int, default=0, help="Max crawl depth (0 = unlimited)")
    p_fa.add_argument("--js-render", choices=["sample", "auto", "always", "off"], default="sample")
    p_fa.add_argument("--js-sample-limit", type=int, default=6)
    p_fa.add_argument("--desktop", action="store_true", help="Emulate desktop instead of mobile-first in Playwright")
    p_fa.add_argument("--no-siteone", action="store_true", help="Skip SiteOne HTTP asset & infrastructure check")
    p_fa.add_argument("--no-outbound", action="store_true", help="Skip outbound external link audit")
    p_fa.add_argument("--no-geo", action="store_true", help="Skip GEO (AI bots & /llms.txt) audit")
    p_fa.add_argument("--no-cwv", action="store_true", help="Skip local Lighthouse Core Web Vitals pass")
    p_fa.add_argument("--cwv-max-urls", type=int, default=5)
    p_fa.add_argument("--ignore-robots", action="store_true", help="Ignore robots.txt during crawl")
    p_fa.add_argument("--allow-localhost", action="store_true", help="Allow auditing localhost/127.0.0.1 for staging")

    # demo
    p_demo = sub.add_parser("demo", help="Initialize and run the isolated demo project (seo_demo_001)")
    p_demo.add_argument("--force", action="store_true", help="Force rerun ignoring checkpoints")

    # delete
    p_del = sub.add_parser("delete", help="Delete a project/tenant (e.g. seo_demo_001) and its local files")
    p_del.add_argument("slug", help="Tenant slug to delete")
    p_del.add_argument("--keep-files", action="store_true", help="Remove from DB only, keep tenants/<slug>/ directory")
    p_del.add_argument("--yes", action="store_true", help="Skip interactive confirmation prompt")

    # web
    p_web = sub.add_parser("web", help="Launch the bilingual EN/FA FastAPI Web UI")
    p_web.add_argument("--host", default="127.0.0.1", help="Bind IP (default: 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    p_web.add_argument("--lang", choices=["en", "fa"], default=None, help="Default UI language")
    p_web.add_argument("--reload", action="store_true", help="Enable auto-reload")

    # mcp
    sub.add_parser("mcp", help="Launch the SerpTect MCP stdio server")

    # mcp-config
    p_mcp_cfg = sub.add_parser("mcp-config", help="Generate copy-paste MCP config for Claude Code, Antigravity, Claude Desktop, or Cursor")
    p_mcp_cfg.add_argument(
        "--client",
        choices=["claude-code", "antigravity", "claude-desktop", "cursor", "json"],
        default="json",
        help="Target AI client format",
    )
    p_mcp_cfg.add_argument("--skills-dir", type=str, default=None, help="Optional path to your own read-only SKILL.md directory")
    p_mcp_cfg.add_argument("--workspace", type=str, default=None, help="Optional SERPTECT_HOME workspace path (defaults to cwd)")

    # gsc
    p_gsc = sub.add_parser("gsc", help="Import and inspect Google Search Console CSV/ZIP exports locally")
    gsc_sub = p_gsc.add_subparsers(dest="gsc_command")
    p_gsc_imp = gsc_sub.add_parser("import", help="Import a GSC .csv or .zip export into a tenant's SQLite DB")
    p_gsc_imp.add_argument("tenant", help="Tenant slug (e.g. my_site or seo_demo_001)")
    p_gsc_imp.add_argument("file", help="Path to exported .csv or .zip file from Google Search Console")
    p_gsc_imp.add_argument("--type", dest="data_type", choices=["queries", "pages", "dates", "countries", "devices"], default=None, help="Optional dataset type override")
    p_gsc_stats = gsc_sub.add_parser("stats", help="Show summary and top rows from imported GSC data")
    p_gsc_stats.add_argument("tenant", help="Tenant slug")
    p_gsc_stats.add_argument("--type", dest="data_type", default=None, help="Dataset type to display (e.g. queries, pages)")
    p_gsc_stats.add_argument("--limit", type=int, default=15, help="Max rows to print (default: 15)")

    # skills
    p_skills = sub.add_parser("skills", help="List workspace/external SKILL.md skills or scaffold a new template")
    skills_sub = p_skills.add_subparsers(dest="skills_command")
    skills_sub.add_parser("list", help="List installed workspace and external read-only skills")
    p_skills_init = skills_sub.add_parser("init", help="Create a starter SKILL.md template under skills/<slug>/")
    p_skills_init.add_argument("slug", help="Skill slug (lowercase letters, numbers, hyphens)")

    # keywords
    p_kw = sub.add_parser("keywords", help="Import and inspect keyword research CSV exports")
    kw_sub = p_kw.add_subparsers(dest="kw_command")
    p_kw_imp = kw_sub.add_parser("import", help="Import a keyword CSV into a tenant's SQLite DB")
    p_kw_imp.add_argument("tenant", help="Tenant slug")
    p_kw_imp.add_argument("file", help="Path to CSV export (Semrush, Ahrefs, Keyword Planner, etc.)")
    p_kw_list = kw_sub.add_parser("list", help="List imported keywords for a tenant")
    p_kw_list.add_argument("tenant", help="Tenant slug")
    p_kw_list.add_argument("--limit", type=int, default=20)

    # disavow
    p_dis = sub.add_parser("disavow", help="Audit backlink CSV and build a safe GSC disavow.txt")
    p_dis.add_argument("file", help="Path to backlinks CSV export")
    p_dis.add_argument("--out", type=str, default=None, help="Output path for disavow.txt")
    p_dis.add_argument("--threshold", type=int, default=50, help="Risk score threshold (default: 50)")
    p_dis.add_argument("--previous", type=str, default=None, help="Optional existing disavow.txt to preserve rules from")

    # speed
    p_spd = sub.add_parser("speed", help="Run TTFB, payload weight, compression, and CWV DOM risk audit")
    p_spd.add_argument("url", help="Target URL")

    # monitor
    p_mon = sub.add_parser("monitor", help="Manage scheduled SEO watchlist and regression checks")
    mon_sub = p_mon.add_subparsers(dest="mon_command")
    p_mon_add = mon_sub.add_parser("add", help="Add URL to tenant watchlist")
    p_mon_add.add_argument("tenant")
    p_mon_add.add_argument("url")
    p_mon_add.add_argument("--cadence", choices=["daily", "weekly", "monthly"], default="weekly")
    p_mon_ls = mon_sub.add_parser("list", help="List watchlist targets and regression alerts")
    p_mon_ls.add_argument("tenant")
    p_mon_run = mon_sub.add_parser("run", help="Run checks on all watched URLs")
    p_mon_run.add_argument("tenant")

    # version
    sub.add_parser("version", help="Print SerpTect version")

    args = parser.parse_args(argv)

    if args.command == "keywords":
        from core.application.keywords_csv_importer import KeywordsCSVImporter
        imp = KeywordsCSVImporter()
        if args.kw_command == "import":
            p = Path(args.file)
            if not p.is_file():
                print(f"[ERROR] File not found: {p}", file=sys.stderr)
                return 1
            res = imp.import_text(args.tenant, p.read_text(encoding="utf-8-sig", errors="replace"), filename=p.name)
            print(f"[OK] Imported {res['row_count']} keywords ({res['source_provider']}, total vol={res['total_volume']}).")
            return 0
        if args.kw_command == "list":
            res = imp.list_keywords(args.tenant, limit=args.limit)
            for r in res["rows"]:
                print(f"  {r['search_volume']:>7} | {r['intent']:<13} | KD {r['keyword_difficulty']:>4} | {r['keyword']}")
            return 0
        p_kw.print_help()
        return 0

    if args.command == "disavow":
        from core.application.backlink_disavow import audit_backlinks_csv
        p = Path(args.file)
        if not p.is_file():
            print(f"[ERROR] File not found: {p}", file=sys.stderr)
            return 1
        prev = Path(args.previous).read_text(encoding="utf-8") if args.previous and Path(args.previous).is_file() else ""
        res = audit_backlinks_csv(p.read_text(encoding="utf-8-sig", errors="replace"), threshold=args.threshold, previous_disavow=prev)
        print(f"Domains: {res['total_domains']} | Flagged for review: {res['flagged_count']} | Protected: {res['protected_count']}")
        if args.out:
            Path(args.out).write_text(res["disavow_txt"], encoding="utf-8")
            print(f"[SAVED] Disavow file: {args.out}")
        else:
            print("\n" + res["disavow_txt"])
        return 0

    if args.command == "speed":
        from core.application.speed_audit import run_speed_audit
        res = run_speed_audit(args.url)
        m = res["metrics"]
        print(f"URL: {res['url']} | Readiness Score: {res['readiness_score']}/100")
        print(f"TTFB: {m['ttfb_ms']}ms | Total: {m['total_download_ms']}ms | Size: {m['html_kb']}KB | Encoding: {m['content_encoding']}")
        print(f"Blocking JS: {m['render_blocking_scripts']} | Imgs missing dims: {m['images_missing_dimensions']}/{m['images_total']}")
        for it in res["issues"]:
            print(f"  [{it['severity']:<6}] {it['code']}: {it['message']}")
        return 0

    if args.command == "monitor":
        from core.application.monitor_service import AuditMonitorService
        svc = AuditMonitorService()
        if args.mon_command == "add":
            print(json.dumps(svc.add_target(args.tenant, args.url, cadence=args.cadence), indent=2))
            return 0
        if args.mon_command == "list":
            print(json.dumps(svc.list_targets(args.tenant), indent=2))
            return 0
        if args.mon_command == "run":
            print(json.dumps(svc.run_checks(args.tenant), indent=2))
            return 0
        p_mon.print_help()
        return 0

    if args.command == "version":
        print(f"SerpTect {CLI_VERSION}")
        return 0

    if args.command == "full-audit":
        from core.crawler.full_site_audit_pipeline import FullSiteAuditPipeline

        pipeline = FullSiteAuditPipeline(workspace_root=Path.cwd())
        res = pipeline.run(
            url=args.url,
            max_urls=args.max_urls,
            max_depth=args.max_depth,
            js_render=args.js_render,
            js_sample_limit=args.js_sample_limit,
            js_mobile=not args.desktop,
            run_siteone_assets=not args.no_siteone,
            check_outbound_links=not args.no_outbound,
            run_geo_audit=not args.no_geo,
            run_cwv=not args.no_cwv,
            cwv_max_urls=args.cwv_max_urls,
            respect_robots_txt=not args.ignore_robots,
            allow_localhost=args.allow_localhost,
            output_dir=Path(args.out).resolve(),
        )
        if not res.success:
            print(f"[ERROR] {res.error_message}", file=sys.stderr)
            return 1
        kpis = res.report["executive_kpis"]
        print(f"URL: {res.target_url} | Health Score: {kpis['overall_health_score']}/100 (Grade {kpis['health_grade']})")
        print(f"Engines: {', '.join(res.report['meta']['engines_used'])} | Time: {res.execution_time_sec}s")
        print(f"HTML: {kpis['pages_crawled_html']} | Broken Int/Ext: {kpis['broken_internal_urls']}/{kpis['broken_external_links']} | Assets Broken/>100KB: {kpis['broken_assets']}/{kpis['oversized_images']}")
        print(f"  [SAVED] XLSX: {res.xlsx_path}")
        print(f"  [SAVED] JSON: {res.json_path}")
        print(f"  [SAVED] MD:   {res.markdown_path}")
        return 0

    if args.command == "audit":
        try:
            report = run_live_audit(
                url=args.url,
                include_geo=args.geo,
                timeout=args.timeout,
                allow_localhost=args.allow_localhost,
            )
        except SecurityCrawlerError as exc:
            print(f"[BLOCKED] {exc}", file=sys.stderr)
            return 2
        _print_audit_summary(report)
        if args.html:
            out_html = Path(args.html)
            out_html.parent.mkdir(parents=True, exist_ok=True)
            out_html.write_text(render_html_report(report), encoding="utf-8")
            print(f"  [SAVED] HTML Report: {out_html}")
        if args.json:
            out_json = Path(args.json)
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"  [SAVED] JSON Report: {out_json}")
        return 0 if report["status_code"] and report["status_code"] < 400 else 1

    if args.command == "demo":
        from run_project import run_pipeline, setup_demo_tenant
        setup_demo_tenant("seo_demo_001")
        run_pipeline("seo_demo_001", mock=True, force=args.force)
        return 0

    if args.command == "delete":
        from core.application.tenant_use_cases import TenantUseCases
        slug = args.slug.strip().lower()
        if not args.yes:
            ans = input(f"Delete project '{slug}'? [y/N]: ").strip().lower()
            if ans not in ("y", "yes"):
                print("Cancelled.")
                return 0
        try:
            res = TenantUseCases().delete_tenant(slug, delete_files=not args.keep_files)
        except ValueError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        if res["status"] == "NOT_FOUND":
            print(f"[INFO] Tenant '{slug}' not found.")
            return 1
        print(f"[OK] Deleted '{slug}' (files_deleted={res['files_deleted']}).")
        return 0

    if args.command == "web":
        from core.web.server import run_server
        run_server(host=args.host, port=args.port, reload=args.reload, lang=args.lang)
        return 0

    if args.command == "mcp":
        from core.mcp_server import server
        server.run()
        return 0

    if args.command == "mcp-config":
        import shutil
        ws = str(Path(args.workspace or Path.cwd()).resolve())
        cmd = shutil.which("serptect") or sys.executable
        cmd_args = ["mcp"] if cmd.endswith("serptect") else ["-m", "core.cli", "mcp"]
        env_map: Dict[str, str] = {"SERPTECT_HOME": ws}
        if args.skills_dir:
            env_map["SERPTECT_GLOBAL_SKILLS_DIR"] = str(Path(args.skills_dir).expanduser().resolve())
        payload = {"mcpServers": {"serptect": {"command": cmd, "args": cmd_args, "env": env_map}}}
        if args.client == "claude-code":
            env_flags = " ".join(f'-e {k}="{v}"' for k, v in env_map.items())
            args_str = " ".join(cmd_args)
            print(f'claude mcp add serptect {env_flags} -- "{cmd}" {args_str}')
        else:
            print(json.dumps(payload, indent=2))
        return 0

    if args.command == "gsc":
        from core.application.gsc_csv_importer import GSCCSVImporter
        importer = GSCCSVImporter()
        if args.gsc_command == "import":
            try:
                res = importer.import_file(args.tenant, Path(args.file), override_type=args.data_type)
            except (FileNotFoundError, ValueError) as exc:
                print(f"[ERROR] {exc}", file=sys.stderr)
                return 1
            print(f"[OK] Imported {res['imported_count']} GSC dataset(s) into tenant '{res['tenant_slug']}' ({res['data_provenance']}):")
            for ds in res["datasets"]:
                print(
                    f"  - {ds['dim_type']:<10} | {ds['row_count']:>5} rows | "
                    f"Clicks: {ds['total_clicks']:>7} | Impr: {ds['total_impressions']:>9} | "
                    f"CTR: {ds['avg_ctr']}% | Avg Pos: {ds['avg_position']}"
                )
            return 0
        if args.gsc_command == "stats":
            res = importer.get_imports(args.tenant, dim_type=args.data_type, limit=args.limit)
            if res["status"] == "EMPTY":
                print(f"[INFO] No GSC CSV/ZIP data imported yet for '{args.tenant}'.")
                print(f"       Run: serptect gsc import {args.tenant} <path-to-gsc-export.csv|zip>")
                return 0
            print(f"=== Imported GSC Stats for '{res['tenant_slug']}' ({res['data_provenance']}) ===")
            for ds in res["datasets"]:
                print(
                    f"  [{ds['dim_type']}] rows={ds['row_count']} clicks={ds['total_clicks']} "
                    f"impressions={ds['total_impressions']} ctr={ds['avg_ctr']}% pos={ds['avg_position']}"
                )
            print(f"\nTop {len(res['rows'])} ({res['active_dim_type']}):")
            for r in res["rows"]:
                print(f"  {r['clicks']:>6} clicks | {r['impressions']:>8} impr | {r['ctr']:>5}% | pos {r['position']:>5} | {r['dim_key']}")
            return 0
        p_gsc.print_help()
        return 0

    if args.command == "skills":
        from core.skills.skill_registry import SkillRegistry
        reg = SkillRegistry()
        if args.skills_command == "list":
            data = reg.list_skills(include_global=True)
            print(f"Workspace skills ({data['workspace_skills_count']}):")
            for s in data["workspace_skills"]:
                print(f"  - {s['slug']}: {s['description']}")
            print(f"External skills ({data['global_skills_count']}):")
            for s in data["global_skills"]:
                print(f"  - {s['slug']} (read-only): {s['description']}")
            return 0
        if args.skills_command == "init":
            clean_slug = re.sub(r"[^a-z0-9-]", "-", args.slug.lower()).strip("-")
            if not clean_slug:
                print("[ERROR] Invalid skill slug.", file=sys.stderr)
                return 1
            dest_dir = Path.cwd() / "skills" / clean_slug
            dest_file = dest_dir / "SKILL.md"
            if dest_file.exists():
                print(f"[ERROR] Skill already exists: {dest_file}", file=sys.stderr)
                return 1
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file.write_text(
                f"---\n"
                f"name: {clean_slug}\n"
                f"description: Custom SEO workflow skill for SerpTect and MCP agents.\n"
                f"category: general\n"
                f"---\n\n"
                f"# {clean_slug}\n\n"
                f"Describe the exact checks, thresholds, and output format your AI agent should follow when using SerpTect.\n",
                encoding="utf-8",
            )
            print(f"[OK] Created skill template: {dest_file}")
            return 0
        p_skills.print_help()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
