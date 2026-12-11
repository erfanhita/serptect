"""
SerpTect — Shared Crawler Security & Offline Validation Guards
Provides SSRF network isolation, IP/domain validation, and strictly offline JSON-LD validation.
"""

import ipaddress
import socket
from typing import Any, Dict, List, Optional, Tuple


class SecurityCrawlerError(Exception):
    """Raised when crawl target violates security or network isolation boundaries."""
    pass


class SSRFGuard:
    """
    Shared SSRF & network boundary protection for all SerpTect crawlers.
    Blocks private, loopback, link-local (cloud metadata), and reserved domains/IPs
    unless allow_localhost=True is explicitly requested (e.g., controlled local testing).
    """

    RESERVED_DOMAINS = {
        "example.com", "example.org", "example.net",
        "localhost", "local", "invalid", "test",
    }
    RESERVED_TLDS = {"example", "local", "invalid", "test", "localhost"}

    BLOCKED_IP_NETWORKS = [
        ipaddress.ip_network("0.0.0.0/8"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("169.254.0.0/16"),       # Link-local / Cloud metadata (169.254.169.254)
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
        ipaddress.ip_network("224.0.0.0/4"),         # Multicast
        ipaddress.ip_network("240.0.0.0/4"),         # Reserved
        ipaddress.ip_network("255.255.255.255/32"),
        ipaddress.ip_network("::/128"),
        ipaddress.ip_network("::1/128"),             # IPv6 Loopback
        ipaddress.ip_network("fc00::/7"),            # IPv6 Unique Local
        ipaddress.ip_network("fe80::/10"),           # IPv6 Link-local
    ]

    LOCALHOST_IPS = {
        ipaddress.ip_address("127.0.0.1"),
        ipaddress.ip_address("::1"),
    }

    _DNS_CACHE: Dict[str, str] = {}

    @classmethod
    def validate_domain_safety(cls, hostname: str, allow_localhost: bool = False) -> None:
        """Validates that target domain is not a reserved or internal hostname."""
        host = (hostname or "").strip().lower()
        if not host:
            raise SecurityCrawlerError("Empty hostname cannot be crawled.")

        if allow_localhost and host in ("127.0.0.1", "localhost", "::1"):
            return

        parts = host.split(".")
        tld = parts[-1] if parts else ""
        if tld in cls.RESERVED_TLDS or host in cls.RESERVED_DOMAINS:
            raise SecurityCrawlerError(
                f"Crawl target '{host}' is a reserved/demo domain. "
                "Live network crawling is disabled for non-public domains; use mock mode instead."
            )

        for reserved in cls.RESERVED_DOMAINS:
            if host == reserved or host.endswith("." + reserved):
                raise SecurityCrawlerError(
                    f"Crawl target '{host}' is a reserved/demo domain ({reserved}). "
                    "Live network crawling is disabled for non-public domains; use mock mode instead."
                )

        try:
            ip_obj = ipaddress.ip_address(host)
            cls.check_ip_safety(ip_obj, allow_localhost=allow_localhost)
        except ValueError:
            pass

    @classmethod
    def check_ip_safety(
        cls,
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
        allow_localhost: bool = False,
    ) -> None:
        """Ensures IP does not belong to loopback, private, or link-local ranges."""
        if allow_localhost and ip in cls.LOCALHOST_IPS:
            return
        for blocked in cls.BLOCKED_IP_NETWORKS:
            if ip in blocked:
                raise SecurityCrawlerError(
                    f"SSRF Protection: Access to IP address '{ip}' is strictly blocked "
                    f"(matches forbidden network {blocked})."
                )

    @classmethod
    def resolve_and_verify_ip(cls, hostname: str, allow_localhost: bool = False) -> str:
        """Resolves hostname and verifies that none of its addresses violate SSRF boundaries."""
        cache_key = f"{hostname}|local={allow_localhost}"
        if cache_key in cls._DNS_CACHE:
            cached = cls._DNS_CACHE[cache_key]
            if cached.startswith("ERROR:"):
                raise SecurityCrawlerError(cached[6:])
            return cached

        try:
            addr_info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        except socket.gaierror as e:
            err_msg = f"DNS resolution failure for '{hostname}': {str(e)}"
            cls._DNS_CACHE[cache_key] = f"ERROR:{err_msg}"
            raise SecurityCrawlerError(err_msg)

        verified_ips = []
        for _, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip_obj = ipaddress.ip_address(ip_str)
            cls.check_ip_safety(ip_obj, allow_localhost=allow_localhost)
            verified_ips.append(ip_str)

        if not verified_ips:
            err_msg = f"No valid IP addresses resolved for '{hostname}'."
            cls._DNS_CACHE[cache_key] = f"ERROR:{err_msg}"
            raise SecurityCrawlerError(err_msg)

        cls._DNS_CACHE[cache_key] = verified_ips[0]
        return verified_ips[0]


def _offline_jsonld_document_loader(url: str, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Strictly offline JSON-LD document loader for PyLD.
    Never performs any network request (prevents 1s-5s schema.org fetches per page).
    """
    return {
        "contextUrl": None,
        "documentUrl": url,
        "document": {"@context": {}},
    }


def validate_jsonld_offline(items: List[Any]) -> Tuple[bool, Optional[str]]:
    """
    Validates parsed JSON-LD payloads strictly offline without making HTTP requests.
    Checks structural validity (@context / @type / dict/list) and runs PyLD expansion
    with an offline no-op documentLoader.
    """
    if not items:
        return True, None

    if not isinstance(items, list):
        return False, "JSON-LD container must be a list."

    for idx, item in enumerate(items):
        if not isinstance(item, (dict, list)):
            return False, f"JSON-LD item #{idx} is not a JSON object or array."
        if isinstance(item, dict):
            if "@type" not in item and "@graph" not in item and "@context" not in item:
                return False, f"JSON-LD item #{idx} lacks '@type', '@graph', or '@context'."

    try:
        import pyld.jsonld as pyld_jsonld

        for item in items:
            pyld_jsonld.expand(item, options={"documentLoader": _offline_jsonld_document_loader})
    except ImportError:
        pass
    except Exception as exc:
        return False, str(exc)

    return True, None
