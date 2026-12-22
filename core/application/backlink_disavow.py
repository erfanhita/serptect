"""
SerpTect — Backlink Spam Audit & Safe Google Search Console Disavow Builder
Audits exported backlink CSVs (GSC, Ahrefs, Semrush, or generic URL/domain lists),
flags heuristic spam patterns strictly for human review, protects editorial /
trusted domains, preserves prior disavow rules, and outputs valid `disavow.txt`.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from core.providers.provenance import DataProvenance

_PROTECTED_SUFFIXES = (".edu", ".gov", ".ac.uk", ".gov.uk", ".ac.ir", ".gov.ir")
_PROTECTED_DOMAINS = {
    "github.com", "gitlab.com", "wikipedia.org", "wikimedia.org", "medium.com",
    "linkedin.com", "youtube.com", "reddit.com", "stackoverflow.com", "x.com",
    "twitter.com", "facebook.com", "instagram.com", "pinterest.com",
    "google.com", "microsoft.com", "apple.com", "mozilla.org", "w3.org",
    "nytimes.com", "bbc.com", "bbc.co.uk", "theguardian.com", "forbes.com",
    "techcrunch.com", "producthunt.com",
}

_SUSPICIOUS_TLDS = (".xyz", ".top", ".click", ".gq", ".ml", ".cf", ".tk", ".ga", ".bid", ".loan", ".work", ".pw", ".buzz", ".shop")
_SPAM_KEYWORDS = (
    "casino", "poker", "gambl", "betting", "viagra", "cialis", "pharma", "payday",
    "crypto-airdrop", "free-backlink", "buy-backlink", "seo-links", "linkfarm",
    "pbn-", "porn", "xxx", "adult-dating", "slot-online", "togel",
)


def _extract_domain(raw: str) -> str:
    s = (raw or "").strip().lower()
    if not s:
        return ""
    if s.startswith("domain:"):
        s = s[7:].strip()
    if "://" in s:
        host = urlparse(s).hostname or ""
    else:
        host = s.split("/")[0].split("?")[0].split(":")[0]
    host = re.sub(r"^www\.", "", host.strip().lower())
    if not host or "." not in host or " " in host:
        return ""
    return host


def _is_protected(domain: str) -> bool:
    if domain in _PROTECTED_DOMAINS:
        return True
    if any(domain == d or domain.endswith("." + d) for d in _PROTECTED_DOMAINS):
        return True
    if any(domain.endswith(suf) for suf in _PROTECTED_SUFFIXES):
        return True
    return False


def _score_domain(domain: str, anchors: List[str], link_count: int) -> Tuple[int, List[str]]:
    if _is_protected(domain):
        return 0, ["PROTECTED_TRUSTED_DOMAIN"]

    score = 0
    reasons: List[str] = []

    if domain.endswith(_SUSPICIOUS_TLDS):
        score += 35
        reasons.append("SUSPICIOUS_TLD")

    labels = domain.split(".")
    sld = labels[0] if labels else domain
    if len(re.findall(r"\d", sld)) >= 4 and len(sld) >= 8:
        score += 30
        reasons.append("NUMERIC_SPAM_PATTERN")

    if sld.count("-") >= 3:
        score += 25
        reasons.append("EXCESSIVE_HYPHENS")

    haystack = " ".join([domain] + anchors).lower()
    matched_spam = [kw for kw in _SPAM_KEYWORDS if kw in haystack]
    if matched_spam:
        score += 50
        reasons.append(f"SPAM_KEYWORD:{matched_spam[0]}")

    if link_count >= 50:
        score += 20
        reasons.append("SITEWIDE_VOLUME_SPIKE")

    if re.fullmatch(r"[a-z0-9]{18,}", sld):
        score += 25
        reasons.append("RANDOM_GENERATOR_DOMAIN")

    return min(score, 100), reasons


def audit_backlinks_csv(
    csv_text: str,
    threshold: int = 50,
    previous_disavow: str = "",
) -> Dict[str, Any]:
    """Audits a backlink CSV and separates toxic review candidates from protected/editorial domains."""
    text = (csv_text or "").lstrip("\ufeff").strip()
    if not text:
        raise ValueError("Backlinks CSV is empty.")

    sample = "\n".join(text.splitlines()[:5])
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = list(reader.fieldnames or [])
    if not headers:
        raise ValueError("Could not detect headers in backlinks CSV.")

    hmap = {h.strip().lower(): h for h in headers if h}
    src_col = next(
        (
            hmap[k]
            for k in (
                "source url", "referring page url", "referring domain", "domain",
                "from", "url", "site", "source", "دامنه", "آدرس",
            )
            if k in hmap
        ),
        headers[0],
    )
    anchor_col = next((hmap[k] for k in ("anchor", "anchor text", "link text", "انکر") if k in hmap), None)

    grouped: Dict[str, Dict[str, Any]] = {}
    for row in reader:
        dom = _extract_domain(str(row.get(src_col) or ""))
        if not dom:
            continue
        entry = grouped.setdefault(dom, {"domain": dom, "count": 0, "anchors": []})
        entry["count"] += 1
        if anchor_col:
            anc = str(row.get(anchor_col) or "").strip()
            if anc and len(entry["anchors"]) < 10:
                entry["anchors"].append(anc)

    if not grouped:
        raise ValueError("No valid referring domains found in CSV.")

    flagged: List[Dict[str, Any]] = []
    protected: List[str] = []
    safe: List[Dict[str, Any]] = []

    for dom, info in grouped.items():
        risk, reasons = _score_domain(dom, info["anchors"], info["count"])
        rec = {
            "domain": dom,
            "link_count": info["count"],
            "risk_score": risk,
            "reasons": reasons,
            "sample_anchors": info["anchors"][:3],
        }
        if "PROTECTED_TRUSTED_DOMAIN" in reasons:
            protected.append(dom)
        elif risk >= threshold:
            flagged.append(rec)
        else:
            safe.append(rec)

    flagged.sort(key=lambda r: (r["risk_score"], r["link_count"]), reverse=True)
    safe.sort(key=lambda r: (r["risk_score"], r["link_count"]), reverse=True)

    # Parse previous disavow rules to preserve them cleanly
    prev_rules: Set[str] = set()
    for line in (previous_disavow or "").splitlines():
        ln = line.strip()
        if ln and not ln.startswith("#"):
            prev_rules.add(ln)

    disavow_lines = [
        "# Google Search Console Disavow File",
        f"# Generated by SerpTect on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "# IMPORTANT: Manually review every domain below before uploading to Google Search Console.",
        "",
    ]
    if prev_rules:
        disavow_lines.append("# Preserved previous rules")
        disavow_lines.extend(sorted(prev_rules))
        disavow_lines.append("")

    new_domains = [f"domain:{r['domain']}" for r in flagged if f"domain:{r['domain']}" not in prev_rules]
    if new_domains:
        disavow_lines.append(f"# Newly flagged candidates (risk_score >= {threshold})")
        disavow_lines.extend(new_domains)

    return {
        "status": "SUCCESS",
        "data_provenance": DataProvenance.MODEL_HYPOTHESIS.value,
        "review_required": True,
        "total_domains": len(grouped),
        "flagged_count": len(flagged),
        "protected_count": len(protected),
        "preserved_rules_count": len(prev_rules),
        "flagged_domains": flagged[:200],
        "protected_domains": sorted(protected)[:100],
        "safe_domains_sample": safe[:50],
        "disavow_txt": "\n".join(disavow_lines).strip() + "\n",
    }
