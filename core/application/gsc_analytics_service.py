"""
SerpTect — Google Search Console Analytics & Caching Service
Orchestrates read-only GSC API synchronization, persistent SQLite caching,
Jalali period comparison, HHI cannibalization, Z-score anomaly detection,
content decay, index health inspection, and explorer drilldowns.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from core.application.gsc_insights import (
    build_aligned_series,
    build_changes_payload,
    build_insights_payload,
)
from core.application.gsc_metrics import (
    COUNTRY_NAMES_FA,
    DEVICE_NAMES_FA,
    EXPECTED_CTR_BY_POS,
    PERSIAN_DIGITS,
    PERSIAN_MONTHS,
    aggregate_metrics as _aggregate_metrics,
    build_snapshot_key as _build_snapshot_key,
    classify_drop_cause,
    compute_position_buckets,
    expected_ctr_for_position,
    format_jalali_label,
    gregorian_to_jalali,
    normalize_days as _normalize_days,
    pct_delta as _pct_delta,
    short_path as _short_path,
    to_persian_digits,
)
from core.db.repository import (
    AuditRepository,
    GSCAnalyticsRepository,
    GSCRepository,
    KeywordMappingRepository,
    TenantRepository,
)
from core.providers.gsc_provider import GoogleSearchConsoleProvider
from core.providers.provenance import DataProvenance


class GSCAnalyticsService:
    """High-level read-only GSC analytics & SQLite caching engine."""

    STALE_HOURS = 12

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.provider = GoogleSearchConsoleProvider(workspace_root=self.workspace_root)
        self.analytics_repo = GSCAnalyticsRepository(workspace_root=self.workspace_root)
        self.gsc_repo = GSCRepository(workspace_root=self.workspace_root)
        self.tenant_repo = TenantRepository(workspace_root=self.workspace_root)
        self.mapping_repo = KeywordMappingRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def _is_test_mode(self) -> bool:
        return bool(
            os.environ.get("PYTEST_CURRENT_TEST")
            or (os.environ.get("SERPTECT_ENV") or os.environ.get("SEO_FACTORY_ENV")) == "test"
        )

    def _get_brand_tokens(self, tenant_slug: str) -> List[str]:
        tokens: List[str] = []
        tenant = self.tenant_repo.get(tenant_slug)
        if tenant:
            brand = str(tenant.get("brand_name_fa") or "").strip().lower()
            if brand:
                tokens.extend([brand, brand.replace(" ", ""), brand.replace(" ", "\u200c")])
            dom = str(tenant.get("primary_domain") or "").strip().lower()
            if dom:
                host = re.sub(r"^www\.", "", urlparse(dom).netloc or dom)
                stem = host.split(".")[0]
                if stem:
                    tokens.extend([stem, stem.replace("-", " "), stem.replace("-", "")])
        clean_slug = tenant_slug.replace("_", " ").split()[0].lower()
        if clean_slug and clean_slug not in tokens:
            tokens.append(clean_slug)
        return [t for t in dict.fromkeys(tokens) if len(t) >= 3]

    def _is_branded_query(self, query_text: str, brand_tokens: List[str]) -> bool:
        q = (query_text or "").strip().lower()
        return any(tok in q for tok in brand_tokens)

    def resolve_property(self, tenant_slug: str) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        tenant = self.tenant_repo.get(clean)
        if not tenant:
            return {"connected": False, "status": "TENANT_NOT_FOUND", "property_id": None}

        if str(tenant.get("status", "")).upper() in ("FIXTURE", "TEST", "TEST_FIXTURE") or (
            isinstance(tenant.get("profile"), dict) and tenant.get("profile", {}).get("is_test_fixture")
        ):
            return {
                "connected": False,
                "status": "FIXTURE_TENANT",
                "property_id": None,
                "site_url": tenant.get("primary_domain"),
                "brand_name": tenant.get("brand_name_fa"),
            }

        prop = self._lookup_gsc_property(clean)
        creds_exist = self.provider.cred_path.exists()
        if not prop and creds_exist and not self._is_test_mode():
            prop = self._auto_discover_property(clean, tenant)

        if not prop:
            return {
                "connected": False,
                "status": "PROPERTY_NOT_CONFIGURED" if creds_exist else "CREDENTIALS_MISSING",
                "property_id": None,
                "site_url": tenant.get("primary_domain"),
                "brand_name": tenant.get("brand_name_fa"),
                "credentials_present": creds_exist,
            }

        is_conn = str(prop.get("connection_status", "")).upper().startswith("CONNECTED")
        return {
            "connected": is_conn,
            "status": prop.get("connection_status", "UNKNOWN"),
            "property_id": prop.get("property_id"),
            "site_url": prop.get("site_url") or tenant.get("primary_domain"),
            "permission_level": prop.get("permission_level"),
            "last_checked_at": prop.get("last_checked_at"),
            "brand_name": tenant.get("brand_name_fa"),
            "credentials_present": creds_exist,
        }

    def _lookup_gsc_property(self, clean_slug: str) -> Optional[Dict[str, Any]]:
        for scope in (clean_slug, None):
            try:
                with self.gsc_repo._conn(scope) as conn:
                    cur = conn.execute(
                        "SELECT * FROM gsc_properties WHERE tenant_slug = ? ORDER BY last_checked_at DESC LIMIT 1",
                        (clean_slug,),
                    )
                    row = cur.fetchone()
                    if row:
                        return dict(row)
            except Exception:
                pass
        return None

    def _auto_discover_property(self, clean_slug: str, tenant: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        primary_domain = str(tenant.get("primary_domain") or "").lower()
        host = re.sub(r"^www\.", "", urlparse(primary_domain).netloc or primary_domain).strip("/")
        if not host:
            return None
        for s in self.provider.list_sites():
            s_url = s.get("siteUrl", "")
            if host in s_url.lower():
                self.gsc_repo.upsert_property(
                    tenant_slug=clean_slug,
                    property_id=s_url,
                    site_url=tenant.get("primary_domain") or s_url,
                    permission_level=s.get("permissionLevel", "siteRestrictedUser"),
                    connection_status="CONNECTED_READ_ONLY",
                    notes="Auto-discovered read-only GSC property",
                )
                return self.gsc_repo.get_property(clean_slug, s_url)
        return None

    def _build_dim_filters(self, country: str, device: str) -> Optional[List[Dict[str, Any]]]:
        filters = []
        if country and country.upper() != "ALL":
            filters.append({"dimension": "country", "operator": "equals", "expression": country.lower()})
        if device and device.upper() != "ALL":
            filters.append({"dimension": "device", "operator": "equals", "expression": device.upper()})
        return [{"filters": filters}] if filters else None

    def _compute_date_windows(self, days: int, end_date_str: Optional[str] = None) -> Dict[str, str]:
        end_dt = (
            datetime.strptime(end_date_str, "%Y-%m-%d").date()
            if end_date_str
            else datetime.now(timezone.utc).date() - timedelta(days=2)
        )
        start_dt = end_dt - timedelta(days=days - 1)
        prior_end = start_dt - timedelta(days=1)
        prior_start = prior_end - timedelta(days=days - 1)
        return {
            "date_from": start_dt.strftime("%Y-%m-%d"),
            "date_to": end_dt.strftime("%Y-%m-%d"),
            "prior_from": prior_start.strftime("%Y-%m-%d"),
            "prior_to": prior_end.strftime("%Y-%m-%d"),
        }

    def sync_snapshot(
        self,
        tenant_slug: str,
        days: int = 14,
        country: str = "ALL",
        device: str = "ALL",
        force: bool = False,
    ) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        days = _normalize_days(days)
        country_key = (country or "ALL").upper()
        device_key = (device or "ALL").upper()

        prop_info = self.resolve_property(clean)
        if not prop_info.get("property_id"):
            return {
                "status": prop_info.get("status", "UNCONFIGURED"),
                "connected": False,
                "tenant_slug": clean,
                "message": "Search Console property is not configured or access is disabled for this project.",
            }

        property_id = prop_info["property_id"]
        snap_key = _build_snapshot_key(clean, property_id, days, country_key, device_key)

        if not force:
            existing = self.analytics_repo.get_snapshot(clean, snap_key)
            if existing and self._is_snapshot_fresh(existing):
                return {
                    "status": "CACHED",
                    "connected": True,
                    "tenant_slug": clean,
                    "property_id": property_id,
                    "snapshot_key": snap_key,
                    "last_synced_at": existing["last_synced_at"],
                    "data_through_date": existing["data_through_date"],
                }

        filters = self._build_dim_filters(country_key, device_key)
        win = self._compute_date_windows(days)
        curr_daily_res = self.provider.query_search_analytics(
            property_id=property_id,
            start_date=win["date_from"],
            end_date=win["date_to"],
            dimensions=["date"],
            row_limit=500,
            dimension_filter_groups=filters,
        )
        if curr_daily_res.get("status") != "SUCCESS":
            return {
                "status": curr_daily_res.get("status", "FAILED"),
                "connected": prop_info.get("connected", False),
                "tenant_slug": clean,
                "property_id": property_id,
                "error": curr_daily_res.get("error") or curr_daily_res.get("message") or "Error communicating with Search Console API",
            }

        curr_daily_rows = curr_daily_res.get("rows", [])
        latest_date = None
        if curr_daily_rows:
            dates = sorted([r["keys"][0] for r in curr_daily_rows if r.get("keys")])
            if dates:
                latest_date = dates[-1]
                if latest_date != win["date_to"]:
                    win = self._compute_date_windows(days, end_date_str=latest_date)
                    curr_daily_rows = self.provider.query_search_analytics(
                        property_id=property_id,
                        start_date=win["date_from"],
                        end_date=win["date_to"],
                        dimensions=["date"],
                        row_limit=500,
                        dimension_filter_groups=filters,
                    ).get("rows", [])

        prior_daily_rows = self.provider.query_search_analytics(
            property_id=property_id,
            start_date=win["prior_from"],
            end_date=win["prior_to"],
            dimensions=["date"],
            row_limit=500,
            dimension_filter_groups=filters,
        ).get("rows", [])

        if country_key == "ALL" and device_key == "ALL":
            long_start = (datetime.strptime(win["date_to"], "%Y-%m-%d").date() - timedelta(days=89)).strftime("%Y-%m-%d")
            long_daily = self.provider.query_search_analytics(
                property_id=property_id, start_date=long_start, end_date=win["date_to"], dimensions=["date"], row_limit=500
            )
            if long_daily.get("status") == "SUCCESS":
                self.analytics_repo.upsert_daily_series(clean, property_id, country_key, device_key, long_daily.get("rows", []))

        self.analytics_repo.upsert_daily_series(clean, property_id, country_key, device_key, prior_daily_rows)
        self.analytics_repo.upsert_daily_series(clean, property_id, country_key, device_key, curr_daily_rows)

        curr_queries = self.provider.query_search_analytics(
            property_id, win["date_from"], win["date_to"], dimensions=["query"], row_limit=5000, dimension_filter_groups=filters
        ).get("rows", [])
        prior_queries = self.provider.query_search_analytics(
            property_id, win["prior_from"], win["prior_to"], dimensions=["query"], row_limit=5000, dimension_filter_groups=filters
        ).get("rows", [])
        curr_pages = self.provider.query_search_analytics(
            property_id, win["date_from"], win["date_to"], dimensions=["page"], row_limit=5000, dimension_filter_groups=filters
        ).get("rows", [])
        prior_pages = self.provider.query_search_analytics(
            property_id, win["prior_from"], win["prior_to"], dimensions=["page"], row_limit=5000, dimension_filter_groups=filters
        ).get("rows", [])
        curr_qp = self.provider.query_search_analytics(
            property_id, win["date_from"], win["date_to"], dimensions=["query", "page"], row_limit=5000, dimension_filter_groups=filters
        ).get("rows", [])

        self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "current", "query", curr_queries)
        self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "prior", "query", prior_queries)
        self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "current", "page", curr_pages)
        self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "prior", "page", prior_pages)
        self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "current", "query_page", curr_qp)

        if country_key == "ALL" and device_key == "ALL":
            countries = self.provider.query_search_analytics(
                property_id, win["date_from"], win["date_to"], dimensions=["country"], row_limit=100
            ).get("rows", [])
            devices = self.provider.query_search_analytics(
                property_id, win["date_from"], win["date_to"], dimensions=["device"], row_limit=10
            ).get("rows", [])
            self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "current", "country", countries)
            self.analytics_repo.replace_dimension_metrics(clean, property_id, snap_key, "current", "device", devices)
            sm_res = self.provider.list_sitemaps(property_id)
            if sm_res.get("status") == "SUCCESS":
                self.analytics_repo.replace_sitemaps(clean, property_id, sm_res.get("sitemaps", []))

        summary = {
            "current": _aggregate_metrics(curr_daily_rows),
            "prior": _aggregate_metrics(prior_daily_rows),
            "queries_count": len(curr_queries),
            "pages_count": len(curr_pages),
        }
        self.analytics_repo.upsert_snapshot(
            tenant_slug=clean,
            snapshot_key=snap_key,
            property_id=property_id,
            period_days=days,
            country_filter=country_key,
            device_filter=device_key,
            date_from=win["date_from"],
            date_to=win["date_to"],
            prior_from=win["prior_from"],
            prior_to=win["prior_to"],
            data_through_date=latest_date or win["date_to"],
            status="SUCCESS",
            summary=summary,
        )
        self.audit_repo.log(
            tenant_slug=clean,
            actor="GSC_ANALYTICS_SYNC",
            action="SYNC_GSC_SNAPSHOT",
            status="SUCCESS",
            details={"property_id": property_id, "days": days, "date_from": win["date_from"], "date_to": win["date_to"]},
        )

        snap = self.analytics_repo.get_snapshot(clean, snap_key)
        return {
            "status": "SYNCED",
            "connected": True,
            "tenant_slug": clean,
            "property_id": property_id,
            "snapshot_key": snap_key,
            "last_synced_at": snap["last_synced_at"] if snap else None,
            "data_through_date": snap["data_through_date"] if snap else win["date_to"],
        }

    def _is_snapshot_fresh(self, snapshot: Dict[str, Any]) -> bool:
        try:
            synced = datetime.fromisoformat(str(snapshot["last_synced_at"]).replace("Z", "+00:00"))
            return (datetime.now(timezone.utc) - synced) < timedelta(hours=self.STALE_HOURS)
        except Exception:
            return False

    def _load_or_sync_snapshot(
        self,
        tenant_slug: str,
        days: int = 14,
        country: str = "ALL",
        device: str = "ALL",
        sync_if_empty: bool = True,
    ) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
        clean = tenant_slug.lower().strip()
        days = _normalize_days(days)
        country_key = (country or "ALL").upper()
        device_key = (device or "ALL").upper()

        prop_info = self.resolve_property(clean)
        property_id = prop_info.get("property_id")
        if not property_id:
            return prop_info, None

        snap_key = _build_snapshot_key(clean, property_id, days, country_key, device_key)
        snap = self.analytics_repo.get_snapshot(clean, snap_key)
        if (not snap or not self._is_snapshot_fresh(snap)) and sync_if_empty and not self._is_test_mode():
            if prop_info.get("credentials_present"):
                self.sync_snapshot(clean, days=days, country=country_key, device=device_key, force=not bool(snap))
                snap = self.analytics_repo.get_snapshot(clean, snap_key)
        return prop_info, snap

    def _build_aligned_series(
        self, tenant_slug: str, property_id: str, snap: Dict[str, Any], country_key: str, device_key: str
    ) -> List[Dict[str, Any]]:
        return build_aligned_series(self.analytics_repo, tenant_slug, property_id, snap, country_key, device_key)

    def _compute_position_buckets(self, queries: List[Dict[str, Any]]) -> Dict[str, Any]:
        return compute_position_buckets(queries)

    def _classify_drop_cause(self, prior_row: Dict[str, Any], curr_row: Dict[str, Any]) -> str:
        return classify_drop_cause(prior_row, curr_row)

    def _build_changes_payload(self, tenant_slug: str, property_id: str, snap: Dict[str, Any]) -> Dict[str, Any]:
        return build_changes_payload(self.analytics_repo, tenant_slug, property_id, snap)

    def _build_insights_payload(self, tenant_slug: str, snap: Dict[str, Any]) -> Dict[str, Any]:
        return build_insights_payload(self.analytics_repo, tenant_slug, snap)

    @staticmethod
    def _format_period_block(snap: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "days": snap["period_days"],
            "date_from": snap["date_from"],
            "date_to": snap["date_to"],
            "prior_from": snap["prior_from"],
            "prior_to": snap["prior_to"],
            "jalali_from": format_jalali_label(snap["date_from"]),
            "jalali_to": format_jalali_label(snap["date_to"], include_year=True),
            "prior_jalali_from": format_jalali_label(snap["prior_from"]),
            "prior_jalali_to": format_jalali_label(snap["prior_to"]),
            "data_through_date": snap["data_through_date"],
            "data_through_jalali": format_jalali_label(snap["data_through_date"], include_year=True),
            "last_synced_at": snap["last_synced_at"],
        }

    def get_overview(
        self,
        tenant_slug: str,
        days: int = 14,
        country: str = "ALL",
        device: str = "ALL",
        sync_if_empty: bool = True,
    ) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info, snap = self._load_or_sync_snapshot(clean, days=days, country=country, device=device, sync_if_empty=sync_if_empty)

        if not prop_info.get("property_id"):
            return {
                "status": prop_info.get("status", "UNCONFIGURED"),
                "connected": False,
                "tenant_slug": clean,
                "property": prop_info,
                "data_provenance": DataProvenance.MODEL_HYPOTHESIS.value,
            }

        if not snap:
            return {
                "status": "EMPTY_CACHE",
                "connected": prop_info.get("connected", False),
                "tenant_slug": clean,
                "property": prop_info,
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            }

        property_id = prop_info["property_id"]
        aligned = self._build_aligned_series(clean, property_id, snap, snap["country_filter"], snap["device_filter"])
        summary = snap.get("summary") or {}
        curr = summary.get("current") or _aggregate_metrics(
            [{"clicks": d["clicks"], "impressions": d["impressions"], "position": d["position"]} for d in aligned]
        )
        prior = summary.get("prior") or _aggregate_metrics(
            [{"clicks": d["prior_clicks"], "impressions": d["prior_impressions"], "position": d["prior_position"]} for d in aligned]
        )

        best_day = max(aligned, key=lambda d: d["clicks"], default=None)
        curr_queries = self.analytics_repo.get_dimension_metrics(clean, snap["snapshot_key"], "current", "query")
        curr_pages = self.analytics_repo.get_dimension_metrics(clean, snap["snapshot_key"], "current", "page")
        pos_dist = self._compute_position_buckets(curr_queries)
        changes = self._build_changes_payload(clean, property_id, snap)
        insights = self._build_insights_payload(clean, snap)

        clicks_delta_pct = _pct_delta(curr["clicks"], prior["clicks"])
        imp_delta_pct = _pct_delta(curr["impressions"], prior["impressions"])
        ctr_delta_pct = _pct_delta(curr["ctr_pct"], prior["ctr_pct"])
        pos_delta = round(prior["avg_position"] - curr["avg_position"], 2) if (prior["avg_position"] and curr["avg_position"]) else 0.0

        return {
            "status": "SUCCESS",
            "connected": True,
            "tenant_slug": clean,
            "property": prop_info,
            "period": self._format_period_block(snap),
            "kpis": {
                "clicks": {"value": curr["clicks"], "prior": prior["clicks"], "delta_pct": clicks_delta_pct, "sparkline": [d["clicks"] for d in aligned]},
                "impressions": {"value": curr["impressions"], "prior": prior["impressions"], "delta_pct": imp_delta_pct, "sparkline": [d["impressions"] for d in aligned]},
                "ctr": {"value": curr["ctr_pct"], "prior": prior["ctr_pct"], "delta_pct": ctr_delta_pct, "sparkline": [d["ctr_pct"] for d in aligned]},
                "position": {"value": round(curr["avg_position"], 1), "prior": round(prior["avg_position"], 1), "delta_steps": round(pos_delta, 1), "sparkline": [d["position"] for d in aligned]},
            },
            "trend": {
                "series": aligned,
                "best_day": best_day,
                "summary_sentence_fa": (
                    f"In the last {snap['period_days']} days, "
                    f"{format(curr['clicks'], ',')} clicks and "
                    f"{format(curr['impressions'], ',')} impressions were recorded from Google Search. "
                    + f"Clicks {'increased' if (clicks_delta_pct or 0) >= 0 else 'decreased'} by "
                    + f"{abs(clicks_delta_pct or 0)}% compared to the prior period."
                    + (f" Best day was {best_day.get('date', best_day.get('jalali_full', ''))} with {best_day['clicks']} clicks." if best_day else "")
                ),
            },
            "position_distribution": pos_dist,
            "changes_summary": {
                "pages_growth_count": changes["pages"]["growth_count"],
                "pages_growth_clicks": changes["pages"]["total_gain_clicks"],
                "pages_drop_count": changes["pages"]["drop_count"],
                "pages_drop_clicks": changes["pages"]["total_loss_clicks"],
                "pages_new_count": changes["pages"]["new_count"],
                "pages_lost_count": changes["pages"]["lost_count"],
                "net_clicks": changes["pages"]["net_clicks"],
                "top_growing_page": changes["pages"]["growth"][0] if changes["pages"]["growth"] else None,
                "top_dropping_page": changes["pages"]["drop"][0] if changes["pages"]["drop"] else None,
                "anomalies_count": len(changes["weekday_anomalies"]),
                "content_decay_count": len(changes["content_decay"]),
            },
            "insights_preview": {
                "total_count": insights["total_count"],
                "estimated_monthly_gain": insights["estimated_monthly_gain"],
                "items": insights["items"][:5],
            },
            "top_queries": [
                {"query": q["dim_key"], "clicks": q["clicks"], "impressions": q["impressions"], "ctr_pct": round(q["ctr"] * 100.0, 2), "position": round(q["position"], 1)}
                for q in curr_queries[:10]
            ],
            "top_pages": [
                {"url": p["dim_key"], "short_url": _short_path(p["dim_key"]), "clicks": p["clicks"], "impressions": p["impressions"], "ctr_pct": round(p["ctr"] * 100.0, 2), "position": round(p["position"], 1)}
                for p in curr_pages[:10]
            ],
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }

    def get_performance(
        self,
        tenant_slug: str,
        days: int = 14,
        country: str = "ALL",
        device: str = "ALL",
        brand_filter: str = "ALL",
        search: str = "",
        limit: int = 100,
    ) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        ov = self.get_overview(clean, days=days, country=country, device=device, sync_if_empty=True)
        if ov.get("status") != "SUCCESS":
            return ov

        property_id = ov["property"]["property_id"]
        days_norm = _normalize_days(days)
        country_key = (country or "ALL").upper()
        device_key = (device or "ALL").upper()
        snap_key = _build_snapshot_key(clean, property_id, days_norm, country_key, device_key)
        base_snap_key = _build_snapshot_key(clean, property_id, days_norm, "ALL", "ALL")

        brand_tokens = self._get_brand_tokens(clean)
        curr_queries = self.analytics_repo.get_dimension_metrics(clean, snap_key, "current", "query")
        curr_pages = self.analytics_repo.get_dimension_metrics(clean, snap_key, "current", "page")
        countries_raw = self.analytics_repo.get_dimension_metrics(clean, base_snap_key, "current", "country")
        devices_raw = self.analytics_repo.get_dimension_metrics(clean, base_snap_key, "current", "device")

        bf = (brand_filter or "ALL").upper()
        search_l = (search or "").strip().lower()

        queries_enriched = []
        est_lost_clicks_28d = 0
        branded_clicks = 0
        non_branded_clicks = 0

        for q in curr_queries:
            is_brand = self._is_branded_query(q["dim_key"], brand_tokens)
            if is_brand:
                branded_clicks += q["clicks"]
            else:
                non_branded_clicks += q["clicks"]

            exp_ctr = expected_ctr_for_position(q["position"])
            if q["position"] <= 10.5 and q["ctr"] < exp_ctr * 0.7:
                est_lost_clicks_28d += max(0, int(round((q["impressions"] * exp_ctr - q["clicks"]) * (28.0 / max(days_norm, 1)))))

            if (bf == "BRANDED" and not is_brand) or (bf == "NON_BRANDED" and is_brand):
                continue
            if search_l and search_l not in q["dim_key"].lower():
                continue
            queries_enriched.append({
                "query": q["dim_key"],
                "clicks": q["clicks"],
                "impressions": q["impressions"],
                "ctr_pct": round(q["ctr"] * 100.0, 2),
                "position": round(q["position"], 1),
                "is_branded": is_brand,
            })

        pages_enriched = []
        for p in curr_pages:
            short = _short_path(p["dim_key"])
            if search_l and search_l not in p["dim_key"].lower() and search_l not in short.lower():
                continue
            pages_enriched.append({
                "url": p["dim_key"],
                "short_url": short,
                "clicks": p["clicks"],
                "impressions": p["impressions"],
                "ctr_pct": round(p["ctr"] * 100.0, 2),
                "position": round(p["position"], 1),
            })

        countries = [
            {"code": c["dim_key"].upper(), "label": COUNTRY_NAMES_FA.get(c["dim_key"].lower(), c["dim_key"].upper()), "clicks": c["clicks"], "impressions": c["impressions"]}
            for c in countries_raw
        ]
        devices = [
            {"code": d["dim_key"].upper(), "label": DEVICE_NAMES_FA.get(d["dim_key"].upper(), d["dim_key"]), "clicks": d["clicks"], "impressions": d["impressions"]}
            for d in devices_raw
        ]

        return {
            **ov,
            "filters": {"country": country_key, "device": device_key, "brand_filter": bf, "available_countries": countries, "available_devices": devices},
            "brand_split": {"branded_clicks": branded_clicks, "non_branded_clicks": non_branded_clicks, "brand_tokens": brand_tokens},
            "estimated_lost_clicks_28d": {"value": est_lost_clicks_28d, "provenance": DataProvenance.MODEL_HYPOTHESIS.value},
            "queries_total": len(queries_enriched),
            "pages_total": len(pages_enriched),
            "queries": queries_enriched[: max(1, min(limit, 5000))],
            "pages": pages_enriched[: max(1, min(limit, 5000))],
        }

    def get_changes(self, tenant_slug: str, days: int = 14, country: str = "ALL", device: str = "ALL") -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info, snap = self._load_or_sync_snapshot(clean, days=days, country=country, device=device, sync_if_empty=True)
        if not prop_info.get("property_id") or not snap:
            return self.get_overview(clean, days=days, country=country, device=device, sync_if_empty=False)

        changes = self._build_changes_payload(clean, prop_info["property_id"], snap)
        return {
            "status": "SUCCESS",
            "connected": True,
            "tenant_slug": clean,
            "property": prop_info,
            "period": self._format_period_block(snap),
            "changes": changes,
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }

    def get_insights(self, tenant_slug: str, days: int = 14, country: str = "ALL", device: str = "ALL") -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info, snap = self._load_or_sync_snapshot(clean, days=days, country=country, device=device, sync_if_empty=True)
        if not prop_info.get("property_id") or not snap:
            return self.get_overview(clean, days=days, country=country, device=device, sync_if_empty=False)

        insights = self._build_insights_payload(clean, snap)
        return {
            "status": "SUCCESS",
            "connected": True,
            "tenant_slug": clean,
            "property": prop_info,
            "period": {
                "days": snap["period_days"],
                "data_through_date": snap["data_through_date"],
                "data_through_jalali": format_jalali_label(snap["data_through_date"], include_year=True),
                "last_synced_at": snap["last_synced_at"],
            },
            "insights": insights,
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }

    def get_index_health(self, tenant_slug: str) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info = self.resolve_property(clean)
        if not prop_info.get("property_id"):
            return {"status": prop_info.get("status", "UNCONFIGURED"), "connected": False, "tenant_slug": clean, "property": prop_info}

        property_id = prop_info["property_id"]
        sitemaps = self.analytics_repo.list_sitemaps(clean, property_id)
        if not sitemaps and prop_info.get("credentials_present") and not self._is_test_mode():
            sm_res = self.provider.list_sitemaps(property_id)
            if sm_res.get("status") == "SUCCESS":
                self.analytics_repo.replace_sitemaps(clean, property_id, sm_res.get("sitemaps", []))
                sitemaps = self.analytics_repo.list_sitemaps(clean, property_id)

        inspections = self.analytics_repo.list_url_inspections(clean, property_id, limit=500)
        insp_map = {i["url"]: i for i in inspections}

        mappings = self.mapping_repo.list_mappings(clean)[:500]
        candidates = []
        seen_urls = set()
        for m in mappings:
            u = m.get("current_ranking_url") or m.get("target_url") or ""
            if u.startswith("http") and u not in seen_urls:
                seen_urls.add(u)
                insp = insp_map.get(u)
                candidates.append({
                    "url": u,
                    "short_url": _short_path(u),
                    "primary_keyword": m.get("primary_keyword", ""),
                    "gsc_impressions": int(m.get("gsc_impressions") or 0),
                    "inspected": bool(insp),
                    "indexing_state": insp["indexing_state"] if insp else "NOT_INSPECTED",
                    "coverage_state": insp["coverage_state"] if insp else "Pending Inspection",
                    "inspected_at": insp["inspected_at"] if insp else None,
                })

        indexed_count = sum(
            1 for i in inspections
            if "PASS" in str(i.get("indexing_state", "")).upper()
            or ("INDEX" in str(i.get("coverage_state", "")).upper() and "NOT" not in str(i.get("coverage_state", "")).upper())
        )
        not_indexed_count = sum(
            1 for i in inspections
            if i.get("status") == "SUCCESS"
            and ("NOT" in str(i.get("coverage_state", "")).upper() or "FAIL" in str(i.get("indexing_state", "")).upper())
        )

        return {
            "status": "SUCCESS",
            "connected": True,
            "tenant_slug": clean,
            "property": prop_info,
            "sitemaps": sitemaps,
            "inspections": inspections,
            "summary": {
                "sitemaps_count": len(sitemaps),
                "inspected_count": len(inspections),
                "indexed_count": indexed_count,
                "not_indexed_count": not_indexed_count,
                "candidate_urls_count": len(candidates),
            },
            "candidate_urls": candidates[:100],
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }

    def inspect_url_live(self, tenant_slug: str, url: str) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info = self.resolve_property(clean)
        if not prop_info.get("property_id"):
            return {"status": prop_info.get("status", "UNCONFIGURED"), "connected": False, "error": "Search Console property is not connected."}

        property_id = prop_info["property_id"]
        target_url = url.strip()
        if target_url.startswith("/"):
            target_url = (prop_info.get("site_url") or "https://example.com").rstrip("/") + target_url

        res = self.provider.inspect_url(property_id, target_url)
        if res.get("status") == "SUCCESS":
            self.analytics_repo.upsert_url_inspection(clean, property_id, res)
            self.audit_repo.log(
                tenant_slug=clean,
                actor="GSC_WEB_UI",
                action="URL_INSPECTION",
                status="SUCCESS",
                details={"url": target_url, "coverage_state": res.get("coverage_state")},
            )
        return res

    def explore_target(self, tenant_slug: str, target_type: str = "query", q: str = "", days: int = 14) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        prop_info, snap = self._load_or_sync_snapshot(clean, days=days, country="ALL", device="ALL", sync_if_empty=True)
        if not prop_info.get("property_id") or not snap:
            return self.get_overview(clean, days=days, sync_if_empty=False)

        property_id = prop_info["property_id"]
        snap_key = snap["snapshot_key"]
        query_str = (q or "").strip()
        t_type = (target_type or "query").lower()

        curr_qp = self.analytics_repo.get_dimension_metrics(clean, snap_key, "current", "query_page")
        curr_queries = self.analytics_repo.get_dimension_metrics(clean, snap_key, "current", "query")
        curr_pages = self.analytics_repo.get_dimension_metrics(clean, snap_key, "current", "page")

        if not query_str:
            return {
                "status": "SUCCESS",
                "connected": True,
                "tenant_slug": clean,
                "property": prop_info,
                "target_type": t_type,
                "query": "",
                "suggestions": {"queries": [r["dim_key"] for r in curr_queries[:15]], "pages": [r["dim_key"] for r in curr_pages[:15]]},
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            }

        ql = query_str.lower()
        daily_series: List[Dict[str, Any]] = []
        if prop_info.get("credentials_present") and not self._is_test_mode():
            dim_name = "query" if t_type == "query" else "page"
            op = "equals" if (t_type == "query" or query_str.startswith("http")) else "contains"
            fg = [{"filters": [{"dimension": dim_name, "operator": op, "expression": query_str}]}]
            daily_res = self.provider.query_search_analytics(
                property_id=property_id, start_date=snap["date_from"], end_date=snap["date_to"],
                dimensions=["date"], row_limit=100, dimension_filter_groups=fg,
            )
            if daily_res.get("status") == "SUCCESS":
                for r in sorted(daily_res.get("rows", []), key=lambda x: x["keys"][0]):
                    d = r["keys"][0]
                    daily_series.append({
                        "date": d,
                        "jalali_date": format_jalali_label(d),
                        "clicks": int(round(float(r.get("clicks", 0)))),
                        "impressions": int(round(float(r.get("impressions", 0)))),
                        "ctr_pct": round(float(r.get("ctr", 0.0)) * 100.0, 2),
                        "position": round(float(r.get("position", 0.0)), 2),
                    })

        if t_type == "query":
            exact_q = [r for r in curr_queries if r["dim_key"].lower() == ql]
            matched_qp = [r for r in curr_qp if r["dim_key"].lower() == ql] or [r for r in curr_qp if ql in r["dim_key"].lower()]
            agg = _aggregate_metrics(exact_q or matched_qp)
            hhi_res = GoogleSearchConsoleProvider.calculate_query_cannibalization_hhi(
                [{"query": r["dim_key"], "page": r["secondary_key"], "impressions": r["impressions"], "clicks": r["clicks"], "position": r["position"]} for r in matched_qp]
            )
            return {
                "status": "SUCCESS",
                "connected": True,
                "tenant_slug": clean,
                "property": prop_info,
                "target_type": "query",
                "query": query_str,
                "summary": agg,
                "daily_series": daily_series,
                "hhi": hhi_res.get(query_str) or (list(hhi_res.values())[0] if hhi_res else None),
                "related_items": [
                    {"page": r["secondary_key"], "short_page": _short_path(r["secondary_key"]), "query": r["dim_key"], "clicks": r["clicks"], "impressions": r["impressions"], "ctr_pct": round(r["ctr"] * 100.0, 2), "position": round(r["position"], 1)}
                    for r in matched_qp
                ],
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            }

        matched_pages = [r for r in curr_pages if ql in r["dim_key"].lower() or ql in _short_path(r["dim_key"]).lower()]
        matched_qp = [r for r in curr_qp if ql in r["secondary_key"].lower() or ql in _short_path(r["secondary_key"]).lower()]
        agg = _aggregate_metrics(matched_pages or matched_qp)
        inspections = {i["url"]: i for i in self.analytics_repo.list_url_inspections(clean, property_id, limit=500)}
        exact_url = matched_pages[0]["dim_key"] if matched_pages else (query_str if query_str.startswith("http") else "")
        return {
            "status": "SUCCESS",
            "connected": True,
            "tenant_slug": clean,
            "property": prop_info,
            "target_type": "url",
            "query": query_str,
            "resolved_url": exact_url,
            "inspection": inspections.get(exact_url),
            "summary": agg,
            "daily_series": daily_series,
            "related_items": [
                {"query": r["dim_key"], "page": r["secondary_key"], "short_page": _short_path(r["secondary_key"]), "clicks": r["clicks"], "impressions": r["impressions"], "ctr_pct": round(r["ctr"] * 100.0, 2), "position": round(r["position"], 1)}
                for r in matched_qp[:200]
            ],
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }
