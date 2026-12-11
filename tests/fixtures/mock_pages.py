"""
SerpTect — Offline Test Fixtures
Provides synthetic HTTP responses, sitemaps, and keyword sets strictly for offline unit tests.
Isolated from production execution paths.
"""

from typing import Dict, Any

MOCK_SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://demo-store.example.com/</loc>
    <lastmod>2026-10-25</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/category/espresso-machines</loc>
    <lastmod>2026-10-26</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/product/la-marzocco-linea-mini</loc>
    <lastmod>2026-10-20</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/product/nuova-simonelli-appia-life</loc>
    <lastmod>2026-10-21</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/blog/espresso-machine-buying-guide</loc>
    <lastmod>2026-10-15</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/category/espresso-machines?sort=price_desc</loc>
    <lastmod>2026-10-26</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.5</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/tag/promotions</loc>
    <lastmod>2026-10-01</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.3</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/discontinued-model-2023</loc>
    <lastmod>2023-01-01</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.1</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/old-category</loc>
    <lastmod>2024-05-01</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.4</priority>
  </url>
</urlset>
"""

MOCK_HTML_PAGES: Dict[str, Dict[str, Any]] = {
    "https://demo-store.example.com/": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Demo Coffee Gear | Commercial & Home Espresso Equipment",
        "h1": ["Demo Coffee Gear: Commercial Espresso & Grinders"],
        "h2": ["Commercial Espresso Machines", "Pro Burr Grinders", "Barista Buying Guides"],
        "canonical": "https://demo-store.example.com/",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/category/espresso-machines",
            "https://demo-store.example.com/product/la-marzocco-linea-mini",
            "https://demo-store.example.com/blog/espresso-machine-buying-guide"
        ]
    },
    "https://demo-store.example.com/category/espresso-machines": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Commercial & Cafe Espresso Machines | Demo Coffee Gear",
        "h1": ["Commercial & Professional Espresso Machines"],
        "h2": ["Two-Group Espresso Machines", "Three-Group Machines", "Italian Manufacturer Brands"],
        "canonical": "https://demo-store.example.com/category/espresso-machines",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/",
            "https://demo-store.example.com/product/la-marzocco-linea-mini",
            "https://demo-store.example.com/product/nuova-simonelli-appia-life"
        ]
    },
    "https://demo-store.example.com/product/la-marzocco-linea-mini": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "La Marzocco Linea Mini Single-Group Espresso Machine | Demo Store",
        "h1": ["La Marzocco Linea Mini Single-Group Espresso"],
        "h2": ["Technical Specifications", "Expert Review", "Customer Reviews"],
        "canonical": "https://demo-store.example.com/product/la-marzocco-linea-mini",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/category/espresso-machines",
            "https://demo-store.example.com/"
        ]
    },
    "https://demo-store.example.com/product/nuova-simonelli-appia-life": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Nuova Simonelli Appia Life Two-Group Espresso Machine",
        "h1": ["Commercial Espresso Nuova Simonelli Appia Life"],
        "h2": ["Key Features", "Warranty & Support"],
        "canonical": "https://demo-store.example.com/product/nuova-simonelli-appia-life",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/category/espresso-machines"
        ]
    },
    "https://demo-store.example.com/blog/espresso-machine-buying-guide": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Complete Commercial Espresso Machine Buying Guide (2026)",
        "h1": ["How to Choose the Best Commercial Espresso Machine"],
        "h2": ["Single vs Dual vs Three-Group", "Dual Boiler & PID Temperature Control", "Cafe ROI Breakdown"],
        "canonical": "https://demo-store.example.com/blog/espresso-machine-buying-guide",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/category/espresso-machines",
            "https://demo-store.example.com/"
        ]
    },
    "https://demo-store.example.com/category/espresso-machines?sort=price_desc": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Espresso Machines - Sorted by Price Descending",
        "h1": ["Commercial Espresso Machines"],
        "h2": [],
        "canonical": "https://demo-store.example.com/category/espresso-machines?sort=price_desc",
        "robots_directive": "index, follow",
        "internal_links": ["https://demo-store.example.com/category/espresso-machines"]
    },
    "https://demo-store.example.com/tag/promotions": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Promotions Archive | Demo Coffee Gear",
        "h1": ["Equipment Promotions Archive"],
        "h2": [],
        "canonical": "https://demo-store.example.com/tag/promotions",
        "robots_directive": "noindex, follow",
        "internal_links": ["https://demo-store.example.com/"]
    },
    "https://demo-store.example.com/discontinued-model-2023": {
        "status_code": 404,
        "content_type": "text/html; charset=utf-8",
        "title": "Page Not Found - 404 Error",
        "h1": ["Page Not Found"],
        "h2": [],
        "canonical": "",
        "robots_directive": "noindex, nofollow",
        "internal_links": []
    },
    "https://demo-store.example.com/old-category": {
        "status_code": 301,
        "redirect_url": "https://demo-store.example.com/category/espresso-machines",
        "content_type": "text/html",
        "title": "Moved Permanently",
        "h1": [],
        "h2": [],
        "canonical": "",
        "robots_directive": "",
        "internal_links": []
    }
}
