"""
Deterministic Unit Tests covering all TechnicalIssueAuditor rules across 10+ SEO categories.
"""

from core.crawler.issue_auditor import TechnicalIssueAuditor
from core.crawler.models import LinkEdge, RedirectHop, UnifiedCrawlPage


def _good_page(url: str, title: str = "Valid SEO Title For Testing Purp", desc: str = "Valid meta description.", h1: str = "Unique Heading") -> UnifiedCrawlPage:
    return UnifiedCrawlPage(
        url=url,
        final_url=url,
        status_code=200,
        content_type="text/html",
        crawl_depth=1,
        title=title,
        title_length=len(title),
        title_pixel_width=320,
        title_count=1,
        meta_description=desc,
        meta_desc_length=len(desc),
        meta_desc_pixel_width=400,
        h1=[h1],
        h2=["Section Two"],
        canonical=url,
        canonicals=[url],
        word_count=300,
        clean_text_hash=f"hash_{url}",
        simhash_64="0123456789abcdef",
        inlinks_count=1,
        unique_inlinks_count=1,
        in_sitemap=True,
    )


def _issue_types(findings):
    return {f["issue_type"] for f in findings}


def test_auditor_http_soft404_and_redirect_rules():
    root = "https://example.com/"
    p_root = _good_page(root, h1="Home")
    p_root.crawl_depth = 0
    p_404 = UnifiedCrawlPage(url="https://example.com/missing", status_code=404, indexability="Non-Indexable")
    p_500 = UnifiedCrawlPage(url="https://example.com/crash", status_code=500, indexability="Non-Indexable")
    p_zero = UnifiedCrawlPage(url="https://example.com/timeout", status_code=0, indexability="Non-Indexable")
    p_soft404 = _good_page("https://example.com/soft", title="صفحه مورد نظر یافت نشد", h1="یافت نشد")

    # Redirects (also test order-independent graph walk when RedirectHop list is empty!)
    p_r1 = UnifiedCrawlPage(url="https://example.com/old", status_code=301, redirect_url="https://example.com/mid", indexability="Non-Indexable")
    p_r2 = UnifiedCrawlPage(url="https://example.com/mid", status_code=302, redirect_url="https://example.com/missing", indexability="Non-Indexable")
    p_la = UnifiedCrawlPage(url="https://example.com/loop-a", status_code=301, redirect_url="https://example.com/loop-b", indexability="Non-Indexable")
    p_lb = UnifiedCrawlPage(url="https://example.com/loop-b", status_code=301, redirect_url="https://example.com/loop-a", indexability="Non-Indexable")

    pages = [p_root, p_404, p_500, p_zero, p_soft404, p_r1, p_r2, p_la, p_lb]
    findings = TechnicalIssueAuditor.audit(pages=pages, root_url=root)
    types = _issue_types(findings)

    assert "HTTP_404" in types
    assert "HTTP_500" in types
    assert "NO_RESPONSE" in types
    assert "SOFT_404" in types
    assert "TEMPORARY_REDIRECT" in types
    assert "REDIRECT_CHAIN" in types
    assert "REDIRECT_LOOP" in types
    assert "REDIRECT_TO_BROKEN_URL" in types


def test_auditor_metadata_headings_canonicals_and_duplicates():
    root = "https://example.com/"
    p1 = _good_page("https://example.com/", title="", desc="", h1="")
    p1.crawl_depth = 0
    p1.h1 = []
    p1.h3 = ["Skipped Level Three"]
    p1.h2 = []
    p1.canonical = ""
    p1.canonicals = []

    p2 = _good_page("https://example.com/p2", title="Short", desc="X" * 180, h1="H1 First")
    p2.h1 = ["H1 First", "H1 Second"]
    p2.h2 = []
    p2.h3 = ["Skipped Level Three"]
    p2.in_sitemap = False
    p2.title_count = 2
    p2.canonicals = ["https://example.com/p2", "https://example.com/other"]

    p3 = _good_page("https://example.com/p3", title="Duplicate Title Text For Two Pages", desc="Shared Desc", h1="Shared H1")
    p3.clean_text_hash = "same_sha256"
    p3.simhash_64 = "ffffffffffffffff"
    p3.canonical = "https://example.com/p4"  # points to canonicalised p4 -> chain!

    p4 = _good_page("https://example.com/p4", title="Duplicate Title Text For Two Pages", desc="Shared Desc", h1="Shared H1")
    p4.clean_text_hash = "same_sha256"
    p4.simhash_64 = "ffffffffffffffff"
    p4.canonical = "https://example.com/p5"

    p5_long = _good_page("https://example.com/p5", title="W" * 70, desc="Unique desc", h1="Unique H1 p5")
    p5_long.title_pixel_width = 720
    p5_long.clean_text_hash = "near_a"
    p5_long.simhash_64 = "aaaaaaaaaaaaaaaa"

    p6_near = _good_page("https://example.com/p6", title="Unique Title Six", desc="Unique desc 6", h1="Unique H1 p6")
    p6_near.clean_text_hash = "near_b"
    p6_near.simhash_64 = "aaaaaaaaaaaaaaab"  # Hamming distance = 1 <= 3

    p7_nonidx = _good_page("https://example.com/p7")
    p7_nonidx.indexability = "Non-Indexable"
    p7_nonidx.meta_robots = "noindex"

    p8_canon_nonidx = _good_page("https://example.com/p8")
    p8_canon_nonidx.canonical = "https://example.com/p7"

    p9_404 = UnifiedCrawlPage(url="https://example.com/p9", status_code=404, indexability="Non-Indexable")
    p10_canon_404 = _good_page("https://example.com/p10")
    p10_canon_404.canonical = "https://example.com/p9"

    findings = TechnicalIssueAuditor.audit(
        pages=[p1, p2, p3, p4, p5_long, p6_near, p7_nonidx, p8_canon_nonidx, p9_404, p10_canon_404],
        root_url=root,
        sitemap_urls={"https://example.com/", "https://example.com/p7"},
    )
    types = _issue_types(findings)

    expected = {
        "MISSING_TITLE", "TITLE_TOO_SHORT", "TITLE_TOO_LONG", "MULTIPLE_TITLES", "DUPLICATE_TITLE",
        "MISSING_META_DESCRIPTION", "META_DESCRIPTION_TOO_LONG", "DUPLICATE_META_DESCRIPTION",
        "MISSING_H1", "MULTIPLE_H1", "DUPLICATE_H1", "SKIPPED_HEADING_LEVEL",
        "MISSING_CANONICAL", "MULTIPLE_CANONICALS", "CANONICAL_CHAIN",
        "CANONICAL_POINTS_TO_NON_INDEXABLE", "CANONICAL_POINTS_TO_NON_200",
        "NOINDEX_DIRECTIVE", "NON_INDEXABLE_IN_SITEMAP", "INDEXABLE_NOT_IN_SITEMAP",
        "EXACT_DUPLICATE_CONTENT", "NEAR_DUPLICATE_CONTENT",
    }
    assert expected.issubset(types), f"Missing rules: {expected - types}"


def test_auditor_links_robots_hreflang_pagination_images_security_and_js():
    root = "https://example.com/"
    p_root = _good_page("https://example.com/", h1="Root")
    p_root.crawl_depth = 0
    p_root.images_missing_alt = 2
    p_root.security_headers = {}  # Missing HSTS & X-Content-Type-Options on https depth 0
    p_root.schemas = {"json_ld_valid": False, "json_ld_error": "Missing @context"}
    p_root.js_dependent = True
    p_root.js_diff = {"issues": ["H1 rendered only via JS"]}
    p_root.hreflang = [
        {"lang": "fa-IR", "url": "https://example.com/"},
        {"lang": "en-US", "url": "https://example.com/en"},
        {"lang": "invalid_lang_code_123", "url": "https://example.com/bad"},
    ]
    p_root.pagination_next = "https://example.com/page-404"

    p_en = _good_page("https://example.com/en")
    p_en.hreflang = [{"lang": "en-US", "url": "https://example.com/en"}]  # Missing return tag & self ref on another page

    p_deep = _good_page("https://example.com/deep/page?a=1&b=2&c=3")
    p_deep.crawl_depth = 5
    p_deep.word_count = 40  # Thin content
    p_deep.hreflang = [{"lang": "fa-IR", "url": "https://example.com/something-else"}]  # Missing self ref

    p_orphan = _good_page("https://example.com/orphan-page")
    p_orphan.crawl_depth = 0
    p_orphan.inlinks_count = 0

    p_404 = UnifiedCrawlPage(url="https://example.com/page-404", status_code=404, indexability="Non-Indexable")
    p_301 = UnifiedCrawlPage(url="https://example.com/moved", status_code=301, redirect_url="https://example.com/en", indexability="Non-Indexable")
    p_robots = UnifiedCrawlPage(
        url="https://example.com/blocked", status_code=403, blocked_by_robots_txt=True, indexability="Non-Indexable"
    )

    links = [
        LinkEdge(source_url=root, target_url="https://example.com/page-404", anchor_text="click here", is_internal=True),
        LinkEdge(source_url=root, target_url="https://example.com/moved", anchor_text="moved page", is_internal=True),
        # Link to robots-blocked target MUST NOT trigger BROKEN_INTERNAL_LINK
        LinkEdge(source_url=root, target_url="https://example.com/blocked", anchor_text="blocked section", is_internal=True),
    ]

    findings = TechnicalIssueAuditor.audit(
        pages=[p_root, p_en, p_deep, p_orphan, p_404, p_301, p_robots],
        links=links,
        root_url=root,
        sitemap_urls={"https://example.com/blocked", "https://example.com/orphan-page"},
    )
    types = _issue_types(findings)

    expected = {
        "BLOCKED_BY_ROBOTS_TXT",
        "NON_INDEXABLE_IN_SITEMAP",
        "ORPHAN_PAGE",
        "DEEP_CRAWL_DEPTH",
        "BROKEN_INTERNAL_LINK",
        "INTERNAL_LINK_TO_REDIRECT",
        "GENERIC_ANCHOR_TEXT",
        "INVALID_HREFLANG_CODE",
        "HREFLANG_MISSING_RETURN_TAG",
        "HREFLANG_MISSING_SELF_REF",
        "BROKEN_PAGINATION_LINK",
        "MISSING_IMAGE_ALT",
        "THIN_CONTENT",
        "INVALID_JSON_LD",
        "FACETED_NAVIGATION_TRAP",
        "MISSING_HSTS_HEADER",
        "MISSING_X_CONTENT_TYPE_OPTIONS",
        "JS_DEPENDENT_SEO_ELEMENT",
    }
    assert expected.issubset(types), f"Missing rules: {expected - types}"

    broken_targets = [f["issue_summary"] for f in findings if f["issue_type"] == "BROKEN_INTERNAL_LINK"]
    assert all("/blocked" not in s for s in broken_targets)


def test_auditor_sf_parity_mixed_content_viewport_og_url_hygiene_nofollow_and_js_runtime():
    root = "https://example.com/"
    p_root = _good_page(root, h1="Home")
    p_root.crawl_depth = 0
    p_root.viewport = "width=device-width, initial-scale=1"
    p_root.schemas = {"opengraph": [{"og:title": "Home"}]}

    bad_url = "https://example.com/Bad_Category/" + ("very-long-slug-segment-" * 5)
    p_bad = _good_page(bad_url, h1="Bad Page")
    p_bad.viewport = ""
    p_bad.lang = "en"
    p_bad.images = [{"src": "http://cdn.example.com/insecure.jpg", "alt": "ok"}]
    p_bad.schemas = {
        "opengraph": [],
        "meta_refresh": "0; url=https://example.com/new",
        "mixed_content_urls": ["http://cdn.example.com/insecure.jpg"],
    }
    p_bad.js_diff = {
        "issues": [],
        "console_errors": ["Uncaught TypeError: cannot read property of null"],
        "blocked_by_robots_resources": [
            {"url": "https://example.com/static/app.js", "resource_type": "script"}
        ],
    }

    links = [
        LinkEdge(
            source_url=root,
            target_url=bad_url,
            anchor_text="bad page",
            is_internal=True,
            is_nofollow=True,
        )
    ]

    findings = TechnicalIssueAuditor.audit(pages=[p_root, p_bad], links=links, root_url=root)
    types = _issue_types(findings)

    expected = {
        "MIXED_CONTENT",
        "META_REFRESH_REDIRECT",
        "MISSING_VIEWPORT",
        "MISSING_OPENGRAPH",
        "URL_TOO_LONG",
        "URL_UPPERCASE_CHARS",
        "URL_CONTAINS_UNDERSCORE",
        "INTERNAL_NOFOLLOW_LINK",
        "JS_CONSOLE_ERRORS",
        "BLOCKED_RESOURCE_BY_ROBOTS",
    }
    assert expected.issubset(types), f"Missing SF parity rules: {expected - types}"
