"""REST API tests for Article Audit, Non-Blog Commercial Separation, and Pruning."""

from fastapi.testclient import TestClient

from core.web.app import app

client = TestClient(app)
TENANT = "acme_coffee"


def test_article_audit_summary_endpoint():
    """Validates 3-scope audit summary breakdown."""
    res = client.get(f"/api/v1/projects/{TENANT}/article-audit/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["tenant_slug"] == TENANT
    assert data["total_urls"] == 10
    assert data["true_blog_count"] == 6
    assert data["total_articles"] == 6
    assert data["non_blog_commercial_count"] == 2
    assert data["non_article_technical_count"] == 2
    assert data["blog_keep_count"] == 4
    assert data["blog_merge_count"] == 0
    assert data["blog_remove_count"] == 1
    assert data["blog_protect_count"] == 1
    assert data["non_blog_reposition_count"] == 1
    assert data["non_blog_merge_count"] == 1
    assert data["remove_410_count"] == 1
    assert data["merge_301_count"] == 1
    assert data["cannibalization_split_count"] == 1
    assert data["technical_fix_count"] == 2
    assert data["data_provenance"] == "FIRST_PARTY_MEASURED"
    assert data["volume_data_provenance"] == "THIRD_PARTY_ESTIMATE"


def test_article_audit_items_filtering():
    """Validates TRUE_BLOG HTTP 200 purity, technical trap isolation, and scope filtering."""
    res_all = client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=ALL&action_filter=ALL&limit=100")
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert data_all["total_filtered"] == 10
    for item in data_all["items"]:
        assert str(item["proposed_target"]).strip() not in (
            "https://acme-coffee.example.com",
            "https://acme-coffee.example.com/",
        )

    res_blog = client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=TRUE_BLOG&limit=100")
    assert res_blog.status_code == 200
    data_blog = res_blog.json()
    assert data_blog["total_filtered"] == 6
    for it in data_blog["items"]:
        assert it["page_scope"] == "TRUE_BLOG"
        assert it["status_code"] == 200
        if it["action_key"] == "KEEP_OPTIMIZE":
            assert it["serp_evidence"]

    # Already-301 post must live in NON_ARTICLE_TECHNICAL, never TRUE_BLOG
    redir_blog = client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=TRUE_BLOG&search=old-redirected-post").json()
    assert redir_blog["total_filtered"] == 0
    redir_tech = client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=NON_ARTICLE_TECHNICAL&search=old-redirected-post").json()
    assert any(it["content_segment"] == "TECHNICAL_ALREADY_301_IN_SITEMAP" for it in redir_tech["items"])

    # Troubleshooting article preserves GSC impressions without forcing volume
    calib_res = client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=TRUE_BLOG&search=Barista Grinder").json()
    assert calib_res["total_filtered"] == 1
    assert calib_res["items"][0]["action_key"] == "KEEP_OPTIMIZE"
    assert calib_res["items"][0]["impressions"] > 500
    assert calib_res["items"][0]["search_volume"] is None

    assert client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=NON_BLOG_COMMERCIAL&limit=50").json()["total_filtered"] == 2
    assert client.get(f"/api/v1/projects/{TENANT}/article-audit/items?scope_filter=NON_ARTICLE_TECHNICAL&limit=50").json()["total_filtered"] == 2


def test_article_audit_export_files():
    """Validates CSV and Markdown export endpoints."""
    res_csv = client.get(f"/api/v1/projects/{TENANT}/article-audit/export-csv")
    assert res_csv.status_code == 200
    assert len(res_csv.content) > 200

    res_md = client.get(f"/api/v1/projects/{TENANT}/article-audit/report-md")
    assert res_md.status_code == 200
    assert "post-sitemap.xml" in res_md.text
    assert "TRUE_BLOG" in res_md.text
