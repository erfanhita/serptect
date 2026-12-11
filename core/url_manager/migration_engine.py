"""
SerpTect — Deterministic URL Migration & Architecture Engine
Consolidates live XML sitemaps, read-only WordPress inventory, WordPress Redirection plugin rules,
16-month GSC performance data, page architecture mapping, article pruning decisions, and tag audit
plans into a 100% validated, zero-chain, zero-duplicate, Persian-free, dateless URL Migration Master.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from core.security.path_guard import PathGuard
from core.url_manager.taxonomy import (
    CREATE_PAGE_ID_TO_NEW,
    DEDUPLICATED_CREATE_IDS,
    DOMAIN_BASE,
    GROUP_LABELS_FA,
    GSC_LEGACY_EXPLICIT,
    ISSUE_LABELS_FA,
    LEGACY_AUDIT_TO_NEW,
    LIVE_PATH_TO_NEW,
    PRUNED_DEAD_LEGACY_URLS,
    PRUNED_DEAD_WP_REDIRECTION_SOURCES,
    SECTION_LABELS_FA,
    WP_REDIRECTION_SEMANTIC_OVERRIDES,
    _detect_url_issues,
    _encode_path_rfc3986,
    _full_url,
    _is_clean_ascii_slug,
    _norm_path,
)


class URLMigrationEngine:
    """Builds and validates a tenant's complete URL Migration & Architecture Master dataset."""

    def __init__(self, tenant_slug: str, workspace_root: Optional[Path] = None):
        self.tenant_slug = tenant_slug.strip().lower()
        if not re.fullmatch(r"[a-z0-9_-]+", self.tenant_slug):
            raise ValueError(f"Invalid tenant slug: {tenant_slug}")
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.guard = PathGuard(workspace_root=self.workspace_root)
        self.tenant_dir = self.guard.validate_tenant_access(
            str(self.workspace_root / "tenants" / self.tenant_slug),
            active_tenant_slug=self.tenant_slug,
            is_write=False,
        )
        self.data_dir = self.tenant_dir / "data"
        self.reports_dir = self.tenant_dir / "reports"
        self.domain = self._load_domain()

    def _load_domain(self) -> str:
        brief = self.tenant_dir / "project_brief.yaml"
        if brief.exists():
            txt = brief.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"primary_domain:\s*['\"]?(https?://[^\s'\"]+)", txt)
            if m:
                return m.group(1).rstrip("/")
        return DOMAIN_BASE

    def _load_json(self, path: Path) -> Any:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _load_csv(self, path: Path) -> List[Dict[str, str]]:
        if not path.exists():
            return []
        with open(path, mode="r", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    def _load_overrides(self) -> Dict[str, Any]:
        data = self._load_json(self.data_dir / "url_migration_overrides.json")
        return data if isinstance(data, dict) else {"redirects": {}, "new_pages": {}}

    def _load_gsc_by_path(self) -> Dict[str, Dict[str, Any]]:
        gsc = self._load_json(self.data_dir / "live_gsc_pages_16m.json")
        agg: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {"clicks": 0, "impressions": 0, "pos_weighted": 0.0, "variants": set()}
        )
        if not gsc or not isinstance(gsc.get("rows"), list):
            return {}
        for row in gsc["rows"]:
            raw = row["keys"][0]
            sp = urlsplit(raw)
            p = _norm_path(sp.path)
            clicks = int(row.get("clicks", 0) or 0)
            impr = int(row.get("impressions", 0) or 0)
            pos = float(row.get("position", 0.0) or 0.0)
            entry = agg[p]
            entry["clicks"] += clicks
            entry["impressions"] += impr
            entry["pos_weighted"] += pos * max(impr, 1)
            entry["variants"].add(f"{sp.scheme}://{sp.netloc}")
        out: Dict[str, Dict[str, Any]] = {}
        for p, v in agg.items():
            denom = max(v["impressions"], 1)
            out[p] = {
                "clicks": v["clicks"],
                "impressions": v["impressions"],
                "avg_pos": round(v["pos_weighted"] / denom, 1) if v["impressions"] > 0 else None,
                "variants": sorted(v["variants"]),
            }
        return out

    def _resolve_target_for_any_wp_path(self, raw_url_or_path: str) -> Tuple[str, str]:
        """Follows any old WP path (even chained ones) to its single-hop final custom-site target."""
        p = _norm_path(raw_url_or_path)
        if p in LIVE_PATH_TO_NEW:
            return LIVE_PATH_TO_NEW[p][0], LIVE_PATH_TO_NEW[p][1]
        if p in LEGACY_AUDIT_TO_NEW:
            return LEGACY_AUDIT_TO_NEW[p][0], LEGACY_AUDIT_TO_NEW[p][1]
        if p in GSC_LEGACY_EXPLICIT:
            return GSC_LEGACY_EXPLICIT[p][0], GSC_LEGACY_EXPLICIT[p][1]
        if p.startswith("/category/"):
            return "/blog", "BLOG"
        return "/services", "SERVICES"

    def _load_inputs(self) -> Dict[str, Any]:
        live_crawl = self._load_json(self.data_dir / "live_full_crawl_and_trace.json") or {}
        live_traced_by_path = {
            _norm_path(k_raw): v_trace
            for k_raw, v_trace in (live_crawl.get("traced") or {}).items()
        }
        opp_rows = self._load_csv(self.reports_dir / "New_Page_Opportunities.csv")
        opp_vol_by_id: Dict[str, int] = {}
        for o in opp_rows:
            oid = (o.get("Opportunity ID") or "").strip()
            try:
                opp_vol_by_id[oid] = int(float(o.get("Search Volume") or 0))
            except Exception:
                opp_vol_by_id[oid] = 0

        return {
            "overrides": self._load_overrides(),
            "gsc_map": self._load_gsc_by_path(),
            "sm_data": self._load_json(self.data_dir / "live_sitemaps_current.json") or {},
            "wp_inv": self._load_json(self.data_dir / "wp_live_inventory_readonly.json") or {},
            "wp_red": self._load_json(self.data_dir / "wp_redirection_rules_readonly.json") or {},
            "legacy_traces": self._load_json(self.data_dir / "live_legacy_url_traces.json") or {},
            "live_traced_by_path": live_traced_by_path,
            "arch_rows": self._load_csv(self.reports_dir / "page_architecture_mapping.csv"),
            "tag_rows": self._load_csv(self.reports_dir / "tag_audit_and_redirect_plan.csv"),
            "opp_vol_by_id": opp_vol_by_id,
        }

    def _index_existing_inventory(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        wp_by_path: Dict[str, Dict[str, Any]] = {}
        for p in inputs["wp_inv"].get("posts", []):
            wp_by_path[_norm_path(p.get("link", ""))] = {
                "wp_type": "post", "wp_id": p.get("id"), "title": (p.get("title") or "").strip(), "categories": p.get("categories", [])
            }
        for pg in inputs["wp_inv"].get("pages", []):
            wp_by_path[_norm_path(pg.get("link", ""))] = {
                "wp_type": "page", "wp_id": pg.get("id"), "title": (pg.get("title") or "").strip(), "categories": []
            }

        sm_by_path: Dict[str, Dict[str, Any]] = {}
        sitemap_breakdown: List[Dict[str, Any]] = []
        for s in inputs["sm_data"].get("sitemaps", []):
            sm_name = s["sitemap"].rsplit("/", 1)[-1]
            persian_cnt = dated_cnt = issue_cnt = 0
            for u in s.get("urls", []):
                p = _norm_path(u.get("loc", ""))
                sm_by_path[p] = {"sitemap": sm_name, "sitemap_url": s["sitemap"], "lastmod": u.get("lastmod", "")}
                has_p = bool(re.search(r"[\u0600-\u06FF]", p))
                has_d = bool(re.search(r"^/20\d\d/\d\d/\d\d/", p))
                persian_cnt += int(has_p)
                dated_cnt += int(has_d)
                issue_cnt += int(has_p or has_d or sm_name in ("znpb_template_mngr-sitemap.xml", "category-sitemap.xml"))
            sitemap_breakdown.append({
                "sitemap_name": sm_name,
                "sitemap_url": s["sitemap"],
                "lastmod": s.get("lastmod", ""),
                "total_urls": len(s.get("urls", [])),
                "persian_urls": persian_cnt,
                "dated_urls": dated_cnt,
                "needs_fix_urls": issue_cnt,
            })

        arch_by_ex_path: Dict[str, Dict[str, str]] = {}
        for r in inputs["arch_rows"]:
            pid = (r.get("Page ID") or "").strip()
            ex = (r.get("Existing URL") or "").strip()
            if not ex or ex in ("NONE", "-") or pid in ("BRD-P1-15", "BRD-P2-19", "BRD-P2-26", "CB-P1-002", "CB-P1-054", "CB-P2-086"):
                continue
            p = _norm_path(ex)
            if p not in arch_by_ex_path:
                arch_by_ex_path[p] = r

        return {
            "wp_by_path": wp_by_path,
            "sm_by_path": sm_by_path,
            "sitemap_breakdown": sitemap_breakdown,
            "arch_by_ex_path": arch_by_ex_path,
        }

    def _build_redirect_row_emitter(self, inputs: Dict[str, Any], inv: Dict[str, Any]):
        redirect_map: List[Dict[str, Any]] = []
        seen_sources: set[str] = set()
        rule_seq = {"URL": 0, "RED": 0, "LEG": 0, "TAG": 0, "CAT": 0, "TMP": 0, "AUD": 0}
        overrides = inputs["overrides"]
        gsc_map = inputs["gsc_map"]
        live_traced_by_path = inputs["live_traced_by_path"]
        sm_by_path = inv["sm_by_path"]
        wp_by_path = inv["wp_by_path"]
        arch_by_ex_path = inv["arch_by_ex_path"]

        def add_redirect_row(
            prefix: str,
            record_group: str,
            source_path: str,
            target_path: str,
            target_section: str,
            http_action: str,
            parent_new_path: str,
            reason: str,
            page_id: str = "",
            page_title: str = "",
            primary_keyword: str = "",
            brand: str = "",
            search_intent: str = "",
            priority: str = "MEDIUM",
            wp_redirect_hits: int = 0,
            is_currently_404: bool = False,
            provenance: str = "FIELD_OBSERVED",
        ) -> None:
            norm_src = _norm_path(source_path)
            if not norm_src or norm_src in seen_sources:
                return
            seen_sources.add(norm_src)

            rule_seq[prefix] += 1
            rid = f"{prefix}-{rule_seq[prefix]:03d}"
            ov = (overrides.get("redirects") or {}).get(norm_src) or {}
            final_target_path = _norm_path(ov["target_path"]) if ov.get("target_path") else target_path
            final_http_action = ov.get("http_action") or http_action
            impl_status = ov.get("implementation_status") or ("APPROVED" if final_http_action == "KEEP_200" else "PENDING")

            sm_info = sm_by_path.get(norm_src)
            wp_info = wp_by_path.get(norm_src)
            gsc_info = gsc_map.get(norm_src, {})
            arch_info = arch_by_ex_path.get(norm_src, {})
            crawl_info = live_traced_by_path.get(norm_src) or {}
            live_first = crawl_info.get("first_status")
            live_final = crawl_info.get("final_status")
            live_inlinks = len(crawl_info.get("internal_link_sources") or [])

            if live_first == 200 and live_final == 200:
                live_http_label = "200"
            elif live_first in (301, 302, 307, 308) and live_final == 200:
                live_http_label = "301"
            elif live_first in (301, 302, 307, 308) and live_final == 404:
                live_http_label = "301→404"
            elif live_final == 404:
                live_http_label = "404"
            elif live_final is not None:
                live_http_label = str(live_final)
            else:
                live_http_label = "404" if is_currently_404 else "200"
            effective_is_404 = is_currently_404 or (live_final == 404)

            resolved_title = page_title or (wp_info["title"] if wp_info else "") or arch_info.get("Page Name", "") or norm_src
            resolved_prio = priority or arch_info.get("Priority", "") or "MEDIUM"
            if arch_info.get("Priority"):
                resolved_prio = arch_info["Priority"]
            elif (gsc_info.get("clicks", 0) >= 30) or (wp_redirect_hits >= 40):
                resolved_prio = "CRITICAL"
            elif (gsc_info.get("clicks", 0) >= 5) or (gsc_info.get("impressions", 0) >= 200) or (wp_redirect_hits >= 10):
                resolved_prio = "HIGH"

            issues = _detect_url_issues(
                source_path=norm_src,
                target_path=final_target_path,
                target_section=target_section,
                record_group=record_group,
                http_action=final_http_action,
                is_currently_404=effective_is_404,
            )

            if final_target_path == "/":
                arch_level = 0
            elif final_target_path in ("/services", "/brands", "/blog", "/about", "/repair-request", "/faq", "/terms", "/careers"):
                arch_level = 1
            elif parent_new_path in ("/services", "/brands", "/blog"):
                arch_level = 2
            elif final_target_path:
                arch_level = 3
            else:
                arch_level = 0

            redirect_map.append({
                "rule_id": rid,
                "record_group": record_group,
                "record_group_fa": GROUP_LABELS_FA.get(record_group, record_group),
                "source_path": norm_src,
                "source_encoded_path": _encode_path_rfc3986(norm_src),
                "source_url": _full_url(norm_src, self.domain),
                "live_first_status": live_first,
                "live_final_status": live_final,
                "live_http_label": live_http_label,
                "live_inlinks_count": live_inlinks,
                "target_path": final_target_path,
                "target_url": _full_url(final_target_path, self.domain) if final_target_path else "",
                "http_action": final_http_action,
                "target_section": target_section,
                "target_section_fa": SECTION_LABELS_FA.get(target_section, target_section),
                "parent_new_path": parent_new_path,
                "parent_new_url": _full_url(parent_new_path, self.domain) if parent_new_path else "",
                "architecture_level": arch_level,
                "page_id": page_id or arch_info.get("Page ID", ""),
                "page_title": resolved_title,
                "primary_keyword": primary_keyword or arch_info.get("Primary Keyword", ""),
                "brand": brand or arch_info.get("Brand", ""),
                "search_intent": search_intent or arch_info.get("Search Intent", ""),
                "priority": resolved_prio,
                "url_issues": issues,
                "url_issues_fa": [ISSUE_LABELS_FA.get(i, i) for i in issues],
                "in_live_sitemap": bool(sm_info),
                "sitemap_source": sm_info["sitemap"] if sm_info else "",
                "wp_type": wp_info["wp_type"] if wp_info else "",
                "wp_id": wp_info["wp_id"] if wp_info else None,
                "wp_redirect_hits": wp_redirect_hits,
                "gsc_clicks_16m": gsc_info.get("clicks", 0),
                "gsc_impressions_16m": gsc_info.get("impressions", 0),
                "gsc_avg_pos": gsc_info.get("avg_pos"),
                "decision_reason": ov.get("notes") or reason,
                "data_provenance": "FIRST_PARTY_MEASURED" if gsc_info.get("impressions", 0) > 0 else provenance,
                "implementation_status": impl_status,
            })

        return redirect_map, seen_sources, add_redirect_row

    def _map_sitemap_and_categories(self, inputs: Dict[str, Any], seen_sources: set[str], add_redirect_row) -> None:
        live_path_map = dict(LIVE_PATH_TO_NEW)
        for s in inputs["sm_data"].get("sitemaps", []):
            sm_name = s["sitemap"].rsplit("/", 1)[-1]
            for u in s.get("urls", []):
                p = _norm_path(u["loc"])
                if p not in live_path_map:
                    t_path, t_sec = self._resolve_target_for_any_wp_path(p)
                    live_path_map[p] = (t_path, t_sec, "REDIRECT_301", "/" + t_sec.lower(), "Auto-matched live sitemap URL")
                t_path, t_sec, h_act, parent_p, reason = live_path_map[p]
                if sm_name == "page-sitemap.xml":
                    grp, pfx = "LIVE_SITEMAP_PAGE", "URL"
                elif sm_name == "post-sitemap.xml":
                    grp = "LIVE_SITEMAP_PAGE" if p == "/blog" else "LIVE_SITEMAP_POST"
                    pfx = "URL"
                elif sm_name == "category-sitemap.xml":
                    grp, pfx = "LIVE_SITEMAP_CATEGORY", "CAT"
                else:
                    grp, pfx = "LIVE_SITEMAP_TEMPLATE", "TMP"
                add_redirect_row(
                    prefix=pfx, record_group=grp, source_path=p, target_path=t_path,
                    target_section=t_sec, http_action=h_act, parent_new_path=parent_p,
                    reason=reason, provenance="FIELD_OBSERVED",
                )

        if "/category/general" not in seen_sources and "/category/general" in live_path_map:
            t_path, t_sec, h_act, parent_p, reason = live_path_map["/category/general"]
            add_redirect_row("CAT", "LIVE_SITEMAP_CATEGORY", "/category/general", t_path, t_sec, h_act, parent_p, reason)

    def _flatten_wp_redirections_and_legacy(
        self, inputs: Dict[str, Any], seen_sources: set[str], add_redirect_row
    ) -> Tuple[List[Dict[str, Any]], set[str], int]:
        gsc_map = inputs["gsc_map"]
        wp_red = inputs["wp_red"]
        legacy_traces = inputs["legacy_traces"]
        live_traced_by_path = inputs["live_traced_by_path"]

        wp_rule_lookup: Dict[str, str] = {}
        for it in wp_red.get("items", []):
            src_p = _norm_path(it.get("url", ""))
            ad = it.get("action_data", {})
            tgt_raw = ad.get("url", "") if isinstance(ad, dict) else str(ad)
            if src_p and tgt_raw:
                wp_rule_lookup[src_p] = _norm_path(tgt_raw)

        pruned_dead_rules_log: List[Dict[str, Any]] = []
        pruned_wp_red_sources: set[str] = set()

        for it in sorted(wp_red.get("items", []), key=lambda x: -(x.get("hits") or 0)):
            src_p = _norm_path(it.get("url", ""))
            if not src_p or src_p in seen_sources:
                continue
            if src_p in PRUNED_DEAD_WP_REDIRECTION_SOURCES:
                if src_p not in pruned_wp_red_sources:
                    pruned_wp_red_sources.add(src_p)
                    pruned_dead_rules_log.append({
                        "source_path": src_p,
                        "origin": "WP_REDIRECTION_DEAD_2017",
                        "wp_rule_id": it.get("id"),
                        "wp_hits": int(it.get("hits") or 0),
                        "gsc_clicks_16m": gsc_map.get(src_p, {}).get("clicks", 0),
                        "gsc_impressions_16m": gsc_map.get(src_p, {}).get("impressions", 0),
                        "reason": PRUNED_DEAD_WP_REDIRECTION_SOURCES[src_p],
                    })
                continue

            if src_p in WP_REDIRECTION_SEMANTIC_OVERRIDES:
                final_t_path, final_t_sec, override_note = WP_REDIRECTION_SEMANTIC_OVERRIDES[src_p]
                parent_p = "/" + final_t_sec.lower() if final_t_sec in ("SERVICES", "BRANDS", "BLOG") else "/"
                add_redirect_row(
                    prefix="RED", record_group="WP_REDIRECTION_FLATTENED", source_path=src_p,
                    target_path=final_t_path, target_section=final_t_sec, http_action="REDIRECT_301",
                    parent_new_path=parent_p, reason=override_note,
                    page_title=f"WP Redirect Rule Override #{it.get('id')}",
                    wp_redirect_hits=int(it.get("hits") or 0), provenance="FIRST_PARTY_MEASURED",
                )
                continue

            cur = src_p
            visited = {cur}
            hops_followed = 0
            while cur in wp_rule_lookup:
                nxt = wp_rule_lookup[cur]
                if nxt in visited:
                    break
                visited.add(nxt)
                cur = nxt
                hops_followed += 1
            final_t_path, final_t_sec = self._resolve_target_for_any_wp_path(cur)
            chain_note = " (multi-hop legacy chain flattened)" if hops_followed > 1 else ""
            if not final_t_path:
                add_redirect_row(
                    prefix="RED", record_group="WP_REDIRECTION_FLATTENED", source_path=src_p,
                    target_path="", target_section="REMOVED", http_action="GONE_410", parent_new_path="",
                    reason=f"Legacy WordPress Redirection plugin rule (ID #{it.get('id')}, {it.get('hits', 0)} hits) pointing to removed/irrelevant post — mapped to 410 Gone",
                    page_title=f"Legacy WP Redirect Rule #{it.get('id')}",
                    wp_redirect_hits=int(it.get("hits") or 0), provenance="FIRST_PARTY_MEASURED",
                )
            else:
                parent_p = "/" + final_t_sec.lower() if final_t_sec in ("SERVICES", "BRANDS", "BLOG") else "/"
                add_redirect_row(
                    prefix="RED", record_group="WP_REDIRECTION_FLATTENED", source_path=src_p,
                    target_path=final_t_path, target_section=final_t_sec, http_action="REDIRECT_301",
                    parent_new_path=parent_p,
                    reason=f"Flattened WordPress Redirection plugin rule (ID #{it.get('id')}, {it.get('hits', 0)} hits) to final destination in 1 hop{chain_note}",
                    page_title=f"Legacy WP Redirect Rule #{it.get('id')}",
                    wp_redirect_hits=int(it.get("hits") or 0), provenance="FIRST_PARTY_MEASURED",
                )

        for dead_p, dead_reason in PRUNED_DEAD_LEGACY_URLS.items():
            pruned_dead_rules_log.append({
                "source_path": dead_p,
                "origin": "DEAD_404_OR_TYPO_PRUNED",
                "wp_rule_id": None,
                "wp_hits": 0,
                "gsc_clicks_16m": gsc_map.get(dead_p, {}).get("clicks", 0),
                "gsc_impressions_16m": gsc_map.get(dead_p, {}).get("impressions", 0),
                "reason": dead_reason,
            })

        for src_p, (t_path, t_sec, h_act, reason) in LEGACY_AUDIT_TO_NEW.items():
            if src_p not in seen_sources:
                parent_p = "/blog" if t_sec == "BLOG" else ("/services" if t_sec == "SERVICES" else "")
                add_redirect_row(
                    prefix="AUD", record_group="TRASHED_OR_AUDIT_LEGACY", source_path=src_p,
                    target_path=t_path, target_section=t_sec, http_action=h_act,
                    parent_new_path=parent_p, reason=reason, provenance="FIRST_PARTY_MEASURED",
                )

        for src_p, (t_path, t_sec, h_act, reason) in GSC_LEGACY_EXPLICIT.items():
            if src_p not in seen_sources:
                trace_info = legacy_traces.get(src_p + "/") or legacy_traces.get(src_p) or []
                crawl_st = (live_traced_by_path.get(src_p) or {}).get("final_status")
                is_404 = bool((trace_info and trace_info[0][0] == 404) or crawl_st == 404)
                parent_p = "/" + t_sec.lower() if t_sec in ("SERVICES", "BRANDS", "BLOG") else "/"
                add_redirect_row(
                    prefix="LEG", record_group="GSC_LEGACY_RECOVERY", source_path=src_p,
                    target_path=t_path, target_section=t_sec, http_action=h_act,
                    parent_new_path=parent_p, reason=reason,
                    page_title=f"Historical URL / Internal Link ({src_p})",
                    is_currently_404=is_404, provenance="FIRST_PARTY_MEASURED",
                )

        dormant_tags_count = 0
        for tr in inputs["tag_rows"]:
            rec = (tr.get("recommended_action") or "").strip().upper()
            src_p = _norm_path(tr.get("url", ""))
            if "301" in rec and src_p and src_p not in seen_sources:
                final_t_path, final_t_sec = self._resolve_target_for_any_wp_path(tr.get("target_url", ""))
                add_redirect_row(
                    prefix="TAG", record_group="TAG_HIGH_EQUITY", source_path=src_p,
                    target_path=final_t_path, target_section=final_t_sec, http_action="MERGE_301",
                    parent_new_path="/" + final_t_sec.lower() if final_t_sec in ("SERVICES", "BRANDS") else "/",
                    reason=f"High-demand tag from tag audit — direct 1-hop redirect to new target ({tr.get('redirect_condition_rule', '')})",
                    page_title=f"Tag: {tr.get('tag_slug', src_p)}",
                    primary_keyword=tr.get("tag_slug", ""), provenance="FIRST_PARTY_MEASURED",
                )
            elif "410" in rec:
                dormant_tags_count += 1

        return pruned_dead_rules_log, pruned_wp_red_sources, dormant_tags_count

    def _build_new_pages_and_blueprint(
        self, inputs: Dict[str, Any], redirect_map: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        arch_by_id = {(r.get("Page ID") or "").strip(): r for r in inputs["arch_rows"]}
        overrides = inputs["overrides"]
        opp_vol_by_id = inputs["opp_vol_by_id"]

        deduplication_log = [
            {
                "page_id": dup_id,
                "page_name": arch_by_id.get(dup_id, {}).get("Page Name", dup_id),
                "primary_keyword": arch_by_id.get(dup_id, {}).get("Primary Keyword", ""),
                "legacy_proposed_url": arch_by_id.get(dup_id, {}).get("Proposed URL", ""),
                "resolved_canonical_path": resolved_path,
                "resolved_canonical_url": _full_url(resolved_path, self.domain),
                "reason": dup_reason,
            }
            for dup_id, (resolved_path, dup_reason) in DEDUPLICATED_CREATE_IDS.items()
        ]

        new_pages: List[Dict[str, Any]] = []

        def _append_new_page(pid: str, meta: Dict[str, Any]) -> None:
            t_path, t_sec, parent_p = CREATE_PAGE_ID_TO_NEW[pid]
            ov = (overrides.get("new_pages") or {}).get(pid) or {}
            final_path = _norm_path(ov["target_path"]) if ov.get("target_path") else t_path
            level = 1 if final_path in ("/services", "/brands") else (2 if parent_p in ("/services", "/brands", "/blog") else 3)
            new_pages.append({
                "page_id": pid,
                "page_name": meta.get("page_name") or pid,
                "target_path": final_path,
                "target_url": _full_url(final_path, self.domain),
                "target_section": t_sec,
                "target_section_fa": SECTION_LABELS_FA.get(t_sec, t_sec),
                "parent_new_path": parent_p,
                "parent_new_url": _full_url(parent_p, self.domain) if parent_p else "",
                "architecture_level": level,
                "primary_keyword": meta.get("primary_keyword", ""),
                "secondary_keywords": meta.get("secondary_keywords", ""),
                "brand": meta.get("brand", ""),
                "location": meta.get("location", "Global"),
                "attributes": meta.get("attributes", ""),
                "search_intent": meta.get("search_intent", ""),
                "search_volume": meta.get("search_volume", 0),
                "priority": meta.get("priority", "MEDIUM"),
                "confidence": meta.get("confidence", "HIGH"),
                "serp_evidence": meta.get("serp_evidence", ""),
                "conversion_potential": meta.get("conversion_potential", ""),
                "ctr_opportunity": meta.get("ctr_opportunity", ""),
                "future_value": meta.get("future_value", ""),
                "decision_reason": ov.get("notes") or meta.get("decision_reason", ""),
                "legacy_proposed_url": meta.get("legacy_proposed_url", ""),
                "data_provenance": meta.get("data_provenance", "THIRD_PARTY_ESTIMATE"),
                "implementation_status": ov.get("implementation_status") or "PENDING",
            })

        structural_hubs = [
            {
                "page_id": "HUB-SERVICES",
                "page_name": "Services Directory Hub (/services)",
                "primary_keyword": "core services",
                "secondary_keywords": "services directory, all services",
                "brand": "Multi-Brand",
                "location": "Global",
                "attributes": "Complete service directory hub",
                "search_intent": "TRANSACTIONAL",
                "search_volume": 0,
                "priority": "CRITICAL",
                "confidence": "HIGH",
                "serp_evidence": "Root hub structure for breadcrumbs and legacy category redirect consolidation",
                "conversion_potential": "High (Hypothesis — primary routing hub to specialized landing pages)",
                "ctr_opportunity": "High",
                "future_value": "Foundation for multi-level service hierarchy",
                "decision_reason": "Create structured /services hub to consolidate legacy WordPress category archives and standardize breadcrumbs",
                "legacy_proposed_url": "",
                "data_provenance": "MODEL_HYPOTHESIS",
            },
            {
                "page_id": "HUB-BRANDS",
                "page_name": "Supported Brands Directory Hub (/brands)",
                "primary_keyword": "supported brands",
                "secondary_keywords": "brand directory, brand pages",
                "brand": "Multi-Brand",
                "location": "Global",
                "attributes": "Brand directory hub",
                "search_intent": "COMMERCIAL",
                "search_volume": 0,
                "priority": "HIGH",
                "confidence": "HIGH",
                "serp_evidence": "Parent hub for brand landing pages (/brands/<brand>)",
                "conversion_potential": "Medium-High (Hypothesis — streamlines brand discovery)",
                "ctr_opportunity": "Medium",
                "future_value": "Internal linking hub for current and future brand pages",
                "decision_reason": "Create parent /brands page to organize brand hierarchy and BreadcrumbList schema",
                "legacy_proposed_url": "",
                "data_provenance": "MODEL_HYPOTHESIS",
            },
        ]
        for hub in structural_hubs:
            if hub["page_id"] in CREATE_PAGE_ID_TO_NEW:
                _append_new_page(hub["page_id"], hub)

        for pid in CREATE_PAGE_ID_TO_NEW:
            if pid in ("HUB-SERVICES", "HUB-BRANDS"):
                continue
            ar = arch_by_id.get(pid, {})
            if not ar:
                continue
            sv = opp_vol_by_id.get(pid, 0)
            _append_new_page(pid, {
                "page_name": ar.get("Page Name", ""),
                "primary_keyword": ar.get("Primary Keyword", ""),
                "secondary_keywords": ar.get("Secondary Keywords", ""),
                "brand": ar.get("Brand", ""),
                "location": ar.get("Location", "Global"),
                "attributes": ar.get("Attributes", ""),
                "search_intent": ar.get("Search Intent", ""),
                "search_volume": sv,
                "priority": ar.get("Priority", "MEDIUM"),
                "confidence": ar.get("Confidence", "HIGH"),
                "serp_evidence": ar.get("SERP Evidence", ""),
                "conversion_potential": ar.get("Conversion Potential", ""),
                "ctr_opportunity": ar.get("CTR Opportunity", ""),
                "future_value": ar.get("Future Value", ""),
                "decision_reason": ar.get("Decision Reason", "") + " | Normalized to clean ASCII kebab-case URL",
                "legacy_proposed_url": ar.get("Proposed URL", ""),
                "data_provenance": "THIRD_PARTY_ESTIMATE" if sv > 0 else "MODEL_HYPOTHESIS",
            })

        blueprint_by_path: Dict[str, Dict[str, Any]] = {}
        for row in redirect_map:
            if row["http_action"] == "GONE_410" or not row["target_path"]:
                continue
            tp = row["target_path"]
            if tp not in blueprint_by_path:
                blueprint_by_path[tp] = {
                    "target_path": tp,
                    "target_url": row["target_url"],
                    "origin": (
                        "MIGRATED_EXISTING"
                        if row["record_group"] in ("LIVE_SITEMAP_PAGE", "LIVE_SITEMAP_POST")
                        else ("REWRITE_RESTORE" if row["record_group"] == "TRASHED_OR_AUDIT_LEGACY" else "NEW_CREATE")
                    ),
                    "target_section": row["target_section"],
                    "target_section_fa": row["target_section_fa"],
                    "parent_new_path": row["parent_new_path"],
                    "architecture_level": row["architecture_level"],
                    "page_id": row["page_id"],
                    "page_name": row["page_title"],
                    "primary_keyword": row["primary_keyword"],
                    "brand": row["brand"],
                    "priority": row["priority"],
                    "inbound_redirects_count": 0,
                    "inbound_sources": [],
                    "inherited_gsc_clicks_16m": 0,
                    "inherited_gsc_impressions_16m": 0,
                    "inherited_wp_hits": 0,
                    "include_in_new_sitemap": True,
                }
            bp = blueprint_by_path[tp]
            if row["http_action"] != "KEEP_200":
                bp["inbound_redirects_count"] += 1
                bp["inbound_sources"].append(row["source_path"])
            bp["inherited_gsc_clicks_16m"] += row["gsc_clicks_16m"]
            bp["inherited_gsc_impressions_16m"] += row["gsc_impressions_16m"]
            bp["inherited_wp_hits"] += row["wp_redirect_hits"]
            if row["record_group"] in ("LIVE_SITEMAP_PAGE", "LIVE_SITEMAP_POST") and row["http_action"] in ("KEEP_200", "REDIRECT_301"):
                bp["origin"] = "MIGRATED_EXISTING"
                for src_k, dst_k in (("page_id", "page_id"), ("page_title", "page_name"), ("primary_keyword", "primary_keyword")):
                    if row[src_k]:
                        bp[dst_k] = row[src_k]

        for np in new_pages:
            tp = np["target_path"]
            bp = blueprint_by_path.setdefault(tp, {
                "target_path": tp,
                "target_url": np["target_url"],
                "origin": "NEW_CREATE",
                "target_section": np["target_section"],
                "target_section_fa": np["target_section_fa"],
                "parent_new_path": np["parent_new_path"],
                "architecture_level": np["architecture_level"],
                "page_id": np["page_id"],
                "page_name": np["page_name"],
                "primary_keyword": np["primary_keyword"],
                "brand": np["brand"],
                "priority": np["priority"],
                "inbound_redirects_count": 0,
                "inbound_sources": [],
                "inherited_gsc_clicks_16m": 0,
                "inherited_gsc_impressions_16m": 0,
                "inherited_wp_hits": 0,
                "include_in_new_sitemap": True,
            })
            bp.update({
                "origin": "NEW_CREATE",
                "page_id": np["page_id"],
                "page_name": np["page_name"],
                "primary_keyword": np["primary_keyword"],
                "brand": np["brand"],
                "priority": np["priority"],
                "parent_new_path": np["parent_new_path"],
                "architecture_level": np["architecture_level"],
            })

        target_site_blueprint = sorted(
            blueprint_by_path.values(),
            key=lambda x: (x["architecture_level"], x["target_section"], x["target_path"]),
        )
        return new_pages, deduplication_log, target_site_blueprint

    @staticmethod
    def _build_server_rules(dormant_tags_count: int, domain: str = DOMAIN_BASE) -> List[Dict[str, Any]]:
        clean_dom = domain.rstrip("/")
        host = clean_dom.split("://", 1)[-1]
        return [
            {"id": "SRV-01", "rule_type": "PROTOCOL_HOST_CANONICAL", "pattern": f"http://www.{host}/* , http://{host}/* , https://www.{host}/*", "target": f"{clean_dom}/$1", "status_code": 301, "priority": "CRITICAL", "reason": "Flatten multi-hop http/www canonicalization into a single 301 hop"},
            {"id": "SRV-02", "rule_type": "TRAILING_SLASH_NORMALIZE", "pattern": "^/(.+)/$", "target": "/$1", "status_code": 301, "priority": "HIGH", "reason": "Standardize all custom site URLs without trailing slash (except root /)"},
            {"id": "SRV-03", "rule_type": "LOWERCASE_NORMALIZE", "pattern": "Any path containing uppercase letters (A-Z)", "target": "Lowercase path (a-z)", "status_code": 301, "priority": "MEDIUM", "reason": "Prevent duplicate content caused by case sensitivity on Linux/Next.js servers"},
            {"id": "SRV-04", "rule_type": "WP_BUILDER_CLEANUP", "pattern": "^/znpb_template_mngr/.*$", "target": "NONE (410 Gone)", "status_code": 410, "priority": "CRITICAL", "reason": "Remove leaked page-builder template URLs from sitemap index"},
            {"id": "SRV-05", "rule_type": "WP_DORMANT_TAGS_WILDCARD", "pattern": "^/tag/.*$", "target": "NONE (410 Gone)", "status_code": 410, "priority": "HIGH", "reason": f"Deindex {dormant_tags_count} zero-demand WordPress tag archives (runs after explicit tag 301 overrides)"},
            {"id": "SRV-06", "rule_type": "WP_SYSTEM_PATHS_CLEANUP", "pattern": "^/(wp-admin|wp-includes|wp-login\\.php|xmlrpc\\.php|author|feed|comments/feed|trackback)(/.*)?$", "target": "NONE (410 Gone)", "status_code": 410, "priority": "MEDIUM", "reason": "Stop search bots from wasting crawl budget on legacy WordPress system endpoints"},
            {"id": "SRV-07", "rule_type": "CATEGORY_PAGING_FALLBACK", "pattern": "^/category/services/page/[0-9]+/?$", "target": "/services", "status_code": 301, "priority": "HIGH", "reason": "Redirect paginated service category pages to the /services hub in 1 hop"},
            {"id": "SRV-08", "rule_type": "BLOG_CATEGORY_PAGING_FALLBACK", "pattern": "^/category/[^/]+/page/[0-9]+/?$", "target": "/blog", "status_code": 301, "priority": "MEDIUM", "reason": "Redirect paginated blog category archives to /blog in 1 hop"},
            {"id": "SRV-09", "rule_type": "BLOG_ARCHIVE_PAGING_FALLBACK", "pattern": "^/blog/page/[0-9]+/?$", "target": "/blog", "status_code": 301, "priority": "HIGH", "reason": "Redirect paginated blog archive URLs to /blog in 1 hop"},
            {"id": "SRV-10", "rule_type": "ROOT_PAGING_FALLBACK", "pattern": "^/page/[0-9]+/?$", "target": "/", "status_code": 301, "priority": "MEDIUM", "reason": "Redirect root WordPress pagination (/page/2+) to the homepage in 1 hop"},
        ]

    @staticmethod
    def _evaluate_qa_gates(
        inputs: Dict[str, Any],
        inv: Dict[str, Any],
        redirect_map: List[Dict[str, Any]],
        new_pages: List[Dict[str, Any]],
        target_site_blueprint: List[Dict[str, Any]],
        seen_sources: set[str],
        pruned_wp_red_sources: set[str],
    ) -> Dict[str, Any]:
        redirect_sources_set = {r["source_path"] for r in redirect_map if r["http_action"] != "KEEP_200"}
        all_new_paths = [bp["target_path"] for bp in target_site_blueprint]

        chains_found = [r["rule_id"] for r in redirect_map if r["http_action"] in ("REDIRECT_301", "MERGE_301") and r["target_path"] in redirect_sources_set]
        loops_found = [r["rule_id"] for r in redirect_map if r["http_action"] in ("REDIRECT_301", "MERGE_301") and r["source_path"] == r["target_path"]]
        empty_301_targets = [r["rule_id"] for r in redirect_map if r["http_action"] in ("REDIRECT_301", "MERGE_301") and not r["target_path"]]
        persian_in_new = [p for p in all_new_paths if re.search(r"[\u0600-\u06FF]", p)]
        dates_in_new = [p for p in all_new_paths if re.search(r"/20\d\d/\d\d", p)]
        non_ascii_in_new = [p for p in all_new_paths if not _is_clean_ascii_slug(p)]
        homepage_lazy_redirects = [r["rule_id"] for r in redirect_map if r["http_action"] in ("REDIRECT_301", "MERGE_301") and r["target_path"] == "/"]

        new_page_path_counts = Counter(np["target_path"] for np in new_pages)
        dup_new_pages = [p for p, c in new_page_path_counts.items() if c > 1]
        migrated_primary_paths = {
            r["target_path"]
            for r in redirect_map
            if r["record_group"] in ("LIVE_SITEMAP_PAGE", "LIVE_SITEMAP_POST") and r["http_action"] in ("KEEP_200", "REDIRECT_301")
        }
        overlap_new_vs_migrated = sorted(set(np["target_path"] for np in new_pages) & migrated_primary_paths)

        backed_new_site_paths = set(np["target_path"] for np in new_pages) | {
            r["target_path"]
            for r in redirect_map
            if r["http_action"] in ("KEEP_200", "REDIRECT_301")
            and r["record_group"] in ("LIVE_SITEMAP_PAGE", "LIVE_SITEMAP_POST")
            and r["target_path"]
        }
        unbacked_301_targets = sorted({
            r["target_path"]
            for r in redirect_map
            if r["http_action"] in ("REDIRECT_301", "MERGE_301")
            and r["target_path"]
            and r["target_path"] not in backed_new_site_paths
        })

        pagination_regexes = [
            re.compile(r"^/category/[^/]+/page/[0-9]+$"),
            re.compile(r"^/blog/page/[0-9]+$"),
            re.compile(r"^/page/[0-9]+$"),
        ]
        static_asset_rx = re.compile(r"\.(webp|jpe?g|png|gif|svg|ico|css|js|woff2?|ttf|eot|mp4|webm)$", re.I)
        live_crawled_200_missing = [
            cp for cp, cv in inputs["live_traced_by_path"].items()
            if cv.get("first_status") == 200
            and cp not in seen_sources
            and not static_asset_rx.search(cp)
            and not any(rx.match(cp) for rx in pagination_regexes)
        ]

        sm_by_path = inv["sm_by_path"]
        live_sitemap_total = len(sm_by_path)
        live_sitemap_covered = sum(1 for p in sm_by_path if p in seen_sources)
        wp_red_items = inputs["wp_red"].get("items", [])
        wp_red_total = len(wp_red_items)
        wp_red_covered = sum(1 for it in wp_red_items if _norm_path(it.get("url", "")) in seen_sources)
        wp_red_pruned_dead = sum(1 for it in wp_red_items if _norm_path(it.get("url", "")) in pruned_wp_red_sources)
        wp_red_accounted = wp_red_covered + wp_red_pruned_dead

        return {
            "passed": (
                not chains_found and not loops_found and not empty_301_targets
                and not unbacked_301_targets and not live_crawled_200_missing
                and not persian_in_new and not dates_in_new and not non_ascii_in_new
                and not homepage_lazy_redirects and not dup_new_pages and not overlap_new_vs_migrated
                and live_sitemap_covered == live_sitemap_total
                and wp_red_accounted == wp_red_total
            ),
            "redirect_chains_count": len(chains_found),
            "redirect_chains": chains_found,
            "redirect_loops_count": len(loops_found),
            "redirect_loops": loops_found,
            "empty_301_targets_count": len(empty_301_targets),
            "unbacked_301_targets_count": len(unbacked_301_targets),
            "unbacked_301_targets": unbacked_301_targets,
            "live_crawled_200_missing_count": len(live_crawled_200_missing),
            "live_crawled_200_missing": live_crawled_200_missing,
            "persian_in_new_urls_count": len(persian_in_new),
            "dates_in_new_urls_count": len(dates_in_new),
            "invalid_slug_format_count": len(non_ascii_in_new),
            "invalid_slugs": non_ascii_in_new,
            "homepage_lazy_redirects_count": len(homepage_lazy_redirects),
            "duplicate_new_pages_count": len(dup_new_pages),
            "overlap_new_vs_migrated_count": len(overlap_new_vs_migrated),
            "overlap_new_vs_migrated": overlap_new_vs_migrated,
            "live_sitemap_total": live_sitemap_total,
            "live_sitemap_covered": live_sitemap_covered,
            "live_sitemap_coverage_pct": round((live_sitemap_covered / max(live_sitemap_total, 1)) * 100, 1),
            "wp_redirection_total": wp_red_total,
            "wp_redirection_covered": wp_red_covered,
            "wp_redirection_pruned_dead": wp_red_pruned_dead,
            "wp_redirection_coverage_pct": round((wp_red_accounted / max(wp_red_total, 1)) * 100, 1),
        }

    def _assemble_payload(
        self,
        inputs: Dict[str, Any],
        inv: Dict[str, Any],
        redirect_map: List[Dict[str, Any]],
        new_pages: List[Dict[str, Any]],
        target_site_blueprint: List[Dict[str, Any]],
        server_rules: List[Dict[str, Any]],
        deduplication_log: List[Dict[str, Any]],
        pruned_dead_rules_log: List[Dict[str, Any]],
        validation_checks: Dict[str, Any],
        dormant_tags_count: int,
    ) -> Dict[str, Any]:
        issue_counts: Counter = Counter()
        group_counts: Counter = Counter()
        action_counts: Counter = Counter()
        section_counts: Counter = Counter()
        live_http_counts: Counter = Counter()
        for r in redirect_map:
            group_counts[r["record_group"]] += 1
            action_counts[r["http_action"]] += 1
            live_http_counts[r.get("live_http_label", "200")] += 1
            for iss in r["url_issues"]:
                issue_counts[iss] += 1
        for bp in target_site_blueprint:
            section_counts[bp["target_section"]] += 1

        summary = {
            "total_redirect_and_legacy_rows": len(redirect_map),
            "redirects_301_count": action_counts["REDIRECT_301"] + action_counts["MERGE_301"],
            "direct_301_count": action_counts["REDIRECT_301"],
            "merge_301_count": action_counts["MERGE_301"],
            "keep_200_count": action_counts["KEEP_200"],
            "gone_410_explicit_count": action_counts["GONE_410"],
            "dormant_tags_410_wildcard_count": dormant_tags_count,
            "pruned_dead_rules_count": len(pruned_dead_rules_log),
            "new_pages_create_count": len(new_pages),
            "deduplicated_create_prevented_count": len(deduplication_log),
            "final_new_site_pages_count": len(target_site_blueprint),
            "final_migrated_pages_count": sum(1 for bp in target_site_blueprint if bp["origin"] == "MIGRATED_EXISTING"),
            "final_new_created_pages_count": sum(1 for bp in target_site_blueprint if bp["origin"] == "NEW_CREATE"),
            "live_sitemap_urls_audited": validation_checks["live_sitemap_total"],
            "wp_redirection_rules_flattened": validation_checks["wp_redirection_covered"],
            "server_rules_count": len(server_rules),
            "gsc_clicks_protected_16m": sum(r["gsc_clicks_16m"] for r in redirect_map if r["http_action"] != "GONE_410"),
            "gsc_impressions_protected_16m": sum(r["gsc_impressions_16m"] for r in redirect_map if r["http_action"] != "GONE_410"),
            "wp_redirect_hits_preserved": sum(r["wp_redirect_hits"] for r in redirect_map),
            "persian_urls_fixed": issue_counts["PERSIAN_CHARS"],
            "dated_urls_fixed": issue_counts["DATE_IN_URL"],
            "truncated_slugs_fixed": issue_counts["TRUNCATED_SLUG"],
            "misplaced_commercial_fixed": issue_counts["MISPLACED_COMMERCIAL_IN_POST"],
            "gsc_404_recovered": issue_counts["CURRENT_404_WITH_TRAFFIC"],
            "live_http_counts": dict(live_http_counts),
            "issue_counts": dict(issue_counts),
            "group_counts": dict(group_counts),
            "action_counts": dict(action_counts),
            "target_section_counts": dict(section_counts),
        }

        sm_data = inputs["sm_data"]
        return {
            "schema_version": "url_migration_v1.1",
            "tenant_slug": self.tenant_slug,
            "domain": self.domain,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "migration_direction": "WordPress -> Custom Website (Clean English Flat Type-Prefixed URLs)",
            "data_provenance": {
                "sitemap_and_wp_inventory": "FIELD_OBSERVED",
                "gsc_16m_and_redirection_hits": "FIRST_PARTY_MEASURED",
                "keyword_volumes": "THIRD_PARTY_ESTIMATE",
                "url_architecture_strategy": "MODEL_HYPOTHESIS",
            },
            "url_standards": {
                "protocol_host": self.domain,
                "trailing_slash": False,
                "case": "lowercase",
                "charset": "ASCII English kebab-case (Zero Persian, Zero Finglish, Zero Dates)",
                "prefixes": {
                    "/": "Homepage",
                    "/services/<slug>": "Core service, brand+service, and sub-service landing pages",
                    "/brands/<brand>": "Brand hub pages",
                    "/parts/<slug>": "Genuine replacement parts catalog pages",
                    "/portfolio/<slug>": "Case studies and completed service reports",
                    "/blog/<slug>": "Guides, troubleshooting, error codes, and buying advice",
                    "/<utility>": "Standard utility pages (about, request, faq, terms, careers)",
                },
            },
            "summary": summary,
            "sitemap_audit": {
                "sitemap_index_url": sm_data.get("sitemap_index", f"{self.domain}/sitemap_index.xml"),
                "fetched_at_utc": sm_data.get("fetched_at_utc", ""),
                "total_urls": validation_checks["live_sitemap_total"],
                "sitemaps": inv["sitemap_breakdown"],
            },
            "validation_checks": validation_checks,
            "server_rules": server_rules,
            "deduplication_log": deduplication_log,
            "pruned_dead_rules_log": pruned_dead_rules_log,
            "redirect_map": redirect_map,
            "new_pages": new_pages,
            "target_site_blueprint": target_site_blueprint,
        }

    def build(self) -> Dict[str, Any]:
        """Executes the full deterministic URL migration and architecture synthesis."""
        inputs = self._load_inputs()
        inv = self._index_existing_inventory(inputs)
        redirect_map, seen_sources, add_redirect_row = self._build_redirect_row_emitter(inputs, inv)

        self._map_sitemap_and_categories(inputs, seen_sources, add_redirect_row)
        pruned_dead_rules_log, pruned_wp_red_sources, dormant_tags_count = (
            self._flatten_wp_redirections_and_legacy(inputs, seen_sources, add_redirect_row)
        )
        new_pages, deduplication_log, target_site_blueprint = self._build_new_pages_and_blueprint(inputs, redirect_map)
        server_rules = self._build_server_rules(dormant_tags_count, domain=self.domain)
        validation_checks = self._evaluate_qa_gates(
            inputs, inv, redirect_map, new_pages, target_site_blueprint, seen_sources, pruned_wp_red_sources
        )
        payload = self._assemble_payload(
            inputs, inv, redirect_map, new_pages, target_site_blueprint,
            server_rules, deduplication_log, pruned_dead_rules_log, validation_checks, dormant_tags_count
        )

        out_path = self.guard.validate_tenant_access(
            str(self.data_dir / "url_migration_master.json"),
            active_tenant_slug=self.tenant_slug,
            is_write=True,
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return payload


def build_tenant_url_migration(tenant_slug: str, workspace_root: Optional[Path] = None) -> Dict[str, Any]:
    return URLMigrationEngine(tenant_slug=tenant_slug, workspace_root=workspace_root).build()


def load_tenant_url_migration(
    tenant_slug: str, workspace_root: Optional[Path] = None, auto_build: bool = True
) -> Optional[Dict[str, Any]]:
    root = (workspace_root or Path.cwd()).resolve()
    clean = tenant_slug.strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]+", clean):
        raise ValueError(f"Invalid tenant slug: {tenant_slug}")
    guard = PathGuard(workspace_root=root)
    master_path = guard.validate_tenant_access(
        str(root / "tenants" / clean / "data" / "url_migration_master.json"),
        active_tenant_slug=clean,
        is_write=False,
    )
    if master_path.exists():
        return json.loads(master_path.read_text(encoding="utf-8"))
    if auto_build and (root / "tenants" / clean / "data" / "live_sitemaps_current.json").exists():
        return build_tenant_url_migration(clean, workspace_root=root)
    return None


def save_url_override(
    tenant_slug: str,
    item_type: str,
    item_key: str,
    target_path: Optional[str] = None,
    http_action: Optional[str] = None,
    implementation_status: Optional[str] = None,
    notes: Optional[str] = None,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persists a user override for a redirect rule or new page and rebuilds the master dataset safely."""
    root = (workspace_root or Path.cwd()).resolve()
    clean = tenant_slug.strip().lower()
    guard = PathGuard(workspace_root=root)
    ov_path = guard.validate_tenant_access(
        str(root / "tenants" / clean / "data" / "url_migration_overrides.json"),
        active_tenant_slug=clean,
        is_write=True,
    )
    overrides = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {"redirects": {}, "new_pages": {}}
    bucket = "redirects" if item_type == "redirect" else "new_pages"
    overrides.setdefault(bucket, {})
    key = _norm_path(item_key) if bucket == "redirects" else item_key.strip()
    cur = overrides[bucket].get(key, {})

    if target_path is not None:
        cleaned_target = _norm_path(target_path) if target_path.strip() else ""
        if cleaned_target and not _is_clean_ascii_slug(cleaned_target):
            raise ValueError("Target path must contain only lowercase ASCII letters, digits, and hyphens (no spaces, dates, or non-ASCII characters).")
        if cleaned_target and re.search(r"/20\d\d/\d\d", cleaned_target):
            raise ValueError("Dates (/YYYY/MM/) are not allowed in new target URLs.")
        cur["target_path"] = cleaned_target
    if http_action is not None:
        if http_action not in ("KEEP_200", "REDIRECT_301", "MERGE_301", "GONE_410"):
            raise ValueError(f"Invalid http_action: {http_action}")
        cur["http_action"] = http_action
    if implementation_status is not None:
        if implementation_status not in ("PENDING", "APPROVED", "IMPLEMENTED", "VERIFIED"):
            raise ValueError(f"Invalid implementation_status: {implementation_status}")
        cur["implementation_status"] = implementation_status
    if notes is not None:
        cur["notes"] = notes.strip()

    cur["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    overrides[bucket][key] = cur
    ov_path.write_text(json.dumps(overrides, ensure_ascii=False, indent=2), encoding="utf-8")
    return build_tenant_url_migration(clean, workspace_root=root)
