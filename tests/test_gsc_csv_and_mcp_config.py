"""
Tests for Google Search Console CSV / ZIP import (`core.application.gsc_csv_importer`),
GSC import REST endpoints, CLI `mcp-config` / `skills` / `gsc` helpers, and custom skills.
"""

import base64
import io
import json
import zipfile

from fastapi.testclient import TestClient

from core.application.gsc_csv_importer import (
    GSCCSVImporter,
    parse_gsc_csv_text,
    parse_gsc_upload_bytes,
)
from core.cli import main
from core.web.app import app


def test_parse_gsc_csv_queries_and_persian_headers():
    csv_en = """Top queries,Clicks,Impressions,CTR,Position
technical seo checklist,120,2400,5%,4.2
llms txt generator,80,1000,8.0%,2.5
"""
    ds = parse_gsc_csv_text(csv_en, filename="Queries.csv")
    assert ds["dim_type"] == "queries"
    assert ds["row_count"] == 2
    assert ds["total_clicks"] == 200
    assert ds["total_impressions"] == 3400
    assert ds["avg_ctr"] == 5.88
    assert ds["data_provenance"] == "FIRST_PARTY_MEASURED"

    csv_fa = """کلمات کلیدی,کلیک,نمایش,نرخ کلیک,جایگاه
سئو تکنیکال,۴۰,۵۰۰,۸٪,۳.۱
"""
    ds_fa = parse_gsc_csv_text(csv_fa, filename="queries_fa.csv")
    assert ds_fa["dim_type"] == "queries"
    assert ds_fa["total_clicks"] == 40
    assert ds_fa["total_impressions"] == 500
    assert ds_fa["rows"][0]["ctr"] == 8.0


def test_parse_gsc_zip_bundle():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Queries.csv", "Top queries,Clicks,Impressions,CTR,Position\nseo tool,50,1000,5%,3.0\n")
        zf.writestr("Pages.csv", "Top pages,Clicks,Impressions,CTR,Position\nhttps://example.org/,50,1000,5%,3.0\n")
        zf.writestr("Filters.csv", "Filter,Value\nSearch type,Web\n")
    datasets = parse_gsc_upload_bytes(buf.getvalue(), filename="example.org-Performance.zip")
    types = {d["dim_type"] for d in datasets}
    assert types == {"queries", "pages"}


def test_gsc_csv_importer_isolated_tenant_roundtrip(tmp_path):
    importer = GSCCSVImporter(workspace_root=tmp_path)
    raw = b"Top queries,Clicks,Impressions,CTR,Position\npython crawler,90,900,10%,1.8\n"
    res = importer.import_bytes("acme_gsc_test", raw, filename="Queries.csv")
    assert res["status"] == "SUCCESS"
    assert res["imported_count"] == 1

    fetched = importer.get_imports("acme_gsc_test")
    assert fetched["status"] == "SUCCESS"
    assert fetched["active_dim_type"] == "queries"
    assert fetched["rows"][0]["dim_key"] == "python crawler"
    assert fetched["rows"][0]["clicks"] == 90

    empty_other = importer.get_imports("other_isolated_tenant")
    assert empty_other["status"] == "EMPTY"


def test_cli_mcp_config_and_skills_list(capsys, tmp_path):
    rc = main(["mcp-config", "--client", "json", "--workspace", str(tmp_path), "--skills-dir", str(tmp_path)])
    assert rc == 0
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert "serptect" in parsed["mcpServers"]
    assert parsed["mcpServers"]["serptect"]["env"]["SERPTECT_HOME"] == str(tmp_path.resolve())
    assert parsed["mcpServers"]["serptect"]["env"]["SERPTECT_GLOBAL_SKILLS_DIR"] == str(tmp_path.resolve())

    rc2 = main(["mcp-config", "--client", "claude-code", "--workspace", str(tmp_path)])
    assert rc2 == 0
    cc_out = capsys.readouterr().out
    assert "claude mcp add serptect" in cc_out

    rc3 = main(["skills", "list"])
    assert rc3 == 0
    sk_out = capsys.readouterr().out
    assert "Workspace skills" in sk_out


def test_gsc_import_api_validation():
    client = TestClient(app)
    bad = client.post("/api/v1/projects/invalid slug!/gsc/import-csv", json={"filename": "a.csv", "content_text": "x"})
    assert bad.status_code == 400
    missing = client.post("/api/v1/projects/sample_api_test/gsc/import-csv", json={"filename": "a.csv"})
    assert missing.status_code == 400
    bad_b64 = client.post(
        "/api/v1/projects/sample_api_test/gsc/import-csv",
        json={"filename": "a.csv", "content_base64": base64.b64encode(b"").decode()},
    )
    assert bad_b64.status_code == 400
