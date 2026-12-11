"""
SerpTect — Multi-Source CSV Ingestion Adapter
Parses and normalizes real CSV exports from Semrush, KWFinder, Ubersuggest, and custom tools.
Attaches explicit USER_IMPORTED provenance with zero synthetic padding.
"""

import csv
from pathlib import Path
from typing import List, Dict, Any, Optional
from core.keywords.importer import KeywordRecord
from core.providers.provenance import DataProvenance


class UserCSVProvider:
    """Ingests external tool CSV exports with rigorous schema detection."""

    # Headers for Semrush, Mangools, Ubersuggest, generic CSVs
    COLUMN_MAPPINGS = {
        "keyword": [
            "keyword", "search term", "query", "kw", "\u0639\u0628\u0627\u0631\u062a", "\u06a9\u0644\u0645\u0647 \u06a9\u0644\u06cc\u062f\u06cc",
            "keyword phrase", "terms"
        ],
        "search_volume": [
            "volume", "search volume", "search_volume", "monthly searches", "vol",
            "\u062d\u062c\u0645 \u062c\u0633\u062a\u062c\u0648", "\u0645\u06cc\u0627\u0646\u06af\u06cc\u0646 \u062c\u0633\u062a\u062c\u0648", "avg. monthly searches"
        ],
        "cpc_usd": [
            "cpc", "cpc (usd)", "cpc_usd", "cost per click", "\u0647\u0632\u06cc\u0646\u0647 \u0647\u0631 \u06a9\u0644\u06cc\u06a9"
        ],
        "competition": [
            "competition", "competitive density", "competition index", "kd",
            "keyword difficulty", "difficulty", "\u0631\u0642\u0627\u0628\u062a", "\u0633\u062e\u062a\u06cc"
        ]
    }

    @classmethod
    def detect_provider(cls, fieldnames: List[str]) -> str:
        fields = [f.strip().lower() for f in fieldnames]
        if any("competitive density" in f or "keyword difficulty" in f or "kd" in f for f in fields) and any("intent" in f for f in fields):
            return "SEMRUSH_EXPORT"
        elif any("mangools" in f or "kwd" in f for f in fields):
            return "KWFINDER_EXPORT"
        elif any("neilpatel" in f or f == "sd" or "seo difficulty" in f for f in fields):
            return "UBERSUGGEST_EXPORT"
        return "USER_CSV_EXPORT"

    @classmethod
    def load_keywords(cls, file_path: Path, source_provider: Optional[str] = None) -> List[KeywordRecord]:
        if not file_path.exists():
            raise FileNotFoundError(f"CSV file not found: {file_path}")

        records: List[KeywordRecord] = []
        with open(file_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                return records

            provider = source_provider or cls.detect_provider(reader.fieldnames)

            # Map columns
            field_map = {}
            for col in reader.fieldnames:
                clean_col = col.strip().lower()
                for target_key, aliases in cls.COLUMN_MAPPINGS.items():
                    if clean_col == target_key or clean_col in aliases:
                        field_map[target_key] = col
                        break

            if "keyword" not in field_map:
                raise ValueError(
                    f"Required 'keyword' column not identified in CSV: {reader.fieldnames}"
                )

            kw_col = field_map["keyword"]
            vol_col = field_map.get("search_volume")
            cpc_col = field_map.get("cpc_usd")
            comp_col = field_map.get("competition")

            for row in reader:
                kw = str(row.get(kw_col, "")).strip()
                if not kw:
                    continue

                # Safely parse volume
                vol = None
                if vol_col and row.get(vol_col) is not None:
                    raw_vol = str(row[vol_col]).replace(",", "").strip()
                    if raw_vol and raw_vol.lower() not in {"n/a", "null", "-", ""}:
                        try:
                            vol = int(float(raw_vol))
                        except ValueError:
                            vol = None

                # Safely parse CPC
                cpc = None
                if cpc_col and row.get(cpc_col) is not None:
                    raw_cpc = str(row[cpc_col]).replace("$", "").replace(",", "").strip()
                    if raw_cpc and raw_cpc.lower() not in {"n/a", "null", "-", ""}:
                        try:
                            cpc = float(raw_cpc)
                        except ValueError:
                            cpc = None

                # Safely parse competition
                comp = None
                if comp_col and row.get(comp_col) is not None:
                    raw_comp = str(row[comp_col]).replace("%", "").strip()
                    if raw_comp and raw_comp.lower() not in {"n/a", "null", "-", ""}:
                        try:
                            comp = float(raw_comp)
                            if comp > 1.0 and comp <= 100.0:
                                comp = round(comp / 100.0, 2)  # normalize 0-100 to 0.0-1.0
                        except ValueError:
                            comp = None

                records.append(KeywordRecord(
                    keyword=kw,
                    search_volume=vol if vol is not None else 0,
                    cpc_usd=cpc if cpc is not None else 0.0,
                    competition_index=comp if comp is not None else 0.0,
                    data_provenance=DataProvenance.USER_IMPORTED.value,
                    source_provider=provider,
                    notes=f"Imported from {provider} on {file_path.name}"
                ))

        return records
