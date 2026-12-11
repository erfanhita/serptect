"""
Tests for Execution Profiles and Request Router
"""
import pytest
from core.engine.execution_profiles import (
    ExecutionProfile,
    classify_request_profile,
    get_profile_constraints,
)
from core.repo_map import get_repo_summary


def test_classify_quick():
    assert classify_request_profile("وضعیت سیستم چطور است؟") == ExecutionProfile.QUICK
    assert classify_request_profile("status") == ExecutionProfile.QUICK
    assert classify_request_profile("health check") == ExecutionProfile.QUICK
    assert classify_request_profile("سهمیه ابزارها") == ExecutionProfile.QUICK


def test_classify_deep():
    assert classify_request_profile("اجرای کامل پایپ‌لاین سئو") == ExecutionProfile.DEEP
    assert classify_request_profile("full audit and end-to-end dag execution") == ExecutionProfile.DEEP
    assert classify_request_profile("تحقیق جامع کلمات کلیدی با کرال عمیق") == ExecutionProfile.DEEP


def test_classify_standard():
    assert classify_request_profile("برای این کلمه یک بریف محتوا بساز") == ExecutionProfile.STANDARD
    assert classify_request_profile("بررسی تگ‌های کنونیکال صفحه اصلی") == ExecutionProfile.STANDARD


def test_profile_constraints():
    quick_c = get_profile_constraints(ExecutionProfile.QUICK)
    assert quick_c["max_tool_calls"] == 1
    assert quick_c["allowed_latency_ms"] == 250
    assert quick_c["allow_browser_cdp"] is False

    deep_c = get_profile_constraints(ExecutionProfile.DEEP)
    assert deep_c["max_tool_calls"] == 15
    assert deep_c["allow_browser_cdp"] is True


def test_repo_map():
    summary = get_repo_summary()
    assert "core" in summary
    assert "tenants" in summary
    assert ".agents" in summary

