"""
SerpTect — GSC Time-Series Alignment, Period Changes & Actionable Insights Builders
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List

from core.application.gsc_metrics import (
    classify_drop_cause,
    expected_ctr_for_position,
    format_jalali_label,
    short_path,
    to_persian_digits,
)
from core.db.repository import GSCAnalyticsRepository
from core.providers.gsc_provider import GoogleSearchConsoleProvider
from core.providers.provenance import DataProvenance


def build_aligned_series(
    analytics_repo: GSCAnalyticsRepository,
    tenant_slug: str,
    property_id: str,
    snap: Dict[str, Any],
    country_key: str,
    device_key: str,
) -> List[Dict[str, Any]]:
    curr_rows = analytics_repo.get_daily_series(
        tenant_slug, property_id, snap["date_from"], snap["date_to"], country_key, device_key
    )
    prior_rows = analytics_repo.get_daily_series(
        tenant_slug, property_id, snap["prior_from"], snap["prior_to"], country_key, device_key
    )
    curr_map = {r["date"]: r for r in curr_rows}
    prior_map = {r["date"]: r for r in prior_rows}

    d_start = datetime.strptime(snap["date_from"], "%Y-%m-%d").date()
    d_end = datetime.strptime(snap["date_to"], "%Y-%m-%d").date()
    p_start = datetime.strptime(snap["prior_from"], "%Y-%m-%d").date()

    total_days = (d_end - d_start).days + 1
    aligned = []
    for idx in range(total_days):
        c_date = (d_start + timedelta(days=idx)).strftime("%Y-%m-%d")
        p_date = (p_start + timedelta(days=idx)).strftime("%Y-%m-%d")
        c = curr_map.get(c_date, {})
        p = prior_map.get(p_date, {})
        aligned.append({
            "day_index": idx,
            "date": c_date,
            "jalali_date": format_jalali_label(c_date),
            "jalali_full": format_jalali_label(c_date, include_year=True),
            "prior_date": p_date,
            "prior_jalali_date": format_jalali_label(p_date),
            "clicks": int(c.get("clicks", 0)),
            "impressions": int(c.get("impressions", 0)),
            "ctr_pct": round(float(c.get("ctr", 0.0)) * 100.0, 2),
            "position": round(float(c.get("position", 0.0)), 2),
            "prior_clicks": int(p.get("clicks", 0)),
            "prior_impressions": int(p.get("impressions", 0)),
            "prior_ctr_pct": round(float(p.get("ctr", 0.0)) * 100.0, 2),
            "prior_position": round(float(p.get("position", 0.0)), 2),
        })
    return aligned


def _diff_dimension_rows(
    curr_list: List[Dict[str, Any]],
    prior_list: List[Dict[str, Any]],
    is_page: bool,
) -> Dict[str, Any]:
    c_map = {r["dim_key"]: r for r in curr_list}
    p_map = {r["dim_key"]: r for r in prior_list}
    all_keys = set(c_map.keys()) | set(p_map.keys())

    growth, drop, new_items, lost_items = [], [], [], []
    for k in all_keys:
        c = c_map.get(k)
        p = p_map.get(k)
        if c and not p:
            new_items.append({
                "key": k,
                "short_key": short_path(k) if is_page else k,
                "clicks": c["clicks"],
                "impressions": c["impressions"],
                "ctr_pct": round(c["ctr"] * 100.0, 2),
                "position": round(c["position"], 1),
            })
            continue
        if p and not c:
            lost_items.append({
                "key": k,
                "short_key": short_path(k) if is_page else k,
                "prior_clicks": p["clicks"],
                "prior_impressions": p["impressions"],
                "prior_ctr_pct": round(p["ctr"] * 100.0, 2),
                "prior_position": round(p["position"], 1),
            })
            continue
        if not c or not p:
            continue

        delta_clicks = c["clicks"] - p["clicks"]
        row_item = {
            "key": k,
            "short_key": short_path(k) if is_page else k,
            "clicks_current": c["clicks"],
            "clicks_prior": p["clicks"],
            "clicks_delta": delta_clicks,
            "impressions_current": c["impressions"],
            "impressions_prior": p["impressions"],
            "impressions_delta": c["impressions"] - p["impressions"],
            "ctr_current_pct": round(c["ctr"] * 100.0, 2),
            "ctr_prior_pct": round(p["ctr"] * 100.0, 2),
            "position_current": round(c["position"], 1),
            "position_prior": round(p["position"], 1),
            "position_delta": round(p["position"] - c["position"], 1),
        }
        if delta_clicks > 0:
            growth.append(row_item)
        elif delta_clicks < 0:
            row_item["drop_cause"] = classify_drop_cause(p, c)
            drop.append(row_item)

    growth.sort(key=lambda x: x["clicks_delta"], reverse=True)
    drop.sort(key=lambda x: x["clicks_delta"])
    new_items.sort(key=lambda x: (x["clicks"], x["impressions"]), reverse=True)
    lost_items.sort(key=lambda x: (x["prior_clicks"], x["prior_impressions"]), reverse=True)

    total_gain = sum(x["clicks_delta"] for x in growth)
    total_loss = sum(x["clicks_delta"] for x in drop)

    for item in growth:
        item["share_of_change_pct"] = round((item["clicks_delta"] / total_gain) * 100.0, 1) if total_gain > 0 else 0.0
    for item in drop:
        item["share_of_change_pct"] = round((abs(item["clicks_delta"]) / abs(total_loss)) * 100.0, 1) if total_loss < 0 else 0.0

    drop_causes = {
        cause: sum(1 for x in drop if x["drop_cause"] == cause)
        for cause in ("LOW_IMPRESSIONS", "LOW_CTR", "POSITION_DROP", "UNKNOWN")
    }

    return {
        "growth": growth,
        "drop": drop,
        "new": new_items,
        "lost": lost_items,
        "growth_count": len(growth),
        "drop_count": len(drop),
        "new_count": len(new_items),
        "lost_count": len(lost_items),
        "total_gain_clicks": total_gain,
        "total_loss_clicks": total_loss,
        "net_clicks": total_gain + total_loss,
        "new_clicks": sum(x["clicks"] for x in new_items),
        "lost_clicks": sum(x["prior_clicks"] for x in lost_items),
        "drop_causes": drop_causes,
    }


def build_changes_payload(
    analytics_repo: GSCAnalyticsRepository,
    tenant_slug: str,
    property_id: str,
    snap: Dict[str, Any],
) -> Dict[str, Any]:
    snap_key = snap["snapshot_key"]
    curr_pages = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "current", "page")
    prior_pages = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "prior", "page")
    curr_queries = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "current", "query")
    prior_queries = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "prior", "query")

    pages_diff = _diff_dimension_rows(curr_pages, prior_pages, is_page=True)
    queries_diff = _diff_dimension_rows(curr_queries, prior_queries, is_page=False)

    daily_history = analytics_repo.get_recent_daily_series(
        tenant_slug, property_id, limit=90, country_filter=snap["country_filter"], device_filter=snap["device_filter"]
    )
    z_anomalies = GoogleSearchConsoleProvider.detect_weekday_zscore_anomalies(daily_history, z_threshold=1.65)
    for anom in z_anomalies:
        anom["jalali_date"] = format_jalali_label(anom.get("date"))

    curr_for_decay = [{"page": r["dim_key"], **r} for r in curr_pages]
    prior_for_decay = [{"page": r["dim_key"], **r} for r in prior_pages]
    content_decay = GoogleSearchConsoleProvider.detect_content_decay(
        curr_for_decay, prior_for_decay, clicks_drop_ratio=0.20, position_drop_threshold=1.5
    )
    for cd in content_decay:
        cd["short_url"] = short_path(cd["url"])

    return {
        "pages": pages_diff,
        "queries": queries_diff,
        "weekday_anomalies": z_anomalies[-10:][::-1],
        "content_decay": content_decay,
    }


def build_insights_payload(
    analytics_repo: GSCAnalyticsRepository,
    tenant_slug: str,
    snap: Dict[str, Any],
) -> Dict[str, Any]:
    snap_key = snap["snapshot_key"]
    days = int(snap.get("period_days") or 14)
    month_scale = 30.0 / max(days, 1)

    curr_queries = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "current", "query")
    curr_qp = analytics_repo.get_dimension_metrics(tenant_slug, snap_key, "current", "query_page")

    primary_page_by_query: Dict[str, str] = {}
    for row in curr_qp:
        q = row["dim_key"]
        if q not in primary_page_by_query:
            primary_page_by_query[q] = row["secondary_key"]

    striking = []
    low_ctr = []
    burned = []

    for q in curr_queries:
        pos = float(q.get("position", 99))
        imp = int(q.get("impressions", 0))
        clicks = int(q.get("clicks", 0))
        ctr = float(q.get("ctr", 0.0))
        q_text = q["dim_key"]
        page_url = primary_page_by_query.get(q_text, "")
        short_pg = short_path(page_url)

        if 3.6 <= pos <= 20.0 and imp >= 12:
            gain_month = max(1, int(round((imp * expected_ctr_for_position(3) - clicks) * month_scale)))
            prio = "HIGH" if (imp >= 100 or gain_month >= 40) else ("MEDIUM" if gain_month >= 15 else "LOW")
            striking.append({
                "id": f"strike::{q_text}",
                "type": "STRIKING_DISTANCE",
                "type_label": "Striking Distance",
                "priority": prio,
                "query": q_text,
                "page": page_url,
                "short_page": short_pg,
                "position": round(pos, 1),
                "impressions": imp,
                "clicks": clicks,
                "ctr_pct": round(ctr * 100.0, 2),
                "estimated_monthly_gain": gain_month,
                "title": f"Query \"{q_text}\" ranks at position {round(pos, 1)}; improving content and internal links can push it into the top 3.",
                "provenance": DataProvenance.MODEL_HYPOTHESIS.value,
            })

        exp_ctr = expected_ctr_for_position(pos)
        if pos <= 10.5 and imp >= 25 and ctr < exp_ctr * 0.60:
            gain_month = max(1, int(round(((imp * exp_ctr) - clicks) * month_scale)))
            prio = "HIGH" if gain_month >= 30 else ("MEDIUM" if gain_month >= 10 else "LOW")
            low_ctr.append({
                "id": f"ctr::{q_text}",
                "type": "LOW_CTR",
                "type_label": "Low CTR",
                "priority": prio,
                "query": q_text,
                "page": page_url,
                "short_page": short_pg,
                "position": round(pos, 1),
                "impressions": imp,
                "clicks": clicks,
                "ctr_pct": round(ctr * 100.0, 2),
                "expected_ctr_pct": round(exp_ctr * 100.0, 1),
                "estimated_monthly_gain": gain_month,
                "title": f"Query \"{q_text}\" at position {round(pos, 1)} has {round(ctr * 100, 1)}% CTR (below expected {round(exp_ctr * 100, 1)}%); rewrite title & meta description.",
                "provenance": DataProvenance.MODEL_HYPOTHESIS.value,
            })

        if imp >= 30 and (clicks == 0 or pos > 20.5):
            prio = "MEDIUM" if imp >= 100 else "LOW"
            burned.append({
                "id": f"burned::{q_text}",
                "type": "BURNED_QUERY",
                "type_label": "Low-Performing Query",
                "priority": prio,
                "query": q_text,
                "page": page_url,
                "short_page": short_pg,
                "position": round(pos, 1),
                "impressions": imp,
                "clicks": clicks,
                "estimated_monthly_gain": max(1, int(round(imp * 0.03 * month_scale))),
                "title": f"Query \"{q_text}\" received {imp} impressions but remains at position {round(pos, 1)} with {clicks} clicks.",
                "provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            })

    striking.sort(key=lambda x: x["estimated_monthly_gain"], reverse=True)
    low_ctr.sort(key=lambda x: x["estimated_monthly_gain"], reverse=True)
    burned.sort(key=lambda x: x["impressions"], reverse=True)

    qp_rows = [
        {"query": r["dim_key"], "page": r["secondary_key"], "impressions": r["impressions"], "clicks": r["clicks"], "position": r["position"]}
        for r in curr_qp
    ]
    hhi_map = GoogleSearchConsoleProvider.calculate_query_cannibalization_hhi(qp_rows)
    cannibal = []
    for q_text, hhi_info in hhi_map.items():
        if hhi_info["pages_competing_count"] >= 2 and hhi_info["total_impressions"] >= 15 and hhi_info["hhi_index"] < 8800:
            risk = hhi_info["risk_level"]
            prio = "HIGH" if risk == "HIGH_CANNIBALIZATION_RISK" else ("MEDIUM" if risk == "MODERATE_CANNIBALIZATION_RISK" else "LOW")
            pages_list = [
                {
                    "page": p["page"],
                    "short_page": short_path(p["page"]),
                    "impression_share": p["impression_share"],
                    "clicks": int(p["clicks"]),
                    "position": p["position"],
                }
                for p in hhi_info["pages"]
            ]
            cannibal.append({
                "id": f"cannibal::{q_text}",
                "type": "CANNIBALIZATION",
                "type_label": "Page Cannibalization (HHI)",
                "priority": prio,
                "query": q_text,
                "hhi_index": hhi_info["hhi_index"],
                "risk_level": risk,
                "impressions": int(hhi_info["total_impressions"]),
                "pages_competing_count": hhi_info["pages_competing_count"],
                "pages": pages_list,
                "page": pages_list[0]["page"] if pages_list else "",
                "short_page": pages_list[0]["short_page"] if pages_list else "",
                "estimated_monthly_gain": None,
                "title": f"{hhi_info['pages_competing_count']} pages compete for \"{q_text}\" (HHI index: {int(hhi_info['hhi_index'])}); consider consolidating or applying a 301 redirect.",
                "provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            })
    cannibal.sort(key=lambda x: (x["hhi_index"], -x["impressions"]))

    changes = build_changes_payload(analytics_repo, tenant_slug, snap["property_id"], snap)
    click_drops = []
    for p in changes["pages"]["drop"]:
        if abs(p["clicks_delta"]) >= 3:
            loss = abs(p["clicks_delta"])
            prio = "HIGH" if loss >= 20 else ("MEDIUM" if loss >= 8 else "LOW")
            click_drops.append({
                "id": f"drop::{p['key']}",
                "type": "CLICK_DROP",
                "type_label": "Click Drop",
                "priority": prio,
                "query": "",
                "page": p["key"],
                "short_page": p["short_key"],
                "clicks_delta": p["clicks_delta"],
                "position": p["position_current"],
                "drop_cause": p["drop_cause"],
                "estimated_monthly_gain": int(round(loss * month_scale)),
                "title": f"Page {p['short_key']} lost {loss} clicks compared to the previous period.",
                "provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            })

    all_tasks = striking + low_ctr + cannibal + click_drops + burned
    prio_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    all_tasks.sort(key=lambda x: (prio_rank.get(x["priority"], 3), -(x.get("estimated_monthly_gain") or 0), -(x.get("impressions") or 0)))

    return {
        "total_count": len(all_tasks),
        "high_priority_count": sum(1 for t in all_tasks if t["priority"] == "HIGH"),
        "estimated_monthly_gain": sum(t.get("estimated_monthly_gain") or 0 for t in (striking + low_ctr)),
        "counts": {
            "all": len(all_tasks),
            "striking_distance": len(striking),
            "low_ctr": len(low_ctr),
            "cannibalization": len(cannibal),
            "click_drops": len(click_drops),
            "burned_queries": len(burned),
        },
        "items": all_tasks,
        "groups": {
            "striking_distance": striking,
            "low_ctr": low_ctr,
            "cannibalization": cannibal,
            "click_drops": click_drops,
            "burned_queries": burned,
        },
    }
