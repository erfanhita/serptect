"""
SerpTect — High-Precision SEO Signal Extractor (lxml / parsel / extruct / trafilatura)
Extracts all 32+ technical SEO, link graph, schema, security, and content fingerprint signals.
"""

import hashlib
import json
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Set, Tuple

from parsel import Selector
from w3lib.encoding import html_to_unicode

from core.crawler.models import LinkEdge, UnifiedCrawlPage
from core.crawler.security import validate_jsonld_offline

_EMBEDDED_ANCESTOR_PRED = "not(ancestor::svg) and not(ancestor::iframe) and not(ancestor::object) and not(ancestor::embed)"

# Approximate glyph widths (in px at 20px Arial for SERP title; scaled by 0.7 for 14px meta)
_NARROW_CHARS = set("ilIjtf1!|.,;:'` ")
_WIDE_CHARS = set("mwMWQGOD@%")
_PERSIAN_WIDE_CHARS = set("\u0634\u0633\u0635\u0636\u0637\u0638\u063a\u0641\u0642\u06a9\u06af\u0645")


def estimate_pixel_width(text: str, is_title: bool = True) -> int:
    """Estimates SERP snippet pixel width for English and Persian/Arabic strings."""
    if not text:
        return 0
    total = 0.0
    for ch in text:
        if ch in _NARROW_CHARS:
            total += 5.2
        elif ch in _WIDE_CHARS:
            total += 15.0
        elif ch in _PERSIAN_WIDE_CHARS:
            total += 12.2
        elif "\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f":
            total += 9.5
        elif ch.isupper():
            total += 12.5
        else:
            total += 9.8
    if not is_title:
        total *= 0.70
    return int(round(total))


def compute_simhash64(text: str) -> str:
    """
    Computes a deterministic 64-bit SimHash hex digest over normalized tokens and 2-word shingles
    for near-duplicate content detection (Hamming distance <= 3 bits => near duplicate).
    """
    cleaned = re.sub(r"[^\w\u0600-\u06ff\s]+", " ", (text or "").lower())
    tokens = [t for t in cleaned.split() if len(t) >= 2]
    if not tokens:
        return ""

    features = list(tokens)
    if len(tokens) >= 2:
        features.extend(f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1))

    v = [0] * 64
    for feat in features:
        h_bytes = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(h_bytes, "big")
        for bit in range(64):
            if (h >> bit) & 1:
                v[bit] += 1
            else:
                v[bit] -= 1

    fingerprint = 0
    for bit in range(64):
        if v[bit] > 0:
            fingerprint |= 1 << bit
    return f"{fingerprint:016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    """Returns Hamming bit distance between two 16-char hex SimHash strings."""
    if not h1 or not h2:
        return 64
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except ValueError:
        return 64


def parse_http_link_header(header_val: str, base_url: str) -> Tuple[str, List[Dict[str, str]]]:
    """
    Parses HTTP `Link` response header for rel="canonical" and rel="alternate" hreflang entries.
    Example: `<https://example.com/>; rel="canonical", <https://example.com/en>; rel="alternate"; hreflang="en"`
    """
    canonical_header = ""
    hreflangs: List[Dict[str, str]] = []
    if not header_val:
        return canonical_header, hreflangs

    for part in header_val.split(","):
        url_m = re.search(r"<([^>]+)>", part)
        if not url_m:
            continue
        link_url = urllib.parse.urljoin(base_url, url_m.group(1).strip())
        rel_m = re.search(r'rel\s*=\s*["\']?([^;"\']+)["\']?', part, re.IGNORECASE)
        rel_tokens = set((rel_m.group(1) if rel_m else "").lower().split())
        if "canonical" in rel_tokens and not canonical_header:
            canonical_header = link_url
        if "alternate" in rel_tokens:
            hl_m = re.search(r'hreflang\s*=\s*["\']?([^;"\']+)["\']?', part, re.IGNORECASE)
            if hl_m:
                hreflangs.append({"lang": hl_m.group(1).strip(), "url": link_url, "source": "http_header"})
    return canonical_header, hreflangs


def normalize_url_key(url: str) -> str:
    """
    Canonicalizes URLs across percent-encoded (%D8%AA / %d8%aa) and decoded UTF-8
    Persian/international forms, lowercases scheme/host, removes fragments,
    and strips trailing slashes on non-root paths for exact equality/graph matching.
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    p = urllib.parse.urlparse(raw)
    scheme = (p.scheme or "").lower()
    netloc = (p.netloc or "").lower()
    raw_path = urllib.parse.unquote(p.path or "/")
    if not raw_path.startswith("/"):
        raw_path = "/" + raw_path
    if len(raw_path) > 1 and raw_path.endswith("/"):
        raw_path = raw_path[:-1]
    query = urllib.parse.unquote(p.query or "")
    return urllib.parse.urlunparse((scheme, netloc, raw_path, "", query, ""))


def _normalize_host(netloc: str) -> str:
    host = (netloc or "").split(":")[0].lower()
    return host[4:] if host.startswith("www.") else host


def _is_same_site(target_url: str, base_host: str) -> bool:
    parsed = urllib.parse.urlparse(target_url)
    if not parsed.netloc:
        return True
    return _normalize_host(parsed.netloc) == _normalize_host(base_host)


def _collect_schema_types(obj: Any, out: Set[str]) -> None:
    if isinstance(obj, dict):
        t = obj.get("@type")
        if t:
            if isinstance(t, list):
                for item in t:
                    out.add(str(item))
            else:
                out.add(str(t))
        for v in obj.values():
            _collect_schema_types(v, out)
    elif isinstance(obj, list):
        for elem in obj:
            _collect_schema_types(elem, out)


def _extract_clean_body_text(html_text: str, sel: Selector) -> str:
    """Extracts clean visible body text using trafilatura with deterministic lxml fallback."""
    main_text = ""
    if html_text and len(html_text) >= 40:
        try:
            import trafilatura

            extracted = trafilatura.extract(
                html_text,
                include_comments=False,
                include_tables=True,
                no_fallback=False,
            )
            if extracted:
                main_text = extracted.strip()
        except Exception:
            pass

    # Always also extract visible body text via lxml so small test pages / short shells don't drop to 0
    body_nodes = sel.xpath(
        "//body//text()[not(ancestor::script) and not(ancestor::style) and not(ancestor::noscript) and not(ancestor::svg)]"
    ).getall()
    lxml_text = " ".join(t.strip() for t in body_nodes if t and t.strip())

    # Prefer trafilatura when rich; use lxml visible text when trafilatura stripped short content
    if len(main_text.split()) >= len(lxml_text.split()) * 0.4 and len(main_text.split()) >= 15:
        return main_text
    return lxml_text or main_text


def extract_page_signals(
    url: str,
    status_code: int,
    headers: Optional[Dict[str, str]],
    body_bytes: bytes,
    depth: int = 0,
    base_domain: str = "",
    response_time_ms: float = 0.0,
    custom_extractors: Optional[Dict[str, str]] = None,
    engine_source: str = "SCRAPY_SEO",
) -> Tuple[UnifiedCrawlPage, List[LinkEdge]]:
    """
    Parses an HTTP response into a UnifiedCrawlPage and list of LinkEdges.
    """
    hdrs_lower = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    content_type = (hdrs_lower.get("content-type") or "text/html").split(";")[0].strip().lower()
    x_robots = hdrs_lower.get("x-robots-tag", "").strip()
    link_header_val = hdrs_lower.get("link", "").strip()
    canonical_header, header_hreflangs = parse_http_link_header(link_header_val, url)
    location_hdr = hdrs_lower.get("location", "").strip()
    redirect_url = urllib.parse.urljoin(url, location_hdr) if (300 <= status_code < 400 and location_hdr) else None

    security_headers = {
        "strict_transport_security": hdrs_lower.get("strict-transport-security", ""),
        "content_security_policy": hdrs_lower.get("content-security-policy", ""),
        "x_content_type_options": hdrs_lower.get("x-content-type-options", ""),
        "x_frame_options": hdrs_lower.get("x-frame-options", ""),
        "referrer_policy": hdrs_lower.get("referrer-policy", ""),
        "permissions_policy": hdrs_lower.get("permissions-policy", ""),
    }

    size_bytes = len(body_bytes or b"")
    parsed_url = urllib.parse.urlparse(url)
    base_host = urllib.parse.urlparse(base_domain).netloc if base_domain else parsed_url.netloc

    is_html = "html" in content_type or content_type == ""
    if not is_html or status_code >= 300 or status_code == 0 or not body_bytes:
        indexability = "Non-Indexable"
        if 300 <= status_code < 400:
            idx_status = f"Redirect ({status_code})"
        elif status_code >= 400 or status_code == 0:
            idx_status = f"HTTP {status_code}"
        elif "noindex" in x_robots.lower():
            idx_status = "X-Robots-Tag noindex"
        elif not is_html:
            idx_status = f"Non-HTML ({content_type})"
        else:
            idx_status = "Empty Response"

        page = UnifiedCrawlPage(
            url=url,
            final_url=url,
            status_code=status_code,
            content_type=content_type or "application/octet-stream",
            response_time_ms=round(response_time_ms, 1),
            size_bytes=size_bytes,
            crawl_depth=depth,
            engine_source=engine_source,
            x_robots_tag=x_robots,
            canonical_header=canonical_header,
            hreflang=header_hreflangs,
            redirect_url=redirect_url,
            redirect_type=f"{status_code}" if redirect_url else "",
            indexability=indexability,
            indexability_status=idx_status,
            security_headers=security_headers,
            response_headers=hdrs_lower,
        )
        return page, []

    # Decode HTML cleanly
    _, html_text = html_to_unicode(hdrs_lower.get("content-type", ""), body_bytes)
    if not html_text:
        html_text = body_bytes.decode("utf-8", errors="replace")

    sel = Selector(text=html_text)

    # Respect <base href> if present
    base_href = (sel.xpath("//head/base/@href").get() or "").strip()
    effective_base = urllib.parse.urljoin(url, base_href) if base_href else url

    # 1. Title (exclude embedded SVG/iframe/object/embed)
    titles = [
        re.sub(r"\s+", " ", t).strip()
        for t in sel.xpath(f"//title[{_EMBEDDED_ANCESTOR_PRED}]/text()").getall()
        if t and t.strip()
    ]
    title = titles[0] if titles else ""
    title_count = len(titles)

    # 2. Meta Description & Robots & Charset & Viewport
    meta_descs = [
        re.sub(r"\s+", " ", m).strip()
        for m in sel.xpath(
            "//meta[translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='description']/@content"
        ).getall()
        if m is not None
    ]
    meta_desc = meta_descs[0] if meta_descs else ""
    meta_desc_count = len(meta_descs)

    robots_vals = sel.xpath(
        "//meta[translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='robots' "
        "or translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='googlebot']/@content"
    ).getall()
    meta_robots = ", ".join(v.strip().lower() for v in robots_vals if v and v.strip())

    viewport = (
        sel.xpath(
            "//meta[translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='viewport']/@content"
        ).get()
        or ""
    ).strip()
    charset = (sel.xpath("//meta[@charset]/@charset").get() or "").strip()
    lang = (sel.xpath("//html/@lang").get() or "").strip()

    # 3. Headings H1..H6
    headings: Dict[str, List[str]] = {}
    for lvl in range(1, 7):
        nodes = sel.xpath(f"//h{lvl}")
        vals = []
        for n in nodes:
            txt = re.sub(r"\s+", " ", "".join(n.xpath(".//text()").getall())).strip()
            if txt:
                vals.append(txt)
        headings[f"h{lvl}"] = vals

    # 4. Canonical(s)
    canon_hrefs = []
    for link_el in sel.xpath(f"//link[{_EMBEDDED_ANCESTOR_PRED}]"):
        rel_val = (link_el.attrib.get("rel") or "").lower().split()
        if "canonical" in rel_val:
            href = (link_el.attrib.get("href") or "").strip()
            if href:
                canon_hrefs.append(urllib.parse.urljoin(effective_base, href))
    canonical = canon_hrefs[0] if canon_hrefs else canonical_header

    # 5. Hreflang & Pagination
    hreflangs: List[Dict[str, str]] = list(header_hreflangs)
    for link_el in sel.xpath(f"//link[{_EMBEDDED_ANCESTOR_PRED} and @hreflang]"):
        rel_val = (link_el.attrib.get("rel") or "").lower().split()
        if "alternate" in rel_val:
            hl = (link_el.attrib.get("hreflang") or "").strip()
            href = (link_el.attrib.get("href") or "").strip()
            if hl and href:
                hreflangs.append(
                    {"lang": hl, "url": urllib.parse.urljoin(effective_base, href), "source": "html"}
                )

    pag_next = ""
    pag_prev = ""
    for link_el in sel.xpath(f"//link[{_EMBEDDED_ANCESTOR_PRED}]"):
        rel_val = set((link_el.attrib.get("rel") or "").lower().split())
        href = (link_el.attrib.get("href") or "").strip()
        if not href:
            continue
        if "next" in rel_val and not pag_next:
            pag_next = urllib.parse.urljoin(effective_base, href)
        if "prev" in rel_val and not pag_prev:
            pag_prev = urllib.parse.urljoin(effective_base, href)
    is_paginated = bool(pag_next or pag_prev or "/page/" in parsed_url.path.lower())

    # 6. Images (preserve alt="" vs missing alt attribute distinction!)
    images: List[Dict[str, Any]] = []
    images_missing_alt = 0
    for img_el in sel.xpath("//img"):
        attrib = img_el.attrib
        src = (attrib.get("src") or "").strip()
        if not src:
            continue
        abs_src = urllib.parse.urljoin(effective_base, src)
        has_alt = "alt" in attrib
        alt_text = (attrib.get("alt") or "").strip() if has_alt else ""
        if not has_alt:
            images_missing_alt += 1
        images.append({
            "src": abs_src,
            "alt": alt_text,
            "has_alt": has_alt,
            "width": attrib.get("width", ""),
            "height": attrib.get("height", ""),
            "loading": attrib.get("loading", ""),
        })

    # 7. Links with Zone Detection, Anchor Text & Rel attributes
    edges: List[LinkEdge] = []
    internal_links: List[str] = []
    external_links: List[str] = []
    seen_internal: Set[str] = set()
    seen_external: Set[str] = set()
    seen_edge_keys: Set[Tuple[str, str]] = set()

    for a_el in sel.xpath("//a[@href]"):
        raw_href = (a_el.attrib.get("href") or "").strip()
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        clean_href = raw_href.split("#")[0].strip()
        if not clean_href:
            continue
        try:
            abs_href = urllib.parse.urljoin(effective_base, clean_href)
            parsed_href = urllib.parse.urlparse(abs_href)
        except Exception:
            continue
        if parsed_href.scheme not in ("http", "https"):
            continue

        # Normalize bare root path
        if not parsed_href.path:
            abs_href = urllib.parse.urlunparse(parsed_href._replace(path="/"))

        # Determine zone
        if a_el.xpath("ancestor::nav"):
            zone = "nav"
        elif a_el.xpath("ancestor::header"):
            zone = "header"
        elif a_el.xpath("ancestor::footer"):
            zone = "footer"
        else:
            zone = "body"

        anchor = re.sub(r"\s+", " ", "".join(a_el.xpath(".//text()").getall())).strip()
        if not anchor:
            img_alt = a_el.xpath(".//img/@alt").get()
            if img_alt:
                anchor = f"[img: {img_alt.strip()}]"

        rel_str = (a_el.attrib.get("rel") or "").strip().lower()
        rel_tokens = set(rel_str.split())
        is_internal = _is_same_site(abs_href, base_host)

        edge_key = (abs_href, zone)
        if edge_key not in seen_edge_keys:
            seen_edge_keys.add(edge_key)
            edges.append(
                LinkEdge(
                    source_url=url,
                    target_url=abs_href,
                    anchor_text=anchor[:500],
                    rel=rel_str,
                    is_internal=is_internal,
                    is_nofollow="nofollow" in rel_tokens,
                    is_sponsored="sponsored" in rel_tokens,
                    is_ugc="ugc" in rel_tokens,
                    zone=zone,
                )
            )

        if is_internal:
            if abs_href not in seen_internal:
                seen_internal.add(abs_href)
                internal_links.append(abs_href)
        else:
            if abs_href not in seen_external:
                seen_external.add(abs_href)
                external_links.append(abs_href)

    # 8. Body text, word count, SHA-256 & SimHash-64
    clean_text = _extract_clean_body_text(html_text, sel)
    words = [w for w in clean_text.split() if w]
    word_count = len(words)
    clean_text_hash = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:32] if clean_text else ""
    simhash_64 = compute_simhash64(clean_text)
    text_html_ratio = round(len(clean_text.encode("utf-8")) / max(size_bytes, 1), 4)

    # 9. Structured Data & Social Tags (fast XPath + selective microdata via extruct)
    json_ld_items: List[Any] = []
    json_ld_parse_err: Optional[str] = None
    for raw_ld in sel.xpath("//script[@type='application/ld+json']/text()").getall():
        txt = (raw_ld or "").strip()
        if not txt:
            continue
        try:
            parsed_ld = json.loads(txt)
            if isinstance(parsed_ld, list):
                json_ld_items.extend(parsed_ld)
            else:
                json_ld_items.append(parsed_ld)
        except Exception as exc:
            json_ld_parse_err = str(exc)

    if json_ld_parse_err:
        json_ld_valid, json_ld_err = False, json_ld_parse_err
    else:
        json_ld_valid, json_ld_err = validate_jsonld_offline(json_ld_items)

    og_dict: Dict[str, str] = {}
    for m_el in sel.xpath("//meta[starts-with(@property, 'og:')]"):
        prop = (m_el.attrib.get("property") or "").strip()
        val = (m_el.attrib.get("content") or "").strip()
        if prop:
            og_dict[prop] = val
    opengraph = [og_dict] if og_dict else []

    tw_dict: Dict[str, str] = {}
    for m_el in sel.xpath("//meta[starts-with(@name, 'twitter:')]"):
        name = (m_el.attrib.get("name") or "").strip()
        val = (m_el.attrib.get("content") or "").strip()
        if name:
            tw_dict[name] = val
    twitter = [tw_dict] if tw_dict else []

    microdata: List[Any] = []
    if sel.xpath("//*[@itemscope or @itemtype]"):
        try:
            import extruct

            ext_res = extruct.extract(
                html_text,
                base_url=effective_base,
                uniform=True,
                syntaxes=["microdata"],
            )
            microdata = ext_res.get("microdata") or []
        except Exception:
            pass

    schema_types: Set[str] = set()
    _collect_schema_types(json_ld_items, schema_types)
    _collect_schema_types(microdata, schema_types)

    meta_refresh = (
        sel.xpath(
            "//meta[translate(@http-equiv,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='refresh']/@content"
        ).get()
        or ""
    ).strip()

    mixed_content_urls: List[str] = []
    if url.lower().startswith("https://"):
        mc_seen: Set[str] = set()
        for raw_res in (
            sel.xpath("//img/@src").getall()
            + sel.xpath("//script/@src").getall()
            + sel.xpath("//link[contains(translate(@rel,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'stylesheet')]/@href").getall()
            + sel.xpath("//iframe/@src").getall()
        ):
            r_clean = (raw_res or "").strip()
            if r_clean.lower().startswith("http://") and r_clean not in mc_seen:
                mc_seen.add(r_clean)
                mixed_content_urls.append(r_clean)

    schemas = {
        "json-ld": json_ld_items,
        "opengraph": opengraph,
        "microdata": microdata,
        "twitter": twitter,
        "schema_types": sorted(schema_types),
        "json_ld_valid": json_ld_valid,
        "json_ld_error": json_ld_err,
    }
    if meta_refresh:
        schemas["meta_refresh"] = meta_refresh
    if mixed_content_urls:
        schemas["mixed_content_urls"] = mixed_content_urls[:25]

    # 10. Custom Extractions
    custom_out: Dict[str, Any] = {}
    if custom_extractors:
        for field_name, expr in custom_extractors.items():
            try:
                if expr.startswith("xpath:"):
                    custom_out[field_name] = sel.xpath(expr[6:].strip()).getall()
                elif expr.startswith("css:"):
                    custom_out[field_name] = sel.css(expr[4:].strip()).getall()
                elif expr.startswith("regex:"):
                    custom_out[field_name] = re.findall(expr[6:].strip(), html_text)
                else:
                    custom_out[field_name] = sel.css(expr).getall()
            except Exception as exc:
                custom_out[field_name] = {"error": str(exc)}

    # 11. Indexability assessment (normalize UTF-8 vs percent-encoded forms before comparing)
    directives_combined = ", ".join(filter(None, [meta_robots, x_robots])).lower()
    if "noindex" in directives_combined:
        indexability = "Non-Indexable"
        idx_status = "noindex"
    elif canonical and normalize_url_key(canonical) != normalize_url_key(url):
        indexability = "Non-Indexable"
        idx_status = "Canonicalised"
    else:
        indexability = "Indexable"
        idx_status = "Indexable"

    page = UnifiedCrawlPage(
        url=url,
        final_url=url,
        status_code=status_code,
        content_type=content_type or "text/html",
        response_time_ms=round(response_time_ms, 1),
        size_bytes=size_bytes,
        crawl_depth=depth,
        engine_source=engine_source,
        title=title,
        title_length=len(title),
        title_pixel_width=estimate_pixel_width(title, is_title=True),
        title_count=title_count,
        meta_description=meta_desc,
        meta_desc_length=len(meta_desc),
        meta_desc_pixel_width=estimate_pixel_width(meta_desc, is_title=False),
        meta_desc_count=meta_desc_count,
        h1=headings["h1"],
        h2=headings["h2"],
        h3=headings["h3"],
        h4=headings["h4"],
        h5=headings["h5"],
        h6=headings["h6"],
        lang=lang,
        charset=charset,
        viewport=viewport,
        canonical=canonical,
        canonicals=canon_hrefs,
        canonical_header=canonical_header,
        meta_robots=meta_robots,
        x_robots_tag=x_robots,
        blocked_by_robots_txt=False,
        indexability=indexability,
        indexability_status=idx_status,
        hreflang=hreflangs,
        pagination_next=pag_next,
        pagination_prev=pag_prev,
        is_paginated=is_paginated,
        word_count=word_count,
        clean_text_hash=clean_text_hash,
        simhash_64=simhash_64,
        text_html_ratio=text_html_ratio,
        internal_links=internal_links,
        external_links=external_links,
        outlinks_count=len(internal_links),
        external_outlinks_count=len(external_links),
        images=images[:50],
        images_total=len(images),
        images_missing_alt=images_missing_alt,
        schemas=schemas,
        security_headers=security_headers,
        response_headers=hdrs_lower,
        custom_extractions=custom_out,
        raw_html=html_text[:250000],
    )
    return page, edges
