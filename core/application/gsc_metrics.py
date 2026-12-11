"""
SerpTect — GSC Metrics, Jalali Calendar & Classification Pure Helpers
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

PERSIAN_MONTHS = [
    "", "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
    "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand",
]

PERSIAN_DIGITS = str.maketrans("0123456789", "0123456789")

COUNTRY_NAMES_FA = {
    "irn": "Iran", "deu": "Germany", "nld": "Netherlands", "usa": "United States",
    "gbr": "United Kingdom", "are": "UAE", "tur": "Turkey", "arm": "Armenia",
    "fin": "Finland", "fra": "France", "can": "Canada", "aus": "Australia",
    "irq": "Iraq", "swe": "Sweden", "ita": "Italy",
}

DEVICE_NAMES_FA = {
    "ALL": "All Devices",
    "MOBILE": "Mobile",
    "DESKTOP": "Desktop",
    "TABLET": "Tablet",
}

EXPECTED_CTR_BY_POS = {
    1: 0.280, 2: 0.150, 3: 0.100, 4: 0.070, 5: 0.052,
    6: 0.040, 7: 0.032, 8: 0.026, 9: 0.022, 10: 0.018,
}


def to_persian_digits(val: Any) -> str:
    return str(val).translate(PERSIAN_DIGITS)


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> Tuple[int, int, int]:
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def format_jalali_label(iso_date: Optional[str], include_year: bool = False) -> str:
    if not iso_date:
        return "-"
    try:
        dt = datetime.strptime(iso_date[:10], "%Y-%m-%d")
        jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
        m_name = PERSIAN_MONTHS[jm] if 1 <= jm <= 12 else str(jm)
        if include_year:
            return to_persian_digits(f"{jd} {m_name} {jy}")
        return to_persian_digits(f"{jd} {m_name}")
    except Exception:
        return iso_date


def expected_ctr_for_position(pos: float) -> float:
    if pos <= 1.0:
        return EXPECTED_CTR_BY_POS[1]
    rounded = int(round(pos))
    if rounded in EXPECTED_CTR_BY_POS:
        return EXPECTED_CTR_BY_POS[rounded]
    if rounded <= 20:
        return max(0.005, 0.016 - ((rounded - 10) * 0.001))
    return 0.003


def build_snapshot_key(
    tenant_slug: str,
    property_id: str,
    days: int,
    country: str,
    device: str,
) -> str:
    return f"{tenant_slug.lower().strip()}::{property_id}::{days}::{country.upper()}::{device.upper()}"


def normalize_days(days: int) -> int:
    if days in (7, 14, 28, 90):
        return days
    if days < 10:
        return 7
    if days < 21:
        return 14
    if days < 60:
        return 28
    return 90


def aggregate_metrics(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    clicks = sum(int(round(float(r.get("clicks", 0)))) for r in rows)
    impressions = sum(int(round(float(r.get("impressions", 0)))) for r in rows)
    ctr = (clicks / impressions) if impressions > 0 else 0.0
    if impressions > 0:
        weighted_pos = sum(float(r.get("position", 0.0)) * float(r.get("impressions", 0)) for r in rows)
        avg_pos = weighted_pos / impressions
    elif rows:
        avg_pos = sum(float(r.get("position", 0.0)) for r in rows) / len(rows)
    else:
        avg_pos = 0.0
    return {
        "clicks": clicks,
        "impressions": impressions,
        "ctr": round(ctr, 6),
        "ctr_pct": round(ctr * 100.0, 2),
        "avg_position": round(avg_pos, 2),
    }


def pct_delta(curr: float, prior: float) -> Optional[float]:
    if prior == 0:
        return 100.0 if curr > 0 else 0.0
    return round(((curr - prior) / prior) * 100.0, 1)


def short_path(url: str) -> str:
    if not url:
        return "/"
    try:
        parsed = urlparse(url)
        p = unquote(parsed.path or "/")
        if parsed.query:
            p += f"?{unquote(parsed.query)}"
        return p or "/"
    except Exception:
        return url


def compute_position_buckets(queries: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(queries)
    b1_3 = [q for q in queries if float(q.get("position", 99)) <= 3.5]
    b4_10 = [q for q in queries if 3.5 < float(q.get("position", 99)) <= 10.5]
    b11_20 = [q for q in queries if 10.5 < float(q.get("position", 99)) <= 20.5]
    b20_plus = [q for q in queries if float(q.get("position", 99)) > 20.5]

    def _pct(count: int) -> float:
        return round((count / total) * 100.0, 1) if total > 0 else 0.0

    first_page_count = len(b1_3) + len(b4_10)
    return {
        "total_queries": total,
        "first_page_count": first_page_count,
        "first_page_pct": _pct(first_page_count),
        "buckets": [
            {"key": "pos_1_3", "label": "Position 1-3", "count": len(b1_3), "pct": _pct(len(b1_3)), "tone": "emerald"},
            {"key": "pos_4_10", "label": "Position 4-10", "count": len(b4_10), "pct": _pct(len(b4_10)), "tone": "cyan"},
            {"key": "pos_11_20", "label": "Position 11-20", "count": len(b11_20), "pct": _pct(len(b11_20)), "tone": "amber"},
            {"key": "pos_20_plus", "label": "Position 20+", "count": len(b20_plus), "pct": _pct(len(b20_plus)), "tone": "dim"},
        ],
    }


def classify_drop_cause(prior_row: Dict[str, Any], curr_row: Dict[str, Any]) -> str:
    p_imp = float(prior_row.get("impressions", 0))
    c_imp = float(curr_row.get("impressions", 0))
    p_ctr = float(prior_row.get("ctr", 0))
    c_ctr = float(curr_row.get("ctr", 0))
    p_pos = float(prior_row.get("position", 0))
    c_pos = float(curr_row.get("position", 0))

    if p_pos > 0 and (c_pos - p_pos) >= 1.5:
        return "POSITION_DROP"
    if p_imp > 0 and c_imp < p_imp * 0.88:
        return "LOW_IMPRESSIONS"
    if p_ctr > 0 and c_ctr < p_ctr * 0.88:
        return "LOW_CTR"
    return "UNKNOWN"
