"""
SerpTect — Google Search Console CSV / ZIP Importer & Local Stats Store
Lets any user import official Google Search Console exports (individual `.csv`
files or full `.zip` export bundles) without needing Google Cloud OAuth or a
Service Account JSON. Stores rows inside each tenant's isolated SQLite WAL DB
with strict FIRST_PARTY_MEASURED provenance.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.db.connection import get_tenant_db_connection
from core.providers.provenance import DataProvenance

_PERSIAN_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# Column alias maps supporting English and localized GSC export headers
_DIM_ALIASES: Dict[str, Tuple[str, ...]] = {
    "queries": ("top queries", "query", "queries", "search query", "کلمات کلیدی", "عبارت جستجو", "جستجوها", "پرس‌وجوها"),
    "pages": ("top pages", "page", "pages", "url", "landing page", "صفحات", "صفحات برتر", "آدرس"),
    "dates": ("date", "day", "metric_date", "تاریخ", "روز"),
    "countries": ("country", "countries", "کشور", "کشورها"),
    "devices": ("device", "devices", "دستگاه", "دستگاه‌ها"),
    "search_appearance": ("search appearance", "نحوه نمایش در جستجو"),
}

_METRIC_ALIASES: Dict[str, Tuple[str, ...]] = {
    "clicks": ("clicks", "click", "کلیک", "کلیک‌ها"),
    "impressions": ("impressions", "impression", "نمایش", "ایمپرشن"),
    "ctr": ("ctr", "click-through rate", "نرخ کلیک"),
    "position": ("position", "avg position", "average position", "جایگاه", "میانگین جایگاه", "رتبه"),
}

_FILENAME_HINTS: Tuple[Tuple[str, str], ...] = (
    ("quer", "queries"),
    ("page", "pages"),
    ("chart", "dates"),
    ("date", "dates"),
    ("countr", "countries"),
    ("devic", "devices"),
    ("appear", "search_appearance"),
)


def _norm_header(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").replace("\ufeff", "").strip().lower())


def _parse_int(val: Any) -> int:
    s = str(val or "").translate(_PERSIAN_DIGIT_MAP).replace(",", "").replace("،", "").strip()
    if not s or s in ("-", "—", "N/A", "n/a"):
        return 0
    try:
        return int(round(float(s)))
    except ValueError:
        return 0


def _parse_float(val: Any) -> float:
    s = str(val or "").translate(_PERSIAN_DIGIT_MAP).replace(",", "").replace("،", "").strip()
    if not s or s in ("-", "—", "N/A", "n/a"):
        return 0.0
    is_pct = "%" in s or "٪" in s
    s = s.replace("%", "").replace("٪", "").strip()
    try:
        num = float(s)
        if is_pct:
            return round(num, 4)
        return round(num, 4)
    except ValueError:
        return 0.0


def _parse_ctr(val: Any) -> float:
    """Normalizes CTR to percentage (0.0 - 100.0)."""
    raw = str(val or "").translate(_PERSIAN_DIGIT_MAP).strip()
    if not raw or raw in ("-", "—", "N/A", "n/a"):
        return 0.0
    has_pct = "%" in raw or "٪" in raw
    num = _parse_float(raw)
    if not has_pct and 0 < num <= 1.0:
        return round(num * 100.0, 4)
    return round(num, 4)


def _detect_columns(headers: List[str], filename: str = "", override_type: Optional[str] = None) -> Tuple[str, str, Dict[str, str]]:
    """Detects GSC dataset type, primary dimension column, and metric columns."""
    norm_map = {_norm_header(h): h for h in headers if h}

    metric_cols: Dict[str, str] = {}
    for metric, aliases in _METRIC_ALIASES.items():
        for a in aliases:
            if a in norm_map:
                metric_cols[metric] = norm_map[a]
                break

    dim_type = (override_type or "").strip().lower()
    dim_col = ""

    if dim_type and dim_type in _DIM_ALIASES:
        for a in _DIM_ALIASES[dim_type]:
            if a in norm_map:
                dim_col = norm_map[a]
                break

    if not dim_col:
        for dtype, aliases in _DIM_ALIASES.items():
            for a in aliases:
                if a in norm_map:
                    if not dim_type:
                        dim_type = dtype
                    dim_col = norm_map[a]
                    break
            if dim_col:
                break

    if not dim_type and filename:
        fl = filename.lower()
        for needle, dtype in _FILENAME_HINTS:
            if needle in fl:
                dim_type = dtype
                break

    if not dim_type:
        dim_type = "queries"
    if not dim_col and headers:
        dim_col = headers[0]

    return dim_type, dim_col, metric_cols


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_gsc_csv_text(
    csv_text: str,
    filename: str = "upload.csv",
    override_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Parses a single Google Search Console CSV string into normalized rows and KPI totals."""
    text = (csv_text or "").lstrip("\ufeff").strip()
    if not text:
        raise ValueError(f"Empty CSV file: {filename}")

    sample = "\n".join(text.splitlines()[:5])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = list(reader.fieldnames or [])
    if not headers:
        raise ValueError(f"Could not detect CSV headers in: {filename}")

    dim_type, dim_col, metric_cols = _detect_columns(headers, filename=filename, override_type=override_type)

    rows: List[Dict[str, Any]] = []
    for raw_row in reader:
        key_val = str(raw_row.get(dim_col) or "").strip()
        if not key_val:
            continue
        clicks = _parse_int(raw_row.get(metric_cols.get("clicks", ""))) if "clicks" in metric_cols else 0
        impressions = _parse_int(raw_row.get(metric_cols.get("impressions", ""))) if "impressions" in metric_cols else 0
        ctr = _parse_ctr(raw_row.get(metric_cols.get("ctr", ""))) if "ctr" in metric_cols else (
            round((clicks / impressions) * 100.0, 2) if impressions > 0 else 0.0
        )
        position = _parse_float(raw_row.get(metric_cols.get("position", ""))) if "position" in metric_cols else 0.0
        rows.append(
            {
                "dim_key": key_val,
                "clicks": clicks,
                "impressions": impressions,
                "ctr": ctr,
                "position": position,
            }
        )

    if not rows:
        raise ValueError(f"No data rows found in CSV file: {filename}")

    total_clicks = sum(r["clicks"] for r in rows)
    total_impr = sum(r["impressions"] for r in rows)
    avg_ctr = round((total_clicks / total_impr) * 100.0, 2) if total_impr > 0 else 0.0
    weighted_pos_num = sum(r["position"] * r["impressions"] for r in rows if r["impressions"] > 0)
    if total_impr > 0 and weighted_pos_num > 0:
        avg_pos = round(weighted_pos_num / total_impr, 2)
    else:
        pos_vals = [r["position"] for r in rows if r["position"] > 0]
        avg_pos = round(sum(pos_vals) / len(pos_vals), 2) if pos_vals else 0.0

    # Sort non-date dimensions by clicks desc, impressions desc; sort dates asc
    if dim_type == "dates":
        rows.sort(key=lambda r: r["dim_key"])
    else:
        rows.sort(key=lambda r: (r["clicks"], r["impressions"]), reverse=True)

    return {
        "dim_type": dim_type,
        "source_filename": Path(filename).name,
        "row_count": len(rows),
        "total_clicks": total_clicks,
        "total_impressions": total_impr,
        "avg_ctr": avg_ctr,
        "avg_position": avg_pos,
        "rows": rows,
        "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
    }


def parse_gsc_upload_bytes(
    raw_bytes: bytes,
    filename: str,
    override_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Accepts either a single GSC `.csv` or a full Google Search Console `.zip` export bundle."""
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")

    lower_name = (filename or "").lower()
    if lower_name.endswith(".zip") or raw_bytes[:4] == b"PK\x03\x04":
        datasets: List[Dict[str, Any]] = []
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv") and not n.startswith("__MACOSX/")]
            if not csv_names:
                raise ValueError("ZIP archive contains no .csv files.")
            for name in sorted(csv_names):
                try:
                    content = _decode_bytes(zf.read(name))
                    if "filter" in name.lower():
                        continue
                    datasets.append(parse_gsc_csv_text(content, filename=name, override_type=None))
                except ValueError:
                    continue
        if not datasets:
            raise ValueError("Could not parse any valid Search Console CSV files inside the ZIP archive.")
        return datasets

    content = _decode_bytes(raw_bytes)
    return [parse_gsc_csv_text(content, filename=filename or "upload.csv", override_type=override_type)]


class GSCCSVImporter:
    """Persists and queries imported Google Search Console CSV/ZIP datasets per tenant."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()

    def _ensure_schema(self, conn) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gsc_csv_datasets (
                tenant_slug TEXT NOT NULL,
                dim_type TEXT NOT NULL,
                source_filename TEXT,
                row_count INTEGER DEFAULT 0,
                total_clicks INTEGER DEFAULT 0,
                total_impressions INTEGER DEFAULT 0,
                avg_ctr REAL DEFAULT 0.0,
                avg_position REAL DEFAULT 0.0,
                imported_at TEXT NOT NULL,
                data_provenance TEXT DEFAULT 'FIRST_PARTY_MEASURED',
                PRIMARY KEY (tenant_slug, dim_type)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gsc_csv_rows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_slug TEXT NOT NULL,
                dim_type TEXT NOT NULL,
                dim_key TEXT NOT NULL,
                clicks INTEGER DEFAULT 0,
                impressions INTEGER DEFAULT 0,
                ctr REAL DEFAULT 0.0,
                position REAL DEFAULT 0.0
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_gsc_csv_rows_lookup ON gsc_csv_rows(tenant_slug, dim_type, clicks DESC)"
        )

    def import_bytes(
        self,
        tenant_slug: str,
        raw_bytes: bytes,
        filename: str,
        override_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        datasets = parse_gsc_upload_bytes(raw_bytes, filename=filename, override_type=override_type)
        now_iso = datetime.now(timezone.utc).isoformat()

        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            for ds in datasets:
                dtype = ds["dim_type"]
                conn.execute(
                    "DELETE FROM gsc_csv_rows WHERE tenant_slug = ? AND dim_type = ?",
                    (clean, dtype),
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO gsc_csv_datasets
                        (tenant_slug, dim_type, source_filename, row_count, total_clicks, total_impressions, avg_ctr, avg_position, imported_at, data_provenance)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean,
                        dtype,
                        ds["source_filename"],
                        ds["row_count"],
                        ds["total_clicks"],
                        ds["total_impressions"],
                        ds["avg_ctr"],
                        ds["avg_position"],
                        now_iso,
                        ds["data_provenance"],
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO gsc_csv_rows (tenant_slug, dim_type, dim_key, clicks, impressions, ctr, position)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (clean, dtype, r["dim_key"], r["clicks"], r["impressions"], r["ctr"], r["position"])
                        for r in ds["rows"]
                    ],
                )
            conn.commit()

        return {
            "status": "SUCCESS",
            "tenant_slug": clean,
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            "imported_count": len(datasets),
            "datasets": [
                {k: v for k, v in ds.items() if k != "rows"}
                for ds in datasets
            ],
            "imported_at": now_iso,
        }

    def import_file(self, tenant_slug: str, file_path: Path, override_type: Optional[str] = None) -> Dict[str, Any]:
        p = Path(file_path)
        if not p.is_file():
            raise FileNotFoundError(f"GSC export file not found: {p}")
        return self.import_bytes(tenant_slug, p.read_bytes(), filename=p.name, override_type=override_type)

    def get_imports(self, tenant_slug: str, dim_type: Optional[str] = None, search: str = "", limit: int = 200) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            cur = conn.execute(
                "SELECT * FROM gsc_csv_datasets WHERE tenant_slug = ? ORDER BY dim_type",
                (clean,),
            )
            datasets = [dict(r) for r in cur.fetchall()]
            if not datasets:
                return {
                    "status": "EMPTY",
                    "tenant_slug": clean,
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
                    "datasets": [],
                    "active_dim_type": None,
                    "rows": [],
                }

            available = [d["dim_type"] for d in datasets]
            active_type = dim_type if (dim_type and dim_type in available) else available[0]
            if search.strip():
                like = f"%{search.strip()}%"
                rcur = conn.execute(
                    """
                    SELECT dim_key, clicks, impressions, ctr, position
                    FROM gsc_csv_rows
                    WHERE tenant_slug = ? AND dim_type = ? AND dim_key LIKE ?
                    ORDER BY clicks DESC, impressions DESC
                    LIMIT ?
                    """,
                    (clean, active_type, like, max(1, min(limit, 2000))),
                )
            else:
                order = "dim_key ASC" if active_type == "dates" else "clicks DESC, impressions DESC"
                rcur = conn.execute(
                    f"""
                    SELECT dim_key, clicks, impressions, ctr, position
                    FROM gsc_csv_rows
                    WHERE tenant_slug = ? AND dim_type = ?
                    ORDER BY {order}
                    LIMIT ?
                    """,
                    (clean, active_type, max(1, min(limit, 2000))),
                )
            rows = [dict(r) for r in rcur.fetchall()]

        return {
            "status": "SUCCESS",
            "tenant_slug": clean,
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            "datasets": datasets,
            "active_dim_type": active_type,
            "rows": rows,
        }
