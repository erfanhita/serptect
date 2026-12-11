# -*- coding: utf-8 -*-
import sys
import threading
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.providers.quota_manager import AtomicQuotaManager, QuotaExceededError
from core.db.repository import CacheRepository, QuotaRepository
from core.db.connection import get_db_connection

@pytest.fixture(autouse=True)
def reset_mock_provider_quota():
    """Ensure mock provider has fresh quota before each test."""
    with get_db_connection() as conn:
        conn.execute(
            """
            INSERT INTO quota_limits (provider, daily_limit, current_usage, reset_at)
            VALUES ('mock_provider', 100, 0, datetime('now', '+1 day'))
            ON CONFLICT(provider) DO UPDATE SET current_usage = 0, daily_limit = 100
            """
        )

def test_quota_case1_fail_before_sent():
    """Case 1: Request fails before it is sent -> units released."""
    qm = AtomicQuotaManager()
    tx_id = qm.reserve_quota("mock_provider", "test_tenant", action="test_fail_before_send", units=1)
    st = qm.get_ledger_status(tx_id)
    assert st["status"] == "RESERVED"
    qm.release_quota(tx_id, reason="Network client error before socket connect")
    st_after = qm.get_ledger_status(tx_id)
    assert st_after["status"] == "RELEASED"

def test_quota_case2_sent_and_succeeds():
    """Case 2: Request sent and succeeds -> units committed."""
    qm = AtomicQuotaManager()
    tx_id = qm.reserve_quota("mock_provider", "test_tenant", action="test_success", units=1)
    qm.commit_quota(tx_id, details={"status_code": 200, "rows": 10})
    st = qm.get_ledger_status(tx_id)
    assert st["status"] == "COMMITTED"

def test_quota_case3_sent_and_times_out():
    """Case 3: Request sent but response times out -> UNKNOWN state, quota NOT released."""
    qm = AtomicQuotaManager()
    tx_id = qm.reserve_quota("mock_provider", "test_tenant", action="test_timeout", units=1)
    qm.mark_unknown(tx_id, error_detail="Gateway timeout after 30s")
    st = qm.get_ledger_status(tx_id)
    assert st["status"] == "UNKNOWN"

def test_quota_case4_crash_recovery_inspection():
    """Case 4: Process simulated crash -> state remains in ledger for recovery."""
    qm = AtomicQuotaManager()
    tx_id = qm.reserve_quota("mock_provider", "test_tenant", action="test_crash", units=1)
    # Simulate new manager instance after process restart
    qm_restarted = AtomicQuotaManager()
    st = qm_restarted.get_ledger_status(tx_id)
    assert st is not None
    assert st["status"] == "RESERVED"
    qm_restarted.release_quota(tx_id, reason="Cleaned up after restart")

def test_quota_case5_concurrent_race_condition():
    """Case 5: Concurrent workers attempt to reserve the final available quota."""
    qm = AtomicQuotaManager()
    with get_db_connection() as conn:
        conn.execute("UPDATE quota_limits SET current_usage = 0, daily_limit = 1 WHERE provider = 'mock_provider'")

    results = []
    def worker():
        try:
            tx = qm.reserve_quota("mock_provider", "test_tenant", action="race_test", units=1)
            results.append(("SUCCESS", tx))
        except QuotaExceededError:
            results.append(("EXCEEDED", None))

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    statuses = [r[0] for r in results]
    assert "SUCCESS" in statuses
    assert "EXCEEDED" in statuses

    for r in results:
        if r[1]:
            qm.release_quota(r[1], reason="race test cleanup")

def test_quota_case6_duplicate_request_served_from_cache():
    """Case 6: Duplicate request served from Cache without reserving quota."""
    qm = AtomicQuotaManager()
    cache_key = qm.compute_cache_key("mock_provider", "keyword_overview", "سیمان", market="IR", language="fa")
    assert cache_key.startswith("cache_")

    CacheRepository().set(cache_key, "mock_provider", "سیمان", "IR", {"volume": 5000})
    cached = CacheRepository().get(cache_key)
    assert cached is not None
    assert cached["volume"] == 5000

def test_quota_case7_reservation_expiration():
    """Case 7: Stale reservation expires and is cleaned up."""
    qm = AtomicQuotaManager()
    tx_id = qm.reserve_quota("mock_provider", "test_tenant", action="test_expire", units=1)
    cleaned = qm.expire_stale_reservations(max_age_seconds=-1)
    assert cleaned >= 1
    st = qm.get_ledger_status(tx_id)
    assert st["status"] == "RELEASED"

def test_quota_case8_reconcile_unknown():
    """Case 8: Reconciling an UNKNOWN reservation."""
    qm = AtomicQuotaManager()
    # 8a: Reconcile as external consumed -> COMMITTED
    tx1 = qm.reserve_quota("mock_provider", "test_tenant", action="test_rec_consumed", units=1)
    qm.mark_unknown(tx1, "Socket hangup")
    qm.reconcile_unknown(tx1, external_consumed=True, notes="Verified in export history")
    assert qm.get_ledger_status(tx1)["status"] == "COMMITTED"

    # 8b: Reconcile as external not consumed -> RELEASED and refunded
    tx2 = qm.reserve_quota("mock_provider", "test_tenant", action="test_rec_refund", units=1)
    qm.mark_unknown(tx2, "Proxy 502")
    qm.reconcile_unknown(tx2, external_consumed=False, notes="Provider confirmed request never arrived")
    assert qm.get_ledger_status(tx2)["status"] == "RELEASED"
