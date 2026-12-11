"""
SerpTect — Keyword Bank & Keyword-to-URL Mapping Repositories
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.db.repositories.base import BaseRepository


class KeywordsBankRepository(BaseRepository):
    def upsert_keywords(self, tenant_slug: str, records: List[Dict[str, Any]]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        inserted = 0
        with self._conn(tenant_slug) as conn:
            for r in records:
                kw = r.get("keyword") or r.get("term")
                if not kw:
                    continue
                vol = int(r.get("search_volume") or 0)
                cpc = float(r.get("cpc_usd") or 0.0)
                intent = r.get("intent") or r.get("search_intent", "INFORMATIONAL")
                cluster = r.get("target_cluster", "")
                prov = r.get("data_provenance") or r.get("provenance", "MODEL_HYPOTHESIS")
                source = r.get("source_provider", "autonomous_researcher")
                conn.execute(
                    """
                    INSERT INTO keywords_bank (tenant_slug, keyword, search_volume, cpc_usd, intent, target_cluster, data_provenance, source_provider, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tenant_slug, keyword) DO UPDATE SET
                        search_volume=excluded.search_volume,
                        cpc_usd=excluded.cpc_usd,
                        intent=excluded.intent,
                        target_cluster=excluded.target_cluster,
                        data_provenance=excluded.data_provenance
                    """,
                    (tenant_slug.lower().strip(), kw, vol, cpc, intent, cluster, prov, source, now)
                )
                inserted += 1
        return inserted

    def get_keywords(self, tenant_slug: str, min_volume: int = 0, intent: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            query = "SELECT * FROM keywords_bank WHERE tenant_slug = ? AND search_volume >= ?"
            params = [tenant_slug.lower().strip(), min_volume]
            if intent:
                query += " AND intent = ?"
                params.append(intent.upper())
            query += " ORDER BY search_volume DESC LIMIT ?"
            params.append(limit)
            cur = conn.execute(query, tuple(params))
            return [dict(r) for r in cur.fetchall()]


class KeywordMappingRepository(BaseRepository):
    def upsert_mapping(
        self,
        tenant_slug: str,
        project_id: str,
        primary_keyword: str,
        target_url: Optional[str] = None,
        recommended_page_type: str = "BLOG_GUIDE",
        search_intent: str = "INFORMATIONAL",
        search_volume: int = 0,
        volume_source: str = "THIRD_PARTY_ESTIMATE",
        cluster_id: Optional[str] = None,
        secondary_keywords: Optional[List[str]] = None,
        current_ranking_url: Optional[str] = None,
        cannibalization_risk: str = "LOW",
        confidence: float = 0.8,
        evidence: str = "",
        status: str = "SUGGESTED",
        notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        mapping_id = f"map_{uuid.uuid4().hex[:8]}"

        resolved_id = mapping_id
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT mapping_id FROM keyword_mappings WHERE tenant_slug = ? AND project_id = ? AND primary_keyword = ?",
                (tenant_slug.lower().strip(), project_id, primary_keyword.strip())
            )
            existing = cur.fetchone()
            if existing:
                resolved_id = existing["mapping_id"]
                conn.execute(
                    """
                    UPDATE keyword_mappings SET
                        target_url = ?, recommended_page_type = ?, search_intent = ?,
                        search_volume = ?, volume_source = ?, cluster_id = ?,
                        secondary_keywords_json = ?, current_ranking_url = ?,
                        cannibalization_risk = ?, confidence = ?, evidence = ?,
                        status = ?, notes = ?, updated_at = ?
                    WHERE mapping_id = ? AND tenant_slug = ?
                    """,
                    (
                        target_url, recommended_page_type, search_intent, search_volume,
                        volume_source, cluster_id,
                        json.dumps(secondary_keywords or [], ensure_ascii=False),
                        current_ranking_url, cannibalization_risk, confidence, evidence,
                        status, notes, now, resolved_id, tenant_slug.lower().strip()
                    )
                )
            else:
                conn.execute(
                    """
                    INSERT INTO keyword_mappings (
                        mapping_id, tenant_slug, project_id, cluster_id, primary_keyword,
                        secondary_keywords_json, search_intent, search_volume, volume_source,
                        current_ranking_url, target_url, recommended_page_type, cannibalization_risk,
                        confidence, evidence, status, last_reviewed, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        mapping_id, tenant_slug.lower().strip(), project_id, cluster_id, primary_keyword.strip(),
                        json.dumps(secondary_keywords or [], ensure_ascii=False),
                        search_intent, search_volume, volume_source, current_ranking_url,
                        target_url, recommended_page_type, cannibalization_risk, confidence,
                        evidence, status, now, notes, now, now
                    )
                )
        return self.get_mapping(resolved_id, tenant_slug)

    def get_mapping(self, mapping_id: str, tenant_slug: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT * FROM keyword_mappings WHERE mapping_id = ? AND tenant_slug = ?",
                (mapping_id, tenant_slug.lower().strip())
            )
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["secondary_keywords"] = json.loads(d.get("secondary_keywords_json") or "[]")
            return d

    def update_mapping(self, mapping_id: str, tenant_slug: str, **updates) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        allowed = {"target_url", "recommended_page_type", "status", "cannibalization_risk", "confidence", "evidence", "notes"}
        set_clauses = ["updated_at = ?"]
        params: List[Any] = [now]
        for k, v in updates.items():
            if k in allowed:
                set_clauses.append(f"{k} = ?")
                params.append(v)
            elif k == "secondary_keywords":
                set_clauses.append("secondary_keywords_json = ?")
                params.append(json.dumps(v, ensure_ascii=False))

        params.extend([mapping_id, tenant_slug.lower().strip()])
        query = f"UPDATE keyword_mappings SET {', '.join(set_clauses)} WHERE mapping_id = ? AND tenant_slug = ?"
        with self._conn(tenant_slug) as conn:
            conn.execute(query, tuple(params))
        return self.get_mapping(mapping_id, tenant_slug)

    def update_status_by_page_id(self, tenant_slug: str, page_id: str, status: str) -> None:
        clean_slug = tenant_slug.lower().strip()
        clean_pid = page_id.strip()
        with self._conn(clean_slug) as conn:
            conn.execute(
                """
                UPDATE keyword_mappings SET
                    status = ?,
                    last_reviewed = datetime('now')
                WHERE tenant_slug = ? AND (mapping_id = ? OR notes LIKE ?)
                """,
                (status, clean_slug, clean_pid, f'%"{clean_pid}"%'),
            )

    def list_mappings(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        cannibalization_risk: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM keyword_mappings WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if status:
            query += " AND status = ?"
            params.append(status.upper())
        if cannibalization_risk:
            query += " AND cannibalization_risk = ?"
            params.append(cannibalization_risk.upper())

        query += " ORDER BY search_volume DESC, created_at DESC"
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["secondary_keywords"] = json.loads(d.get("secondary_keywords_json") or "[]")
                results.append(d)
            return results
