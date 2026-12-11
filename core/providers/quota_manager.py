"""
SerpTect — Atomic Quota Manager & Provider Cache
Enforces strict quota limits across shared SEO providers with transaction-safe
reservation ledger (RESERVED, COMMITTED, RELEASED, UNKNOWN) and request normalization.
"""

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from core.db.connection import get_db_connection


class QuotaExceededError(Exception):
    """Raised when daily quota limit has been exhausted."""
    pass


class AtomicQuotaManager:
    """
    Thread-safe, transaction-safe Quota Manager using SQLite BEGIN IMMEDIATE
    to prevent race conditions between concurrent agents.
    """

    DEFAULT_LIMITS = {
        "semrush": 20,
        "kwfinder": 20,
        "keywordtool": 1,
        "motionarray": 10,
    }

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = workspace_root

    def _get_conn(self) -> sqlite3.Connection:
        return get_db_connection(self.workspace_root)

    def reserve_quota(self, provider: str, tenant_slug: str, action: str, units: int = 1) -> str:
        """
        Atomically checks remaining quota and reserves units.
        Returns: transaction_id (UUID string)
        Raises: QuotaExceededError if limit is reached.
        """
        provider = provider.lower().strip()
        txn_id = f"tx_quota_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()

        conn = self._get_conn()
        try:
            # Transaction with immediate lock
            conn.execute("BEGIN IMMEDIATE")
            
            # Fetch current quota limit and usage
            cur = conn.execute("SELECT daily_limit, current_usage FROM quota_limits WHERE provider = ?", (provider,))
            row = cur.fetchone()
            if not row:
                # Seed if missing
                limit = self.DEFAULT_LIMITS.get(provider, 20)
                conn.execute(
                    "INSERT INTO quota_limits (provider, daily_limit, current_usage, reset_at) VALUES (?, ?, 0, datetime('now', '+1 day'))",
                    (provider, limit)
                )
                cur_limit = limit
                cur_usage = 0
            else:
                cur_limit = row["daily_limit"]
                cur_usage = row["current_usage"]

            if cur_usage + units > cur_limit:
                raise QuotaExceededError(
                    f"Quota exceeded for provider '{provider}': "
                    f"Usage={cur_usage}/{cur_limit}, Requested={units}. "
                    "Cannot reserve additional quota."
                )

            # Record reservation in ledger
            conn.execute(
                """
                INSERT INTO quota_ledger (transaction_id, provider, tenant_slug, action, units, status, created_at, updated_at, details_json)
                VALUES (?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?)
                """,
                (txn_id, provider, tenant_slug, action, units, now, now, json.dumps({"action": action}))
            )

            # Increment usage temporarily under RESERVED status
            conn.execute(
                "UPDATE quota_limits SET current_usage = current_usage + ? WHERE provider = ?",
                (units, provider)
            )

            conn.commit()
            return txn_id
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def commit_quota(self, transaction_id: str, details: Optional[Dict[str, Any]] = None) -> None:
        """Confirms successful execution and moves ledger status to COMMITTED."""
        now = datetime.now(timezone.utc).isoformat()
        conn = self._get_conn()
        try:
            with conn:
                conn.execute(
                    """
                    UPDATE quota_ledger
                    SET status = 'COMMITTED', updated_at = ?, details_json = ?
                    WHERE transaction_id = ? AND status = 'RESERVED'
                    """,
                    (now, json.dumps(details or {}), transaction_id)
                )
        finally:
            conn.close()

    def release_quota(self, transaction_id: str, reason: str = "") -> None:
        """Releases reserved units back to pool if operation failed safely before dispatch."""
        now = datetime.now(timezone.utc).isoformat()
        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("SELECT provider, units, status FROM quota_ledger WHERE transaction_id = ?", (transaction_id,))
            row = cur.fetchone()
            if row and row["status"] == "RESERVED":
                provider = row["provider"]
                units = row["units"]
                conn.execute(
                    "UPDATE quota_limits SET current_usage = MAX(0, current_usage - ?) WHERE provider = ?",
                    (units, provider)
                )
                conn.execute(
                    """
                    UPDATE quota_ledger
                    SET status = 'RELEASED', updated_at = ?, details_json = ?
                    WHERE transaction_id = ?
                    """,
                    (now, json.dumps({"release_reason": reason}), transaction_id)
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def mark_unknown(self, transaction_id: str, error_detail: str) -> None:
        """
        Marks transaction status as UNKNOWN when request was sent but response failed/timed out.
        DOES NOT release quota automatically to prevent over-consumption.
        """
        now = datetime.now(timezone.utc).isoformat()
        conn = self._get_conn()
        try:
            with conn:
                conn.execute(
                    """
                    UPDATE quota_ledger
                    SET status = 'UNKNOWN', updated_at = ?, details_json = ?
                    WHERE transaction_id = ?
                    """,
                    (now, json.dumps({"unknown_error": error_detail}), transaction_id)
                )
        finally:
            conn.close()

    def get_ledger_status(self, transaction_id: str) -> Optional[Dict[str, Any]]:
        conn = self._get_conn()
        try:
            cur = conn.execute("SELECT * FROM quota_ledger WHERE transaction_id = ?", (transaction_id,))
            row = cur.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def compute_cache_key(provider: str, operation: str, query: str, market: str = "IR", language: str = "fa", device: str = "desktop") -> str:
        """Generates normalized, provider-specific cache and idempotency key."""
        raw = f"{provider.lower()}:{operation.lower()}:{query.strip().lower()}:{market.lower()}:{language.lower()}:{device.lower()}"
        return f"cache_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"

    def reconcile_unknown(self, transaction_id: str, external_consumed: bool, notes: str = "") -> None:
        """
        Reconciles an UNKNOWN reservation after verifying external provider status.
        If external_consumed is True: moves status to COMMITTED.
        If external_consumed is False: moves status to RELEASED and refunds units.
        """
        now = datetime.now(timezone.utc).isoformat()
        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("SELECT provider, units, status FROM quota_ledger WHERE transaction_id = ?", (transaction_id,))
            row = cur.fetchone()
            if not row or row["status"] != "UNKNOWN":
                conn.commit()
                return

            provider = row["provider"]
            units = row["units"]

            if external_consumed:
                # Quota was actually consumed on external server
                conn.execute(
                    "UPDATE quota_ledger SET status = 'COMMITTED', updated_at = ?, details_json = ? WHERE transaction_id = ?",
                    (now, json.dumps({"reconciled": True, "notes": notes}), transaction_id)
                )
            else:
                # Provider was never hit or refunded units
                conn.execute(
                    "UPDATE quota_limits SET current_usage = MAX(0, current_usage - ?) WHERE provider = ?",
                    (units, provider)
                )
                conn.execute(
                    "UPDATE quota_ledger SET status = 'RELEASED', updated_at = ?, details_json = ? WHERE transaction_id = ?",
                    (now, json.dumps({"reconciled": True, "refunded": True, "notes": notes}), transaction_id)
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def expire_stale_reservations(self, max_age_seconds: int = 300) -> int:
        """
        Finds pending RESERVED records that were abandoned and releases or marks them UNKNOWN.
        """
        now = datetime.now(timezone.utc)
        threshold = (now - timedelta(seconds=max_age_seconds)).isoformat()
        expired_count = 0
        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "SELECT transaction_id, provider, units FROM quota_ledger WHERE status = 'RESERVED' AND created_at < ?",
                (threshold,)
            )
            rows = cur.fetchall()
            for r in rows:
                txn_id = r["transaction_id"]
                prov = r["provider"]
                units = r["units"]
                conn.execute("UPDATE quota_limits SET current_usage = MAX(0, current_usage - ?) WHERE provider = ?", (units, prov))
                conn.execute("UPDATE quota_ledger SET status = 'RELEASED', updated_at = ? WHERE transaction_id = ?", (now.isoformat(), txn_id))
                expired_count += 1
            conn.commit()
            return expired_count
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
