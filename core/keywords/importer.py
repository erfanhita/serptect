"""
SerpTect — Keyword CSV Importer & Provenance Tracker
Loads, parses, and normalizes keyword datasets with data provenance.
"""

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional


@dataclass
class KeywordRecord:
    keyword: str
    search_volume: int
    cpc_usd: float = 0.0
    competition_index: float = 0.0
    intent: str = "UNKNOWN"
    target_cluster: str = "UNASSIGNED"
    data_provenance: str = "THIRD_PARTY_ESTIMATE"
    source_provider: str = "CSV_IMPORT"
    country: str = "IR"
    language: str = "fa"
    retrieved_at: str = "2026-10-29"
    uncertainty_flag: bool = False
    notes: str = ""


class KeywordImporter:
    """Parses keyword CSVs and maps column headers reliably."""

    HEADER_MAPPINGS = {
        "keyword": ["keyword", "kw", "query", "search term", "\u0639\u0628\u0627\u0631\u062a", "\u06a9\u0644\u0645\u0647 \u06a9\u0644\u06cc\u062f\u06cc"],
        "search_volume": ["volume", "search_volume", "search volume", "vol", "\u062d\u062c\u0645 \u062c\u0633\u062a\u062c\u0648", "\u0645\u06cc\u0627\u0646\u06af\u06cc\u0646 \u062c\u0633\u062a\u062c\u0648"],
        "cpc": ["cpc", "cpc_usd", "cost per click", "\u0647\u0632\u06cc\u0646\u0647 \u0647\u0631 \u06a9\u0644\u06cc\u06a9"],
        "competition": ["competition", "comp", "\u0631\u0642\u0627\u0628\u062a", "\u0633\u062e\u062a\u06cc"],
    }

    @classmethod
    def load_from_csv(
        cls,
        file_path: Path,
        default_provenance: str = "THIRD_PARTY_ESTIMATE",
        source_provider: str = "CSV_IMPORT"
    ) -> List[KeywordRecord]:
        if not file_path.exists():
            raise FileNotFoundError(f"Keyword file not found: {file_path}")

        records: List[KeywordRecord] = []
        with open(file_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                return records

            # Map actual headers to normalized keys
            col_map: Dict[str, str] = {}
            for col in reader.fieldnames:
                clean_col = col.strip().lower()
                for canonical, aliases in cls.HEADER_MAPPINGS.items():
                    if clean_col == canonical or clean_col in aliases:
                        col_map[canonical] = col
                        break

            if "keyword" not in col_map:
                raise ValueError(
                    f"CSV header missing required 'keyword' column. Found columns: {reader.fieldnames}"
                )

            kw_col = col_map["keyword"]
            vol_col = col_map.get("search_volume")
            cpc_col = col_map.get("cpc")
            comp_col = col_map.get("competition")

            for row in reader:
                raw_kw = row.get(kw_col, "").strip()
                if not raw_kw:
                    continue

                # Parse volume safely
                vol = 0
                if vol_col and row.get(vol_col):
                    try:
                        vol = int(float(str(row[vol_col]).replace(",", "").strip()))
                    except ValueError:
                        vol = 0

                # Parse cpc safely
                cpc = 0.0
                if cpc_col and row.get(cpc_col):
                    try:
                        cpc = float(str(row[cpc_col]).replace("$", "").replace(",", "").strip())
                    except ValueError:
                        cpc = 0.0

                # Parse competition safely
                comp = 0.0
                if comp_col and row.get(comp_col):
                    try:
                        comp = float(str(row[comp_col]).strip())
                    except ValueError:
                        comp = 0.0

                records.append(KeywordRecord(
                    keyword=raw_kw,
                    search_volume=vol,
                    cpc_usd=cpc,
                    competition_index=comp,
                    data_provenance=default_provenance,
                    source_provider=source_provider
                ))

        return records

