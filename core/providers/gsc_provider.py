"""
SerpTect — Google Search Console Read-Only Security Provider
Enforces strict read-only access, completely blocks Removals endpoints,
and executes live queries via authenticated Service Account (RS256 JWT).
"""

import os
import re
import time
import json
import logging
import urllib.request
import urllib.parse
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from pathlib import Path
import jwt

from core.providers.provenance import DataProvenance

logger = logging.getLogger("SerpTect.GSCProvider")

# STRICT READ-ONLY ALLOWLIST
GSC_ALLOWED_METHODS = {
    "sites.list",
    "sites.get",
    "searchanalytics.query",
    "urlInspection.index.inspect",
    "sitemaps.list",
    "sitemaps.get",
}

# FORBIDDEN ENDPOINTS & OPERATIONS (FAIL-CLOSED)
GSC_FORBIDDEN_PATTERNS = [
    r"removal",
    r"urlRemoval",
    r"delete",
    r"submit",
    r"addProperty",
    r"deleteProperty",
    r"manageUsers",
    r"siteModification",
]


class GSCSecurityViolation(Exception):
    """Raised when any mutating, removal, or unauthorized GSC operation is attempted."""
    pass


class GoogleSearchConsoleProvider:
    """
    Security-hardened, Read-Only Google Search Console connector for SerpTect.
    Supports Service Account RS256 JWT authentication and live API queries.
    """

    def __init__(self, workspace_root: Optional[Path] = None, credentials_path: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.cred_path = Path(credentials_path) if credentials_path else (self.workspace_root / "data" / "gsc_credentials.json")
        self._cached_token = None
        self._token_expiry = 0

    def _validate_operation(self, method_name: str, target_url_or_prop: str = "") -> None:
        """Enforces strict security allowlist and absolute prohibition on Removals."""
        combined_text = f"{method_name} {target_url_or_prop}"
        for pattern in GSC_FORBIDDEN_PATTERNS:
            if re.search(pattern, combined_text, re.IGNORECASE):
                raise GSCSecurityViolation(
                    f"SECURITY VIOLATION: Operation matches forbidden pattern '{pattern}'. "
                    f"All removals, submissions, and property modifications are strictly barred."
                )

        if method_name not in GSC_ALLOWED_METHODS:
            raise GSCSecurityViolation(
                f"SECURITY VIOLATION: Method '{method_name}' is not in the GSC Read-Only allowlist: "
                f"{sorted(list(GSC_ALLOWED_METHODS))}. Operation denied (Fail-Closed)."
            )

    def get_access_token(self) -> Optional[str]:
        """Obtains a valid Google OAuth2 access token with scope webmasters.readonly."""
        now = int(time.time())
        if self._cached_token and self._token_expiry > now + 60:
            return self._cached_token

        if not self.cred_path.exists():
            return None

        try:
            with open(self.cred_path, "r", encoding="utf-8") as f:
                sa = json.load(f)

            client_email = sa["client_email"]
            private_key = sa["private_key"]

            payload = {
                "iss": client_email,
                "sub": client_email,
                "aud": "https://oauth2.googleapis.com/token",
                "iat": now,
                "exp": now + 3600,
                "scope": "https://www.googleapis.com/auth/webmasters.readonly"
            }

            signed_jwt = jwt.encode(payload, private_key, algorithm="RS256")
            post_data = urllib.parse.urlencode({
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": signed_jwt
            }).encode("utf-8")

            req = urllib.request.Request("https://oauth2.googleapis.com/token", data=post_data)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self._cached_token = data["access_token"]
                self._token_expiry = now + int(data.get("expires_in", 3600))
                return self._cached_token
        except Exception as exc:
            logger.error(f"Error obtaining GSC token: {exc}")
            return None

    def list_sites(self) -> List[Dict[str, Any]]:
        """Calls sites.list (read-only)."""
        self._validate_operation("sites.list")
        token = self.get_access_token()
        if not token:
            return []

        req = urllib.request.Request(
            "https://www.googleapis.com/webmasters/v3/sites",
            headers={"Authorization": f"Bearer {token}"}
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("siteEntry", [])
        except Exception as exc:
            logger.error(f"Error listing GSC sites: {exc}")
            return []

    def check_connection(self, property_id: str) -> Dict[str, Any]:
        """Validates real connection status for a GSC property."""
        self._validate_operation("sites.get", property_id)
        checked_at = datetime.now(timezone.utc).isoformat()
        token = self.get_access_token()

        if not token:
            return {
                "property_id": property_id,
                "status": "AUTHENTICATION_REQUIRED",
                "is_operational": False,
                "permission_level": "NONE",
                "checked_at": checked_at,
                "read_only_enforced": True,
                "removals_blocked": True,
                "allowed_methods": list(GSC_ALLOWED_METHODS),
                "diagnostic_details": ["No valid Service Account or OAuth credentials with webmasters.readonly scope."],
                "data_provenance": "MODEL_HYPOTHESIS"
            }

        sites = self.list_sites()
        matched_site = None
        for s in sites:
            if s.get("siteUrl") == property_id or s.get("siteUrl", "").rstrip("/") == property_id.replace("sc-domain:", "https://").rstrip("/"):
                matched_site = s
                break

        if matched_site:
            perm = matched_site.get("permissionLevel", "siteRestrictedUser")
            return {
                "property_id": property_id,
                "status": "CONNECTED_READ_ONLY",
                "is_operational": True,
                "permission_level": perm,
                "checked_at": checked_at,
                "read_only_enforced": True,
                "removals_blocked": True,
                "allowed_methods": list(GSC_ALLOWED_METHODS),
                "diagnostic_details": [f"Live Google Search Console connection verified with permission: {perm}"],
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
            }

        return {
            "property_id": property_id,
            "status": "PROPERTY_NOT_ACCESSIBLE",
            "is_operational": False,
            "permission_level": "NONE",
            "checked_at": checked_at,
            "read_only_enforced": True,
            "removals_blocked": True,
            "allowed_methods": list(GSC_ALLOWED_METHODS),
            "diagnostic_details": [
                "Service Account authenticated successfully with webmasters.readonly scope.",
                f"Property '{property_id}' is not yet in the sites list. Please add the Service Account email as a user with 'Restricted' permissions in Google Search Console."
            ],
            "data_provenance": "MODEL_HYPOTHESIS"
        }

    def query_search_analytics(
        self,
        property_id: str,
        start_date: str,
        end_date: str,
        dimensions: Optional[List[str]] = None,
        row_limit: int = 1000,
        dimension_filter_groups: Optional[List[Dict[str, Any]]] = None,
        search_type: str = "web"
    ) -> Dict[str, Any]:
        """Executes read-only searchanalytics.query."""
        self._validate_operation("searchanalytics.query", property_id)
        conn = self.check_connection(property_id)
        if not conn["is_operational"]:
            return {
                "property_id": property_id,
                "status": conn["status"],
                "message": conn["diagnostic_details"][0],
                "row_count": 0,
                "rows": [],
                "is_dataset_complete": False,
                "data_limitations": "Live GSC API not accessible for this property; returning zero rows (Zero Fabrication Invariant).",
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value if conn["is_operational"] else "MODEL_HYPOTHESIS",
                "query_params": {
                    "start_date": start_date,
                    "end_date": end_date,
                    "dimensions": dimensions or ["query"],
                    "row_limit": row_limit
                }
            }

        token = self.get_access_token()
        encoded_prop = urllib.parse.quote(property_id, safe="")
        url = f"https://www.googleapis.com/webmasters/v3/sites/{encoded_prop}/searchAnalytics/query"
        body: Dict[str, Any] = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions or ["query"],
            "rowLimit": min(row_limit, 5000),
            "type": search_type or "web",
        }
        if dimension_filter_groups:
            body["dimensionFilterGroups"] = dimension_filter_groups

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
        )

        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                rows = data.get("rows", [])
                return {
                    "status": "SUCCESS",
                    "property_id": property_id,
                    "row_count": len(rows),
                    "rows": rows,
                    "is_dataset_complete": len(rows) < min(row_limit, 5000),
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
                    "query_params": body
                }
        except Exception as exc:
            return {
                "status": "FAILED",
                "property_id": property_id,
                "error": str(exc),
                "row_count": 0,
                "rows": [],
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
            }

    def inspect_url(self, property_id: str, inspection_url: str) -> Dict[str, Any]:
        """Executes read-only urlInspection.index.inspect."""
        self._validate_operation("urlInspection.index.inspect", inspection_url)
        conn = self.check_connection(property_id)
        checked_at = datetime.now(timezone.utc).isoformat()
        if not conn["is_operational"]:
            return {
                "property_id": property_id,
                "inspection_url": inspection_url,
                "status": conn["status"],
                "checked_at": checked_at,
                "indexing_state": "UNVERIFIED_API_OFFLINE",
                "coverage_state": "UNVERIFIED_API_OFFLINE",
                "data_provenance": "MODEL_HYPOTHESIS",
                "notes": "Service account must be added to Search Console panel before live inspection."
            }

        token = self.get_access_token()
        url = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
        body = {
            "inspectionUrl": inspection_url,
            "siteUrl": property_id
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                result = data.get("inspectionResult", {})
                index_status = result.get("indexStatusResult", {})
                return {
                    "property_id": property_id,
                    "inspection_url": inspection_url,
                    "status": "SUCCESS",
                    "checked_at": checked_at,
                    "indexing_state": index_status.get("indexingState", "UNKNOWN"),
                    "coverage_state": index_status.get("coverageState", "UNKNOWN"),
                    "last_crawl_time": index_status.get("lastCrawlTime"),
                    "crawled_as": index_status.get("crawledAs"),
                    "google_canonical": index_status.get("googleCanonical"),
                    "user_declared_canonical": index_status.get("userCanonical"),
                    "robots_information": index_status.get("robotsTxtState", "UNKNOWN"),
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
                }
        except Exception as exc:
            return {
                "property_id": property_id,
                "inspection_url": inspection_url,
                "status": "FAILED",
                "error": str(exc),
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
            }

    def list_sitemaps(self, property_id: str) -> Dict[str, Any]:
        """Lists sitemaps (read-only)."""
        self._validate_operation("sitemaps.list", property_id)
        conn = self.check_connection(property_id)
        if not conn["is_operational"]:
            return {"property_id": property_id, "status": conn["status"], "sitemaps": [], "count": 0}

        token = self.get_access_token()
        encoded_prop = urllib.parse.quote(property_id, safe="")
        url = f"https://www.googleapis.com/webmasters/v3/sites/{encoded_prop}/sitemaps"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                sitemaps = data.get("sitemap", [])
                return {
                    "property_id": property_id,
                    "status": "SUCCESS",
                    "sitemaps": sitemaps,
                    "count": len(sitemaps),
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
                }
        except Exception as exc:
            return {"property_id": property_id, "status": "FAILED", "error": str(exc), "sitemaps": [], "count": 0}


    @classmethod
    def calculate_query_cannibalization_hhi(
        cls,
        query_page_rows: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Calculates Herfindahl-Hirschman Index (HHI = sum(s_i^2)) on impression shares
        across URLs ranking for each search query.
        s_i: percentage of total query impressions received by page i.
        Flags queries where impressions are split across multiple pages (cannibalization).
        """
        query_buckets: Dict[str, List[Dict[str, Any]]] = {}
        for row in query_page_rows:
            q = row.get("query") or (row.get("keys", [""])[0] if row.get("keys") else "")
            p = row.get("page") or (row.get("keys", ["", ""])[1] if len(row.get("keys", [])) > 1 else "")
            if not q or not p:
                continue
            query_buckets.setdefault(q, []).append({
                "page": p,
                "impressions": float(row.get("impressions", 0)),
                "clicks": float(row.get("clicks", 0)),
                "position": float(row.get("position", 0)),
            })

        results = {}
        for q, pages in query_buckets.items():
            total_imp = sum(p["impressions"] for p in pages)
            if total_imp == 0 or len(pages) == 1:
                results[q] = {
                    "query": q,
                    "hhi_index": 10000.0,
                    "risk_level": "LOW_RISK_DOMINANT_PAGE",
                    "total_impressions": total_imp,
                    "pages_competing_count": len(pages),
                    "pages": pages,
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
                }
                continue

            shares = [(p["page"], (p["impressions"] / total_imp) * 100.0, p["clicks"], p["position"]) for p in pages]
            hhi = sum(s[1] ** 2 for s in shares)

            competing_above_20 = [s for s in shares if s[1] >= 20.0]
            if hhi <= 5500 and len(competing_above_20) >= 2:
                risk = "HIGH_CANNIBALIZATION_RISK"
            elif hhi < 7500 and len(competing_above_20) >= 2:
                risk = "MODERATE_CANNIBALIZATION_RISK"
            else:
                risk = "LOW_RISK_DOMINANT_PAGE"

            results[q] = {
                "query": q,
                "hhi_index": round(hhi, 2),
                "risk_level": risk,
                "total_impressions": total_imp,
                "pages_competing_count": len(pages),
                "pages": [
                    {"page": s[0], "impression_share": round(s[1], 1), "clicks": s[2], "position": round(s[3], 1)}
                    for s in sorted(shares, key=lambda x: x[1], reverse=True)
                ],
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            }

        return results

    @classmethod
    def detect_weekday_zscore_anomalies(
        cls,
        daily_rows: List[Dict[str, Any]],
        z_threshold: float = 1.65,
    ) -> List[Dict[str, Any]]:
        """
        Calculates day-of-week adjusted Z-score anomaly detection.
        Groups traffic by weekday (Monday=0 ... Sunday=6) to control for weekly seasonality,
        flagging true statistically significant drops or spikes.
        """
        by_weekday: Dict[int, List[Dict[str, Any]]] = {}
        for row in daily_rows:
            date_str = row.get("date") or (row.get("keys", [""])[0] if row.get("keys") else "")
            if not date_str:
                continue
            try:
                dt = datetime.strptime(date_str, "%Y-%m-%d")
                wd = dt.weekday()
                by_weekday.setdefault(wd, []).append(row)
            except Exception:
                continue

        anomalies = []
        for wd, items in by_weekday.items():
            if len(items) < 3:
                continue
            clicks = [float(r.get("clicks", 0)) for r in items]
            mean_c = sum(clicks) / len(clicks)
            variance = sum((c - mean_c) ** 2 for c in clicks) / len(clicks)
            std_c = variance ** 0.5
            if std_c == 0:
                continue

            for r in items:
                c_val = float(r.get("clicks", 0))
                z = (c_val - mean_c) / std_c
                if abs(z) >= z_threshold:
                    anomalies.append({
                        "date": r.get("date") or (r.get("keys", [""])[0] if r.get("keys") else ""),
                        "weekday": wd,
                        "clicks": c_val,
                        "weekday_mean": round(mean_c, 1),
                        "weekday_std": round(std_c, 2),
                        "z_score": round(z, 2),
                        "anomaly_type": "SPIKE" if z > 0 else "DROP",
                        "severity": "CRITICAL" if abs(z) >= 3.0 else "HIGH",
                        "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
                    })

        anomalies.sort(key=lambda x: x["date"])
        return anomalies

    @classmethod
    def detect_click_anomalies_zscore(
        cls,
        daily_series: List[Dict[str, Any]],
        z_threshold: float = 2.5
    ) -> List[Dict[str, Any]]:
        """
        Calculates Z-score anomaly detection on Search Console performance time series.
        Z = (x - mean) / std_dev
        Flags statistical anomalies (|Z| >= z_threshold) with FIRST_PARTY_MEASURED provenance.
        """
        if len(daily_series) < 7:
            return []

        clicks = [float(row.get("clicks", 0)) for row in daily_series]
        mean_clicks = sum(clicks) / len(clicks)
        variance = sum((c - mean_clicks) ** 2 for c in clicks) / len(clicks)
        std_dev = variance ** 0.5

        if std_dev == 0:
            return []

        anomalies = []
        for row in daily_series:
            val = float(row.get("clicks", 0))
            z = (val - mean_clicks) / std_dev
            if abs(z) >= z_threshold:
                anomalies.append({
                    "date": row.get("date") or (row.get("keys", [""])[0] if row.get("keys") else ""),
                    "clicks": val,
                    "mean_clicks": round(mean_clicks, 1),
                    "std_dev": round(std_dev, 2),
                    "z_score": round(z, 2),
                    "anomaly_type": "SPIKE" if z > 0 else "DROP",
                    "severity": "CRITICAL" if abs(z) >= 3.5 else "HIGH",
                    "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
                })

        return anomalies

    @classmethod
    def detect_content_decay(
        cls,
        current_period_rows: List[Dict[str, Any]],
        prior_period_rows: List[Dict[str, Any]],
        clicks_drop_ratio: float = 0.20,
        position_drop_threshold: float = 2.5
    ) -> List[Dict[str, Any]]:
        """
        Detects decaying content by comparing performance across two periods.
        Flags URLs whose clicks dropped >= clicks_drop_ratio AND average position worsened >= position_drop_threshold.
        """
        prior_map = {
            r.get("page") or (r.get("keys", [""])[0] if r.get("keys") else ""): r
            for r in prior_period_rows
        }

        decaying_pages = []
        for curr in current_period_rows:
            url = curr.get("page") or (curr.get("keys", [""])[0] if curr.get("keys") else "")
            if not url or url not in prior_map:
                continue

            prior = prior_map[url]
            curr_clicks = float(curr.get("clicks", 0))
            prior_clicks = float(prior.get("clicks", 0))

            curr_pos = float(curr.get("position", 0))
            prior_pos = float(prior.get("position", 0))

            if prior_clicks >= 10:
                click_delta = curr_clicks - prior_clicks
                drop_pct = (prior_clicks - curr_clicks) / prior_clicks
                pos_worsened = curr_pos - prior_pos

                if drop_pct >= clicks_drop_ratio and pos_worsened >= position_drop_threshold:
                    decaying_pages.append({
                        "url": url,
                        "prior_clicks": prior_clicks,
                        "current_clicks": curr_clicks,
                        "click_loss": round(click_delta, 1),
                        "drop_percentage": round(drop_pct * 100, 1),
                        "prior_position": round(prior_pos, 1),
                        "current_position": round(curr_pos, 1),
                        "position_worsened_by": round(pos_worsened, 1),
                        "decay_severity": "CRITICAL" if drop_pct >= 0.50 else "HIGH",
                        "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value
                    })

        decaying_pages.sort(key=lambda x: x["click_loss"])
        return decaying_pages


GSCProvider = GoogleSearchConsoleProvider

