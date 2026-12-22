"""
SerpTect — Multi-Source Keyword CSV Importer & Local Bank
Parses CSV exports from Semrush, Ahrefs, Google Keyword Planner, KWFinder,
Ubersuggest, or custom spreadsheets (English & Persian headers) into each
tenant's isolated SQLite WAL database with honest provenance tags.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.db.connection import get_tenant_db_connection
from core.keywords.intent_classifier import IntentClassifier
from core.providers.provenance import DataProvenance

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_HEADER_ALIASES: Dict[str, Tuple[str, ...]] = {
    "keyword": ("keyword", "query", "top queries", "search term", "keywords", "کلمه کلیدی", "کلمات کلیدی", "عبارت"),
    "volume": ("search volume", "volume", "avg. monthly searches", "monthly searches", "vol", "حجم جستجو", "جستجو"),
    "kd": ("keyword difficulty", "kd", "difficulty", "kd %", "سختی"),
    "cpc": ("cpc", "cpc (usd)", "cost per click", "cpc ($)", "هزینه کلیک"),
    "intent": ("intent", "search intent", "قصد جستجو"),
    "url": ("url", "current url", "ranking url", "target url", "page", "لینک", "صفحه"),
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\ufeff", "").strip().lower())


def _parse_num(val: Any) -> float:
    raw = str(val or "").translate(_DIGIT_MAP)
    raw = raw.replace(",", "").replace("،", "").replace("$", "").replace("%", "").replace("٪", "").strip()
    if not raw or raw in ("-", "—", "n/a", "N/A", "null"):
        return 0.0
    if raw.upper().endswith("K"):
        try:
            return float(raw[:-1]) * 1000.0
        except ValueError:
            return 0.0
    if raw.upper().endswith("M"):
        try:
            return float(raw[:-1]) * 1_000_000.0
        except ValueError:
            return 0.0
    try:
        return float(raw)
    except ValueError:
        return 0.0


def _detect_source(headers: List[str], filename: str) -> str:
    hl = " ".join(_norm(h) for h in headers)
    fl = (filename or "").lower()
    if "semrush" in fl or "competitive density" in hl:
        return "SEMRUSH_EXPORT"
    if "ahrefs" in fl or "traffic potential" in hl or "parent topic" in hl:
        return "AHREFS_EXPORT"
    if "avg. monthly searches" in hl or "planner" in fl:
        return "GOOGLE_KEYWORD_PLANNER"
    if "mangools" in fl or "kwfinder" in fl:
        return "KWFINDER_EXPORT"
    if "ubersuggest" in fl:
        return "UBERSUGGEST_EXPORT"
    return "CSV_IMPORT"


def parse_keywords_csv_text(csv_text: str, filename: str = "keywords.csv") -> Dict[str, Any]:
    text = (csv_text or "").lstrip("\ufeff").strip()
    if not text:
        raise ValueError("Keyword CSV is empty.")

    sample = "\n".join(text.splitlines()[:5])
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = list(reader.fieldnames or [])
    if not headers:
        raise ValueError(f"Could not read headers from {filename}.")

    norm_map = {_norm(h): h for h in headers if h}
    col_map: Dict[str, str] = {}
    for key, aliases in _HEADER_ALIASES.items():
        for a in aliases:
            if a in norm_map:
                col_map[key] = norm_map[a]
                break

    kw_col = col_map.get("keyword") or headers[0]
    source_provider = _detect_source(headers, filename)

    dedup: Dict[str, Dict[str, Any]] = {}
    for row in reader:
        kw = re.sub(r"\s+", " ", str(row.get(kw_col) or "").strip())
        if not kw:
            continue
        k_norm = kw.lower()
        vol = int(round(_parse_num(row.get(col_map["volume"])))) if "volume" in col_map else 0
        kd = round(_parse_num(row.get(col_map["kd"])), 1) if "kd" in col_map else 0.0
        cpc = round(_parse_num(row.get(col_map["cpc"])), 2) if "cpc" in col_map else 0.0
        raw_intent = str(row.get(col_map["intent"]) or "").strip().upper() if "intent" in col_map else ""
        if raw_intent and any(x in raw_intent for x in ("TRANS", "COMM", "INFO", "NAV")):
            if "TRANS" in raw_intent:
                intent = "TRANSACTIONAL"
            elif "COMM" in raw_intent:
                intent = "COMMERCIAL"
            elif "NAV" in raw_intent:
                intent = "NAVIGATIONAL"
            else:
                intent = "INFORMATIONAL"
        else:
            intent_res = IntentClassifier.classify(kw)
            intent = intent_res[0] if isinstance(intent_res, tuple) else str(getattr(intent_res, "intent", intent_res))
            intent = intent.upper()

        url_val = str(row.get(col_map["url"]) or "").strip() if "url" in col_map else ""
        prev = dedup.get(k_norm)
        if not prev or vol > prev["search_volume"]:
            dedup[k_norm] = {
                "keyword": kw,
                "search_volume": vol,
                "keyword_difficulty": kd,
                "cpc_usd": cpc,
                "intent": intent,
                "ranking_url": url_val,
                "source_provider": source_provider,
                "data_provenance": DataProvenance.USER_IMPORTED.value,
            }

    rows = sorted(dedup.values(), key=lambda r: (r["search_volume"], r["keyword"]), reverse=True)
    if not rows:
        raise ValueError("No valid keyword rows found in CSV.")

    intent_counts: Dict[str, int] = {}
    for r in rows:
        intent_counts[r["intent"]] = intent_counts.get(r["intent"], 0) + 1

    return {
        "source_provider": source_provider,
        "source_filename": Path(filename).name,
        "row_count": len(rows),
        "total_volume": sum(r["search_volume"] for r in rows),
        "intent_breakdown": intent_counts,
        "rows": rows,
        "data_provenance": DataProvenance.USER_IMPORTED.value,
    }


class KeywordsCSVImporter:
    """Stores and retrieves imported keyword CSV rows per tenant in SQLite WAL."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()

    def _ensure_schema(self, conn) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS imported_keywords (
                tenant_slug TEXT NOT NULL,
                keyword_norm TEXT NOT NULL,
                keyword TEXT NOT NULL,
                search_volume INTEGER DEFAULT 0,
                keyword_difficulty REAL DEFAULT 0.0,
                cpc_usd REAL DEFAULT 0.0,
                intent TEXT DEFAULT 'INFORMATIONAL',
                ranking_url TEXT DEFAULT '',
                source_provider TEXT DEFAULT 'CSV_IMPORT',
                data_provenance TEXT DEFAULT 'USER_IMPORTED',
                imported_at TEXT NOT NULL,
                PRIMARY KEY (tenant_slug, keyword_norm)
            )
            """
        )

    def import_text(self, tenant_slug: str, csv_text: str, filename: str = "keywords.csv") -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        parsed = parse_keywords_csv_text(csv_text, filename=filename)
        now_iso = datetime.now(timezone.utc).isoformat()
        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            conn.executemany(
                """
                INSERT OR REPLACE INTO imported_keywords
                    (tenant_slug, keyword_norm, keyword, search_volume, keyword_difficulty, cpc_usd, intent, ranking_url, source_provider, data_provenance, imported_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        clean,
                        r["keyword"].lower(),
                        r["keyword"],
                        r["search_volume"],
                        r["keyword_difficulty"],
                        r["cpc_usd"],
                        r["intent"],
                        r["ranking_url"],
                        r["source_provider"],
                        r["data_provenance"],
                        now_iso,
                    )
                    for r in parsed["rows"]
                ],
            )
            conn.commit()
        return {
            "status": "SUCCESS",
            "tenant_slug": clean,
            "imported_at": now_iso,
            **{k: v for k, v in parsed.items() if k != "rows"},
        }

    def list_keywords(
        self,
        tenant_slug: str,
        intent: str = "",
        search: str = "",
        limit: int = 200,
    ) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            clauses = ["tenant_slug = ?"]
            params: List[Any] = [clean]
            if intent and intent.upper() != "ALL":
                clauses.append("intent = ?")
                params.append(intent.upper().strip())
            if search.strip():
                clauses.append("keyword LIKE ?")
                params.append(f"%{search.strip()}%")
            where_sql = " AND ".join(clauses)
            cur = conn.execute(
                f"""
                SELECT keyword, search_volume, keyword_difficulty, cpc_usd, intent, ranking_url, source_provider, data_provenance, imported_at
                FROM imported_keywords
                WHERE {where_sql}
                ORDER BY search_volume DESC, keyword ASC
                LIMIT ?
                """,
                (*params, max(1, min(limit, 2000))),
            )
            rows = [dict(r) for r in cur.fetchall()]
            sum_cur = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(search_volume), 0) FROM imported_keywords WHERE tenant_slug = ?",
                (clean,),
            )
            total_count, total_volume = sum_cur.fetchone()

        return {
            "status": "SUCCESS" if rows else "EMPTY",
            "tenant_slug": clean,
            "total_count": total_count or 0,
            "total_volume": total_volume or 0,
            "rows": rows,
            "data_provenance": DataProvenance.USER_IMPORTED.value,
        }
