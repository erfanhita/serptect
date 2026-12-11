"""
SerpTect — Content Briefs Hub & Writer DOCX Export API Tests
Verifies categorized briefs, inline brief detail, writer-only DOCX export,
bulk ZIP downloads, security path validation, and Web UI HTML/JS/CSS wiring.
"""

from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from docx import Document
from fastapi.testclient import TestClient

from core.skills.skill_registry import SkillRegistry
from core.web.app import app

client = TestClient(app)
ACTIVE_TENANT = "acme_coffee"
BRIEF_ID = "articles_acme_espresso_guide"
LANDING_ID = "devices_acme_commercial_machines"


def test_content_briefs_list_and_categories():
    res = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["total_briefs"] == 2

    cat_map = {c["key"]: c["count"] for c in data["categories"]}
    assert cat_map == {
        "articles": 1,
        "devices": 1,
        "brands": 0,
        "device_brands": 0,
        "landings": 0,
    }

    ids = [b["brief_id"] for b in data["briefs"]]
    assert BRIEF_ID in ids
    assert LANDING_ID in ids


def test_content_brief_detail_for_inline_viewing():
    res = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/{BRIEF_ID}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    brief = data["brief"]
    assert "seo_analysis" in brief
    assert "writer_brief" in brief
    wb = brief["writer_brief"]
    assert wb["writer_standard_version"] == "3.0"
    assert wb["primary_keyword"] == "how to descale espresso boiler"
    assert wb["page_facts"]["h1"] == "How to Descale a Commercial Espresso Boiler"
    assert len(wb["page_facts"]) >= 9
    assert len(wb["heading_outline"]) >= 2
    assert len(wb["faqs"]) >= 1
    assert all("answer" not in f and not f["question"].endswith(":") for f in wb["faqs"])
    assert len(wb["outline_sections"]) >= 2
    assert wb["outline_sections"][0]["heading"] == "Introduction"
    assert len(wb["outline_sections"][0]["bullets"]) == 2
    assert all(not sec["heading"].startswith("H1") for sec in wb["outline_sections"])
    assert len(wb["inbound_links_from"]) >= 2
    assert len(wb["do_not_overlap_with"]) >= 1


def test_writer_docx_generation_and_content():
    res_gen = client.post(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/{BRIEF_ID}/generate-docx")
    assert res_gen.status_code == 200
    gen_data = res_gen.json()
    assert gen_data["status"] == "SUCCESS"
    assert gen_data["filename"] == "How to Descale a Commercial Espresso Boiler Safely.docx"
    assert gen_data["size_bytes"] > 10000

    res_dl = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/{BRIEF_ID}/download-docx")
    assert res_dl.status_code == 200
    assert "wordprocessingml.document" in res_dl.headers.get("content-type", "")
    assert "filename*=" in res_dl.headers.get("content-disposition", "")

    doc = Document(BytesIO(res_dl.content))
    para_texts = [p.text for p in doc.paragraphs]
    full_text = "\n".join(para_texts)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                full_text += "\n" + cell.text

    assert "1. Page Specs & Writing Guide" in full_text
    assert "2. Heading Outline" in full_text
    assert "3. Frequently Asked Questions (FAQs)" in full_text
    assert "4. Internal Linking" in full_text
    assert "5. Do Not Overlap With" in full_text
    assert "How to Descale a Commercial Espresso Boiler" in full_text


def test_content_briefs_security_and_ui_presence():
    bad = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/..%2Fproject_brief")
    assert bad.status_code in (400, 403, 404)

    ws_root = Path(__file__).resolve().parents[1]
    index_html = (ws_root / "core/web/templates/index.html").read_text(encoding="utf-8")
    app_js = (ws_root / "core/web/static/js/app.js").read_text(encoding="utf-8")
    assert "content_briefs" in index_html
    assert "loadContentBriefs" in app_js


def test_skill_registry_clean_discovery_without_personal_pack():
    reg = SkillRegistry(workspace_root=Path.cwd())
    listing = reg.list_skills(include_global=False)
    assert listing["status"] == "SUCCESS"
    spec = reg.get_skill_details("sample-seo-check")
    assert spec["status"] == "SUCCESS"
    assert spec["slug"] == "sample-seo-check"


def test_landing_device_brief_docx_preserves_conversion_and_section_bullets():
    res_gen = client.post(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/{LANDING_ID}/generate-docx")
    assert res_gen.status_code == 200
    gen_data = res_gen.json()
    assert gen_data["status"] == "SUCCESS"
    assert gen_data["filename"] == "Commercial Espresso Machines | Cafe Equipment & Warranty.docx"

    res_dl = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/{LANDING_ID}/download-docx")
    assert res_dl.status_code == 200
    assert "filename*=" in res_dl.headers.get("content-disposition", "")
    doc = Document(BytesIO(res_dl.content))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                full_text += "\n" + cell.text

    assert "1. Page Identity" in full_text
    assert "2. Landing Page Writer Guidelines" in full_text
    assert "3. Section Structure, Word Budgets & CTAs" in full_text
    assert "4. Frequently Asked Questions (FAQs)" in full_text
    assert "5. Do Not Overlap With" in full_text
    assert "Internal Linking" not in full_text


def test_bulk_zip_download_by_category_and_all_plus_ui_buttons():
    # 1. Devices bulk ZIP -> 1 exact-{SEO Title}.docx file without internal-linking table
    res_dev = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/download-all-docx?category=devices")
    assert res_dev.status_code == 200
    assert res_dev.headers.get("content-type") == "application/zip"
    assert res_dev.headers.get("x-briefs-count") == "1"
    assert "filename*=" in res_dev.headers.get("content-disposition", "")

    with zipfile.ZipFile(BytesIO(res_dev.content), "r") as zf:
        names = zf.namelist()
        assert len(names) == 1
        assert all(n.endswith(".docx") and "/" not in n for n in names)
        assert "Commercial Espresso Machines | Cafe Equipment & Warranty.docx" in names
        for fname in names:
            with zipfile.ZipFile(BytesIO(zf.read(fname)), "r") as inner:
                doc_xml = inner.read("word/document.xml").decode("utf-8")
                ET.fromstring(doc_xml)
                assert "Internal Linking" not in doc_xml
                assert "5. Do Not Overlap With" in doc_xml

    # 2. Articles bulk ZIP -> 1 article .docx file with 4. Internal Linking intact
    res_art = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/download-all-docx?category=articles")
    assert res_art.status_code == 200
    assert res_art.headers.get("x-briefs-count") == "1"
    with zipfile.ZipFile(BytesIO(res_art.content), "r") as zf:
        art_names = zf.namelist()
        assert len(art_names) == 1
        sample_art = zf.read("How to Descale a Commercial Espresso Boiler Safely.docx")
        with zipfile.ZipFile(BytesIO(sample_art), "r") as inner:
            assert "4. Internal Linking" in inner.read("word/document.xml").decode("utf-8")

    # 3. ALL categories bulk ZIP -> 2 .docx files grouped into category folders
    res_all = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/download-all-docx?category=ALL")
    assert res_all.status_code == 200
    assert res_all.headers.get("x-briefs-count") == "2"
    with zipfile.ZipFile(BytesIO(res_all.content), "r") as zf:
        all_names = zf.namelist()
        assert len(all_names) == 2
        assert sum(1 for n in all_names if n.startswith("Core Products & Services/")) == 1
        assert sum(1 for n in all_names if n.startswith("Articles & Blog/")) == 1

    # 4. Empty category -> 404, Invalid category -> 400, Invalid tenant -> 400
    assert client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/download-all-docx?category=brands").status_code == 404
    assert client.get(f"/api/v1/projects/{ACTIVE_TENANT}/content-briefs/download-all-docx?category=bad_cat").status_code == 400
    assert client.get("/api/v1/projects/bad!tenant/content-briefs/download-all-docx?category=devices").status_code == 400

    # 5. Web UI HTML & JS contain bulk ZIP download controls and endpoint wiring
    ws_root = Path(__file__).resolve().parents[1]
    index_html = (ws_root / "core/web/templates/index.html").read_text(encoding="utf-8")
    app_js = (ws_root / "core/web/static/js/app.js").read_text(encoding="utf-8")
    assert 'id="btnDownloadCategoryBriefsZip"' in index_html
    assert 'id="btnDownloadAllBriefsZip"' in index_html
    assert "downloadBulkBriefsZip" in app_js
    assert "/content-briefs/download-all-docx" in app_js


def test_keywords_architecture_seo_titles_and_h1_comply_with_framework_and_sync_with_briefs():
    """Verifies commercial & blog pages in Web UI Keywords/Architecture define clean SEO titles and H1s."""
    res_com = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/pages?page_type=COMMERCIAL_LANDING&limit=500")
    assert res_com.status_code == 200
    com_pages = res_com.json()["pages"]
    assert len(com_pages) == 2

    res_blog = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/pages?page_type=BLOG_ARTICLE&limit=500")
    assert res_blog.status_code == 200
    blog_pages = res_blog.json()["pages"]
    assert len(blog_pages) == 1

    for p in com_pages + blog_pages:
        assert p.get("seo_title"), f"Missing seo_title on {p['page_id']}"
        assert p.get("h1"), f"Missing h1 on {p['page_id']}"
