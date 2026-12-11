"""
SerpTect — Interactive HTML Dashboard Generator
Generates self-contained, interactive executive HTML deliverables.
Includes GEO Citability scoring, Schema audit, Technical findings,
Keyword clusters, PageRank link equity distribution, and Strict Data Provenance.
Works 100% offline without external CDN dependencies.
"""

from datetime import datetime, timezone
import html
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from core.intake.models import ProjectBrief


class HTMLDashboardGenerator:
    """Generates an executive-grade, standalone HTML SEO deliverable dashboard."""

    @staticmethod
    def generate_dashboard(
        brief: ProjectBrief,
        findings: List[Dict[str, Any]],
        clusters: List[Any],
        qa_summary: Dict[str, Any],
        output_path: Path,
        geo_analysis: Optional[Dict[str, Any]] = None,
        schema_audit: Optional[Dict[str, Any]] = None,
        llms_txt_status: Optional[Dict[str, Any]] = None,
        pagerank_summary: Optional[Dict[str, Any]] = None,
        cannibalization_hhi: Optional[Dict[str, Any]] = None,
    ) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        geo = geo_analysis or {}
        geo_score = geo.get("citability_score", 0)
        geo_grade = geo.get("citability_grade", "UNRATED")
        geo_recommendations = geo.get("recommendations", [])
        geo_breakdown = geo.get("breakdown", {})

        schema = schema_audit or {}
        json_ld_types = schema.get("json_ld_types", [])
        total_schemas = schema.get("total_schemas_found", 0)

        llms = llms_txt_status or {}
        llms_found = llms.get("exists", False)

        pr = pagerank_summary or {}
        top_hubs = pr.get("top_pages", [])
        orphan_pages = pr.get("orphan_pages", [])
        total_nodes = pr.get("total_pages_analyzed", 0)

        hhi_data = cannibalization_hhi or {}

        # Severity count
        sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for f in findings:
            sev = str(f.get("severity", "MEDIUM")).upper()
            sev_counts[sev] = sev_counts.get(sev, 0) + 1

        brand_name_fa = html.escape(brief.business_profile.brand_name_fa or "")
        brand_name_en = html.escape(brief.business_profile.brand_name_en or "")
        domain = html.escape(brief.business_profile.primary_domain or "")
        project_id = html.escape(brief.project_id or "")
        created_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        qa_status = html.escape(qa_summary.get("qa_status", "PASSED"))

        # Build findings rows HTML
        findings_rows = []
        for f in findings:
            f_id = html.escape(str(f.get("finding_id", "-")))
            f_url = html.escape(str(f.get("url", "-")))
            f_sev = html.escape(str(f.get("severity", "MEDIUM")).upper())
            f_cat = html.escape(str(f.get("category", "TECHNICAL")))
            f_issue = html.escape(str(f.get("issue_summary", "-")))
            f_prov = html.escape(str(f.get("data_provenance", "FIELD_OBSERVED")))
            f_remed = html.escape(str(f.get("remediation_recommendation", "-")))

            badge_color = {
                "CRITICAL": "bg-red-900 text-red-200 border-red-700",
                "HIGH": "bg-orange-900 text-orange-200 border-orange-700",
                "MEDIUM": "bg-yellow-900 text-yellow-200 border-yellow-700",
                "LOW": "bg-blue-900 text-blue-200 border-blue-700",
            }.get(f_sev, "bg-gray-800 text-gray-300 border-gray-700")

            findings_rows.append(f"""
                <tr class="finding-row border-b border-slate-800 hover:bg-slate-800/50 transition-colors" data-severity="{f_sev}">
                    <td class="px-4 py-3 font-mono text-xs text-indigo-400">{f_id}</td>
                    <td class="px-4 py-3"><span class="px-2 py-0.5 rounded text-xs font-bold border {badge_color}">{f_sev}</span></td>
                    <td class="px-4 py-3 text-xs font-mono text-slate-300 max-w-xs truncate" title="{f_url}">{f_url}</td>
                    <td class="px-4 py-3 text-xs text-slate-400">{f_cat}</td>
                    <td class="px-4 py-3 text-sm text-slate-200">{f_issue}</td>
                    <td class="px-4 py-3 text-xs font-mono text-emerald-400">{f_prov}</td>
                    <td class="px-4 py-3 text-xs text-slate-300">{f_remed}</td>
                </tr>
            """)
        findings_html = "\n".join(findings_rows)

        # Build cluster rows HTML
        cluster_rows = []
        for c in clusters:
            cid = html.escape(str(getattr(c, "cluster_id", c.get("cluster_id", "-") if isinstance(c, dict) else "-")))
            cname = html.escape(str(getattr(c, "cluster_name", c.get("cluster_name", "-") if isinstance(c, dict) else "-")))
            cintent = html.escape(str(getattr(c, "primary_intent", c.get("primary_intent", "INFORMATIONAL") if isinstance(c, dict) else "INFORMATIONAL")))
            cvol = getattr(c, "total_volume", c.get("total_volume", 0) if isinstance(c, dict) else 0) or 0
            ccpc = getattr(c, "avg_cpc", c.get("avg_cpc", 0.0) if isinstance(c, dict) else 0.0) or 0.0
            ccnt = getattr(c, "keyword_count", c.get("keyword_count", 0) if isinstance(c, dict) else 0) or 0
            cwarns = getattr(c, "cannibalization_warnings", c.get("cannibalization_warnings", []) if isinstance(c, dict) else [])

            intent_badge = {
                "TRANSACTIONAL": "bg-emerald-950 text-emerald-300 border-emerald-800",
                "COMMERCIAL": "bg-blue-950 text-blue-300 border-blue-800",
                "INFORMATIONAL": "bg-slate-800 text-slate-300 border-slate-700",
                "NAVIGATIONAL": "bg-purple-950 text-purple-300 border-purple-800",
            }.get(cintent.upper(), "bg-slate-800 text-slate-300")

            warn_html = f"<span class='text-amber-400 text-xs font-semibold'>{len(cwarns)} Cannibalization warning(s)</span>" if cwarns else "<span class='text-emerald-400 text-xs'>Verified</span>"

            cluster_rows.append(f"""
                <tr class="border-b border-slate-800 hover:bg-slate-800/50">
                    <td class="px-4 py-3 font-mono text-xs text-indigo-400">{cid}</td>
                    <td class="px-4 py-3 font-bold text-slate-100">{cname}</td>
                    <td class="px-4 py-3"><span class="px-2 py-0.5 rounded text-xs border {intent_badge}">{cintent}</span></td>
                    <td class="px-4 py-3 font-mono text-sm text-slate-200">{cvol:,}</td>
                    <td class="px-4 py-3 font-mono text-sm text-slate-300">${ccpc:.2f}</td>
                    <td class="px-4 py-3 font-mono text-sm text-slate-300">{ccnt}</td>
                    <td class="px-4 py-3">{warn_html}</td>
                </tr>
            """)
        clusters_html = "\n".join(cluster_rows)

        # Build PageRank Top Hubs
        pagerank_rows = []
        for idx, hub in enumerate(top_hubs[:8], start=1):
            h_url = html.escape(str(hub.get("url", "-")))
            h_score = hub.get("pagerank_score", 0.0)
            h_in = hub.get("inbound_links", 0)
            pagerank_rows.append(f"""
                <tr class="border-b border-slate-800 text-xs">
                    <td class="px-3 py-2 font-mono text-slate-400">#{idx}</td>
                    <td class="px-3 py-2 font-mono text-slate-200 max-w-sm truncate" title="{h_url}">{h_url}</td>
                    <td class="px-3 py-2 font-mono text-indigo-400">{h_score:.5f}</td>
                    <td class="px-3 py-2 font-mono text-slate-300">{h_in}</td>
                </tr>
            """)
        pagerank_html = "\n".join(pagerank_rows) or "<tr><td colspan='4' class='px-3 py-2 text-slate-500 text-center'>No PageRank analysis recorded.</td></tr>"

        # Build Orphan Pages HTML
        orphan_items = []
        for o in orphan_pages[:6]:
            orphan_items.append(f"<li class='font-mono text-xs text-amber-300 truncate py-1 border-b border-slate-800'>{html.escape(str(o))}</li>")
        orphan_html = "\n".join(orphan_items) or "<li class='text-xs text-emerald-400 py-1'>No orphan pages detected (healthy link distribution).</li>"

        # Recommendations list for GEO
        geo_recs_html = "\n".join([f"<li class='text-xs text-slate-300 mb-1 flex items-start gap-2'><span class='text-indigo-400 font-bold'>•</span> {html.escape(r)}</li>" for r in geo_recommendations]) or "<li class='text-xs text-slate-400'>Existing content structure and entity identity evaluated.</li>"

        # Full HTML Template
        html_content = f"""<!DOCTYPE html>
<html lang="en" dir="ltr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SerpTect — Technical & Growth Dashboard: {brand_name_fa}</title>
    <style>
        *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background-color: #0b1120;
            color: #f1f5f9;
            line-height: 1.5;
            padding: 24px;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; }}
        .card {{
            background-color: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);
        }}
        .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 24px; }}
        .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; }}
        .badge {{ display: inline-block; padding: 4px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; }}
        .badge-passed {{ background: #064e3b; color: #6ee7b7; border: 1px solid #059669; }}
        .badge-crit {{ background: #7f1d1d; color: #fca5a5; }}
        .badge-high {{ background: #7c2d12; color: #fdba74; }}
        .badge-med {{ background: #78350f; color: #fde68a; }}
        .badge-low {{ background: #1e3a8a; color: #93c5fd; }}
        table {{ width: 100%; border-collapse: collapse; text-align: right; }}
        th {{ background: #0f172a; color: #94a3b8; font-size: 12px; font-weight: 600; text-transform: uppercase; padding: 12px 16px; border-bottom: 1px solid #334155; }}
        td {{ padding: 12px 16px; border-bottom: 1px solid #1e293b; font-size: 13px; }}
        .filter-btn {{
            background: #0f172a;
            border: 1px solid #334155;
            color: #94a3b8;
            padding: 6px 14px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 12px;
            transition: all 0.15s ease;
        }}
        .filter-btn:hover, .filter-btn.active {{
            background: #3b82f6;
            color: #ffffff;
            border-color: #2563eb;
        }}
        .metric-val {{ font-size: 28px; font-weight: 700; color: #ffffff; margin-top: 4px; }}
        .metric-lbl {{ font-size: 12px; color: #94a3b8; font-weight: 500; }}
        .circle-progress {{
            width: 120px;
            height: 120px;
            border-radius: 50%;
            background: conic-gradient(#3b82f6 {geo_score * 3.6}deg, #334155 0deg);
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto;
        }}
        .circle-inner {{
            width: 96px;
            height: 96px;
            background: #1e293b;
            border-radius: 50%;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- Top Header Card -->
        <header class="card" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 16px;">
            <div>
                <div style="display: flex; align-items: center; gap: 12px;">
                    <h1 style="font-size: 24px; font-weight: 800; color: #ffffff;">{brand_name_fa}</h1>
                    <span style="color: #64748b; font-size: 18px;">({brand_name_en})</span>
                    <span class="badge badge-passed">QA: {qa_status}</span>
                </div>
                <div style="font-size: 13px; color: #94a3b8; margin-top: 6px; font-family: monospace;">
                    Domain: <strong style="color: #60a5fa;">{domain}</strong> | Project ID: {project_id} | Generated: {created_date}
                </div>
            </div>
            <div style="text-align: right; font-size: 12px; color: #64748b;">
                <div>SerpTect — v1.0 Production</div>
                <div style="color: #10b981; font-weight: 600;">Script-First & LLM-Second (ADR-002)</div>
            </div>
        </header>

        <!-- KPI Metrics Grid -->
        <div class="grid-4" style="margin-bottom: 24px;">
            <div class="card" style="margin-bottom: 0;">
                <div class="metric-lbl">Technical Audit Findings</div>
                <div class="metric-val">{len(findings)}</div>
                <div style="font-size: 11px; color: #ef4444; margin-top: 4px;">{sev_counts['CRITICAL']} Critical / {sev_counts['HIGH']} High</div>
            </div>
            <div class="card" style="margin-bottom: 0;">
                <div class="metric-lbl">Keyword Clusters</div>
                <div class="metric-val">{len(clusters)}</div>
                <div style="font-size: 11px; color: #3b82f6; margin-top: 4px;">Grouped by Search Intent</div>
            </div>
            <div class="card" style="margin-bottom: 0;">
                <div class="metric-lbl">AI Citability Score (GEO)</div>
                <div class="metric-val" style="color: #60a5fa;">{geo_score}<span style="font-size: 14px; color: #94a3b8;">/100</span></div>
                <div style="font-size: 11px; color: #10b981; margin-top: 4px;">Citability Tier: {geo_grade}</div>
            </div>
            <div class="card" style="margin-bottom: 0;">
                <div class="metric-lbl">Internal PageRank Nodes</div>
                <div class="metric-val">{total_nodes}</div>
                <div style="font-size: 11px; color: #f59e0b; margin-top: 4px;">{len(orphan_pages)} orphan page(s) detected</div>
            </div>
        </div>

        <!-- Middle Section: GEO citability & PageRank -->
        <div class="grid-2">
            <!-- GEO Citability & Schema Card -->
            <div class="card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
                    <h2 style="font-size: 18px; font-weight: 700;">AI Search Readiness (GEO & Schema)</h2>
                    <span class="badge" style="background: #1e3a8a; color: #93c5fd;">llms.txt: {'Found' if llms_found else 'Missing'}</span>
                </div>
                <div style="display: flex; align-items: center; gap: 24px; margin-bottom: 16px;">
                    <div class="circle-progress">
                        <div class="circle-inner">
                            <span style="font-size: 24px; font-weight: 800; color: #ffffff;">{geo_score}</span>
                            <span style="font-size: 10px; color: #94a3b8;">CITABILITY</span>
                        </div>
                    </div>
                    <div style="flex: 1; font-size: 13px;">
                        <div style="margin-bottom: 6px;"><strong>Structured Data (Schemas):</strong> {total_schemas} detected ({', '.join(json_ld_types) if json_ld_types else 'No standard JSON-LD found'})</div>
                        <div style="margin-bottom: 6px;"><strong>llms.txt Status:</strong> {'Verified and crawlable by AI models' if llms_found else 'Missing; creating an /llms.txt file is recommended for AI citation.'}</div>
                    </div>
                </div>
                <div style="border-top: 1px solid #334155; padding-top: 12px;">
                    <h3 style="font-size: 13px; font-weight: 600; color: #94a3b8; margin-bottom: 8px;">AI Citation Optimization Recommendations:</h3>
                    <ul>{geo_recs_html}</ul>
                </div>
            </div>

            <!-- PageRank & Internal Link Equity Card -->
            <div class="card">
                <h2 style="font-size: 18px; font-weight: 700; margin-bottom: 16px;">Internal Link Equity & PageRank Analysis</h2>
                <div style="margin-bottom: 16px; overflow-x: auto;">
                    <h3 style="font-size: 13px; font-weight: 600; color: #94a3b8; margin-bottom: 8px;">Top Internal Link Hubs:</h3>
                    <table>
                        <thead>
                            <tr>
                                <th>#</th>
                                <th>Page URL</th>
                                <th>PageRank Score</th>
                                <th>Inbound Links</th>
                            </tr>
                        </thead>
                        <tbody>{pagerank_html}</tbody>
                    </table>
                </div>
                <div style="border-top: 1px solid #334155; padding-top: 12px;">
                    <h3 style="font-size: 13px; font-weight: 600; color: #f59e0b; margin-bottom: 8px;">Orphan Pages (Zero Internal Inlinks):</h3>
                    <ul style="list-style: none;">{orphan_html}</ul>
                </div>
            </div>
        </div>

        <!-- Keyword Clusters Table -->
        <div class="card">
            <h2 style="font-size: 18px; font-weight: 700; margin-bottom: 16px;">Keyword Clusters & Search Demand Analysis</h2>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr>
                            <th>Cluster ID</th>
                            <th>Cluster Name (Primary Keyword)</th>
                            <th>Search Intent</th>
                            <th>Search Volume</th>
                            <th>Avg. CPC</th>
                            <th>Keyword Count</th>
                            <th>Cannibalization Status</th>
                        </tr>
                    </thead>
                    <tbody>{clusters_html}</tbody>
                </table>
            </div>
        </div>

        <!-- Technical Findings Table with interactive filter -->
        <div class="card">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 16px;">
                <h2 style="font-size: 18px; font-weight: 700;">Technical & Structural Audit Findings</h2>
                <div style="display: flex; gap: 8px;">
                    <button class="filter-btn active" onclick="filterFindings('ALL')">All ({len(findings)})</button>
                    <button class="filter-btn" onclick="filterFindings('CRITICAL')">Critical ({sev_counts['CRITICAL']})</button>
                    <button class="filter-btn" onclick="filterFindings('HIGH')">High ({sev_counts['HIGH']})</button>
                    <button class="filter-btn" onclick="filterFindings('MEDIUM')">Medium ({sev_counts['MEDIUM']})</button>
                    <button class="filter-btn" onclick="filterFindings('LOW')">Low ({sev_counts['LOW']})</button>
                </div>
            </div>
            <div style="overflow-x: auto;">
                <table id="findings-table">
                    <thead>
                        <tr>
                            <th>ID</th>
                            <th>Severity</th>
                            <th>URL</th>
                            <th>Category</th>
                            <th>Issue Summary</th>
                            <th>Provenance</th>
                            <th>Suggested Action</th>
                        </tr>
                    </thead>
                    <tbody>{findings_html}</tbody>
                </table>
            </div>
        </div>

        <!-- Strict Data Provenance Section -->
        <div class="card">
            <h2 style="font-size: 18px; font-weight: 700; margin-bottom: 12px;">Strict Data Provenance Ledger</h2>
            <p style="font-size: 13px; color: #94a3b8; margin-bottom: 16px;">
                Per SerpTect governance standards, all metrics, crawls, and projections carry explicit provenance tags to prevent fabricated claims:
            </p>
            <div class="grid-4">
                <div style="background: #0f172a; padding: 12px; border-radius: 8px; border-left: 3px solid #10b981;">
                    <div style="font-weight: 700; font-size: 13px; color: #10b981;">FIRST_PARTY_MEASURED</div>
                    <div style="font-size: 11px; color: #94a3b8; margin-top: 4px;">Direct un-approximated Google Search Console metrics and server access logs.</div>
                </div>
                <div style="background: #0f172a; padding: 12px; border-radius: 8px; border-left: 3px solid #3b82f6;">
                    <div style="font-weight: 700; font-size: 13px; color: #3b82f6;">FIELD_OBSERVED</div>
                    <div style="font-size: 11px; color: #94a3b8; margin-top: 4px;">Live HTTP responses, meta tags, and status codes observed by technical crawl.</div>
                </div>
                <div style="background: #0f172a; padding: 12px; border-radius: 8px; border-left: 3px solid #f59e0b;">
                    <div style="font-weight: 700; font-size: 13px; color: #f59e0b;">THIRD_PARTY_ESTIMATE</div>
                    <div style="font-size: 11px; color: #94a3b8; margin-top: 4px;">Estimated search volumes and CPC figures from external keyword providers.</div>
                </div>
                <div style="background: #0f172a; padding: 12px; border-radius: 8px; border-left: 3px solid #8b5cf6;">
                    <div style="font-weight: 700; font-size: 13px; color: #8b5cf6;">MODEL_HYPOTHESIS</div>
                    <div style="font-size: 11px; color: #94a3b8; margin-top: 4px;">Algorithmic hypotheses and strategic projections separated from measured data.</div>
                </div>
            </div>
        </div>

        <footer style="text-align: center; font-size: 12px; color: #64748b; padding: 16px 0;">
            Automatically generated by SerpTect • Script-First & Deterministic Governance
        </footer>
    </div>

    <script>
        function filterFindings(sev) {{
            const rows = document.querySelectorAll('.finding-row');
            const btns = document.querySelectorAll('.filter-btn');
            btns.forEach(b => b.classList.remove('active'));
            event.target.classList.add('active');

            rows.forEach(r => {{
                if (sev === 'ALL' || r.getAttribute('data-severity') === sev) {{
                    r.style.display = '';
                }} else {{
                    r.style.display = 'none';
                }}
            }});
        }}
    </script>
</body>
</html>
"""
        output_path.write_text(html_content, encoding="utf-8")
        return output_path
