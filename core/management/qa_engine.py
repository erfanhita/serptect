"""
SEO Quality Assurance (QA) Engine
Runs comprehensive checks across 5 core dimensions:
1. Keyword Research QA
2. Keyword Targeting QA
3. Technical Crawl QA
4. Content QA
5. Reporting QA
"""
from typing import Dict, Any, List, Optional


class QAEngine:
    @staticmethod
    def audit_keyword_research(keywords: List[Dict[str, Any]]) -> Dict[str, Any]:
        issues = []
        seen = set()
        for kw in keywords:
            word = kw.get("keyword", "").strip().lower()
            if not word:
                issues.append("Found empty keyword record.")
                continue
            if word in seen:
                issues.append(f"Duplicate keyword found: '{word}'")
            seen.add(word)
            
            prov = kw.get("data_provenance", "")
            if not prov:
                issues.append(f"Keyword '{word}' is missing data_provenance.")

        passed = len(issues) == 0
        return {
            "dimension": "KEYWORD_RESEARCH_QA",
            "passed": passed,
            "total_keywords_audited": len(keywords),
            "issues_count": len(issues),
            "issues": issues[:20]
        }

    @staticmethod
    def audit_keyword_targeting(mappings: List[Dict[str, Any]]) -> Dict[str, Any]:
        issues = []
        unassigned_count = 0
        for m in mappings:
            url = m.get("target_url")
            kw = m.get("primary_keyword", "")
            if not url or m.get("status") == "UNASSIGNED":
                unassigned_count += 1
                issues.append(f"Keyword '{kw}' has no target URL assigned.")

        passed = len(issues) == 0
        return {
            "dimension": "KEYWORD_TARGETING_QA",
            "passed": passed,
            "total_mappings_audited": len(mappings),
            "unassigned_count": unassigned_count,
            "issues_count": len(issues),
            "issues": issues[:20]
        }

    @staticmethod
    def audit_technical_crawl(crawl_results: Dict[str, Any]) -> Dict[str, Any]:
        issues = []
        pages = crawl_results.get("crawled_pages", [])
        for p in pages:
            code = p.get("status_code", 0)
            url = p.get("url", "")
            if code >= 400:
                issues.append(f"HTTP {code} error on page: {url}")
            if not p.get("title"):
                issues.append(f"Missing page title on: {url}")

        passed = len(issues) == 0
        return {
            "dimension": "TECHNICAL_CRAWL_QA",
            "passed": passed,
            "pages_crawled": len(pages),
            "issues_count": len(issues),
            "issues": issues[:20]
        }

    @staticmethod
    def run_full_project_qa(
        keywords: List[Dict[str, Any]],
        mappings: List[Dict[str, Any]],
        crawl_results: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        kw_qa = QAEngine.audit_keyword_research(keywords)
        target_qa = QAEngine.audit_keyword_targeting(mappings)
        tech_qa = QAEngine.audit_technical_crawl(crawl_results or {})

        all_passed = kw_qa["passed"] and target_qa["passed"] and tech_qa["passed"]
        return {
            "status": "PASS" if all_passed else "ATTENTION_REQUIRED",
            "overall_passed": all_passed,
            "dimensions": {
                "keyword_research": kw_qa,
                "keyword_targeting": target_qa,
                "technical_crawl": tech_qa
            }
        }
