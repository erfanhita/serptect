"""
SerpTect — Sitemap XML Parser
Extracts URLs and metadata from XML sitemaps and sitemap indexes.
"""

import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional


class SitemapParser:
    """Parses standard XML sitemaps and sitemap index files."""

    @staticmethod
    def parse_xml_content(xml_text: str) -> List[Dict[str, Any]]:
        """
        Parses XML string and returns list of URL entries.
        Supports both urlset (<url>) and sitemapindex (<sitemap>).
        """
        results: List[Dict[str, Any]] = []
        if not xml_text or not xml_text.strip():
            return results

        try:
            root = ET.fromstring(xml_text.strip())
        except ET.ParseError as e:
            raise ValueError(f"Failed to parse sitemap XML: {e}")

        # Strip namespace if present
        def get_tag_name(elem):
            tag = elem.tag
            return tag.split("}")[-1] if "}" in tag else tag

        tag_name = get_tag_name(root)

        if tag_name == "urlset":
            for url_elem in root:
                if get_tag_name(url_elem) == "url":
                    entry = {}
                    for child in url_elem:
                        child_name = get_tag_name(child)
                        entry[child_name] = child.text.strip() if child.text else ""
                    if "loc" in entry and entry["loc"]:
                        results.append(entry)

        elif tag_name == "sitemapindex":
            for sm_elem in root:
                if get_tag_name(sm_elem) == "sitemap":
                    entry = {"is_sitemap_index": True}
                    for child in sm_elem:
                        child_name = get_tag_name(child)
                        entry[child_name] = child.text.strip() if child.text else ""
                    if "loc" in entry and entry["loc"]:
                        results.append(entry)

        return results

    @classmethod
    def parse_file(cls, file_path: str) -> List[Dict[str, Any]]:
        with open(file_path, "r", encoding="utf-8") as f:
            return cls.parse_xml_content(f.read())

