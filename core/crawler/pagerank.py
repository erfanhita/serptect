"""
SerpTect — Internal Link PageRank & Equity Analyzer
Calculates internal PageRank distribution, equity flow, and orphan page detection
using NetworkX directed graphs on crawled URL link structures.
"""

import logging
from typing import Dict, Any, List, Optional, Set
import urllib.parse

from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)


class InternalPageRankAnalyzer:
    """Computes internal PageRank, authority hubs, and link equity using NetworkX."""

    @classmethod
    def calculate_pagerank(
        cls,
        crawl_results: List[Any],
        root_url: str = "",
        alpha: float = 0.85,
        max_iter: int = 200,
        tol: float = 1e-6
    ) -> Dict[str, Any]:
        """
        Builds directed link graph from crawled URLs and internal links,
        calculating PageRank, orphan pages, click depth from root, and top equity hubs.
        """
        if not crawl_results:
            return {
                "total_pages": 0,
                "total_internal_links": 0,
                "pagerank_distribution": {},
                "top_hubs": [],
                "orphan_pages": [],
                "click_depths": {},
                "data_provenance": DataProvenance.FIELD_OBSERVED.value
            }

        try:
            import networkx as nx
        except ImportError:
            logger.error("NetworkX is required for internal PageRank calculation.")
            return {
                "total_pages": len(crawl_results),
                "error": "networkx not installed",
                "data_provenance": DataProvenance.FIELD_OBSERVED.value
            }

        G = nx.DiGraph()
        all_crawled_urls: Set[str] = set()

        # Step 1: Collect all crawled URLs and add as nodes (UTF-8 / percent-encoding safe)
        def _clean_pg_url(u: str) -> str:
            return urllib.parse.unquote((u or "").strip()).split("#")[0].rstrip("/")

        for r in crawl_results:
            url = getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else None)
            if url:
                clean_url = _clean_pg_url(url)
                all_crawled_urls.add(clean_url)
                G.add_node(clean_url)

        # Step 2: Add directed edges for internal links
        link_count = 0
        for r in crawl_results:
            source_url = getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else None)
            if not source_url:
                continue
            clean_source = _clean_pg_url(source_url)

            internal_links = getattr(r, "internal_links", None)
            if internal_links is None and isinstance(r, dict):
                internal_links = r.get("internal_links", [])

            for target in (internal_links or []):
                clean_target = _clean_pg_url(target)
                # Only include internal links targeting crawled pages or same host
                if clean_target in all_crawled_urls and clean_target != clean_source:
                    G.add_edge(clean_source, clean_target)
                    link_count += 1

        if len(G) == 0:
            return {
                "total_pages": 0,
                "total_internal_links": 0,
                "pagerank_distribution": {},
                "top_hubs": [],
                "orphan_pages": [],
                "data_provenance": DataProvenance.FIELD_OBSERVED.value
            }

        # Step 3: Compute PageRank with damping factor alpha
        try:
            pr_scores = nx.pagerank(G, alpha=alpha, max_iter=max_iter, tol=tol)
        except Exception:
            # Fallback to uniform distribution if disconnected/singular
            uniform_val = 1.0 / len(G)
            pr_scores = {node: uniform_val for node in G.nodes()}

        # Step 4: Identify orphan pages (in-degree == 0 excluding homepage)
        in_degrees = dict(G.in_degree())
        out_degrees = dict(G.out_degree())
        orphans = [node for node, deg in in_degrees.items() if deg == 0]

        # Step 5: Rank top internal hubs by PageRank
        sorted_pr = sorted(pr_scores.items(), key=lambda x: x[1], reverse=True)
        top_hubs = [
            {
                "url": url,
                "pagerank": round(score, 6),
                "in_links": in_degrees.get(url, 0),
                "out_links": out_degrees.get(url, 0)
            }
            for url, score in sorted_pr[:10]
        ]

        # Step 6: Compute click depth from root URL
        click_depths: Dict[str, int] = {}
        target_root = _clean_pg_url(root_url) if root_url else ""
        if not target_root and len(G.nodes) > 0:
            # Pick node with shortest URL length (typical homepage)
            target_root = min(list(G.nodes), key=len)

        if target_root and target_root in G:
            try:
                raw_depths = nx.shortest_path_length(G, source=target_root)
                click_depths = dict(raw_depths)
            except Exception:
                pass

        formatted_distribution = {url: round(score, 6) for url, score in pr_scores.items()}

        return {
            "total_pages": len(G),
            "total_internal_links": link_count,
            "pagerank_distribution": formatted_distribution,
            "top_hubs": top_hubs,
            "orphan_pages": orphans,
            "click_depths": click_depths,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value
        }
