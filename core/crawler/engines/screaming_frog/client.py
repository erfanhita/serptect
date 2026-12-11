"""
SerpTect — Screaming Frog Streamable HTTP MCP Client
Connects directly to the built-in Screaming Frog SEO Spider MCP server over Streamable HTTP (JSON-RPC 2.0).
Provides dynamic tool discovery, session management, and robust SSE parsing.
"""

import json
import logging
import threading
import urllib.error
import urllib.request
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


class ScreamingFrogMcpError(Exception):
    """Raised when Screaming Frog MCP communication fails."""
    pass


class ScreamingFrogMcpClient:
    """
    Direct client for Screaming Frog SEO Spider built-in MCP server.
    Implements MCP Streamable HTTP transport (2024-11-05 spec) with session tracking.
    """

    DEFAULT_MCP_URL = "http://127.0.0.1:11435/mcp"
    CLIENT_NAME = "serptect"
    CLIENT_VERSION = "2.0.0"

    def __init__(self, mcp_url: str = DEFAULT_MCP_URL, timeout_sec: float = 15.0):
        self.mcp_url = mcp_url.rstrip("/")
        self.timeout_sec = timeout_sec
        self.session_id: Optional[str] = None
        self._server_info: Dict[str, Any] = {}
        self._discovered_tools: Dict[str, Dict[str, Any]] = {}
        self._request_counter = 0
        self._lock = threading.Lock()

    def _next_request_id(self) -> int:
        with self._lock:
            self._request_counter += 1
            return self._request_counter

    def _parse_response_body(self, raw_text: str, content_type: str = "") -> Optional[Dict[str, Any]]:
        """
        Parses either direct application/json response or text/event-stream SSE messages.
        """
        if not raw_text or not raw_text.strip():
            return None

        # Check if SSE (Server-Sent Events)
        if "text/event-stream" in (content_type or "") or raw_text.startswith("id:") or "data:" in raw_text:
            events = []
            current_data = []
            for line in raw_text.splitlines():
                line_str = line.strip()
                if line_str.startswith("data:"):
                    current_data.append(line_str[5:].strip())
                elif not line_str and current_data:
                    joined = "\n".join(current_data)
                    try:
                        events.append(json.loads(joined))
                    except Exception:
                        pass
                    current_data = []
            if current_data:
                joined = "\n".join(current_data)
                try:
                    events.append(json.loads(joined))
                except Exception:
                    pass
            if events:
                return events[-1]

        # Standard JSON fallback
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError as err:
            logger.warning("Failed to decode JSON from MCP response: %s (preview: %s)", err, raw_text[:200])
            raise ScreamingFrogMcpError(f"Invalid JSON received from MCP: {err}")

    def send_rpc(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        is_notification: bool = False,
        timeout: Optional[float] = None
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """
        Sends a single JSON-RPC 2.0 message over Streamable HTTP and returns parsed payload + session ID.
        """
        req_id = self._next_request_id() if not is_notification else None
        payload_dict: Dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method
        }
        if req_id is not None:
            payload_dict["id"] = req_id
        if params is not None:
            payload_dict["params"] = params

        data_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": f"{self.CLIENT_NAME}/{self.CLIENT_VERSION}"
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id

        req = urllib.request.Request(self.mcp_url, data=data_bytes, headers=headers)
        call_timeout = timeout or self.timeout_sec

        try:
            with urllib.request.urlopen(req, timeout=call_timeout) as resp:
                resp_session = resp.headers.get("Mcp-Session-Id") or self.session_id
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read().decode("utf-8", errors="replace")

                if resp_session:
                    self.session_id = resp_session

                parsed = self._parse_response_body(raw, content_type)
                return parsed, resp_session
        except urllib.error.HTTPError as http_err:
            body = http_err.read().decode("utf-8", errors="replace")
            # If session was invalid, reset session_id
            if http_err.code in (400, 404) and "session" in body.lower():
                self.session_id = None
            raise ScreamingFrogMcpError(f"HTTP {http_err.code} from Screaming Frog MCP: {body}")
        except urllib.error.URLError as url_err:
            raise ScreamingFrogMcpError(f"Cannot connect to Screaming Frog MCP at {self.mcp_url}: {url_err}")
        except Exception as exc:
            raise ScreamingFrogMcpError(f"Unexpected error communicating with Screaming Frog MCP: {exc}")

    def initialize(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Establishes an MCP session with Screaming Frog and caches server info.
        """
        if self.session_id and not force_refresh:
            return self._server_info

        init_params = {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {
                "name": self.CLIENT_NAME,
                "version": self.CLIENT_VERSION
            }
        }
        res, session_id = self.send_rpc("initialize", init_params)
        if not res or "result" not in res:
            err_msg = res.get("error", {}).get("message") if res else "No response"
            raise ScreamingFrogMcpError(f"Initialization failed: {err_msg}")

        self.session_id = session_id
        self._server_info = res.get("result", {}).get("serverInfo", {})

        # Send notifications/initialized as required by MCP spec
        try:
            self.send_rpc("notifications/initialized", {}, is_notification=True)
        except Exception as notif_err:
            logger.debug("notifications/initialized notice: %s", notif_err)

        return self._server_info

    def list_tools(self, force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
        """
        Discovers all available tools exposed dynamically by Screaming Frog.
        """
        if self._discovered_tools and not force_refresh:
            return self._discovered_tools

        self.initialize()
        res, _ = self.send_rpc("tools/list", {})
        if not res or "result" not in res:
            raise ScreamingFrogMcpError("Failed to list tools from Screaming Frog MCP")

        tools_list = res.get("result", {}).get("tools", [])
        self._discovered_tools = {t["name"]: t for t in tools_list if "name" in t}
        return self._discovered_tools

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Any:
        """
        Calls a specific tool on Screaming Frog MCP server.
        Handles re-initialization if session expired.
        """
        if not self.session_id:
            self.initialize()

        params = {
            "name": name,
            "arguments": arguments or {}
        }

        try:
            res, _ = self.send_rpc("tools/call", params, timeout=timeout)
        except ScreamingFrogMcpError as err:
            # If session died, try re-initializing once
            if "session" in str(err).lower():
                self.initialize(force_refresh=True)
                res, _ = self.send_rpc("tools/call", params, timeout=timeout)
            else:
                raise

        if not res:
            raise ScreamingFrogMcpError(f"No response from tool '{name}'")

        if "error" in res:
            err_obj = res["error"]
            raise ScreamingFrogMcpError(f"Tool '{name}' error: {err_obj.get('message', err_obj)}")

        result_payload = res.get("result", {})
        if result_payload.get("isError"):
            content = result_payload.get("content", [{}])
            err_text = content[0].get("text", "Unknown tool error") if content else "Tool error"
            raise ScreamingFrogMcpError(f"Tool '{name}' returned error: {err_text}")

        # Extract content text if available
        content = result_payload.get("content", [])
        if len(content) == 1 and content[0].get("type") == "text":
            return content[0].get("text")
        return result_payload

    def check_health(self) -> Dict[str, Any]:
        """
        Returns full health status of Screaming Frog MCP server.
        """
        try:
            server_info = self.initialize()
            tools = self.list_tools()
            progress = self.get_crawl_progress()
            allowed_dir = self.get_allowed_base_dir()

            return {
                "status": "OPERATIONAL",
                "connected": True,
                "server_name": server_info.get("name", "seospider-mcp-server"),
                "server_version": server_info.get("version", "1.0.0"),
                "mcp_url": self.mcp_url,
                "session_id": self.session_id,
                "tools_count": len(tools),
                "allowed_base_dir": allowed_dir,
                "active_crawl": progress.get("active", 0) > 0,
                "crawl_progress": progress,
                "tools": list(tools.keys())
            }
        except Exception as e:
            logger.info("Screaming Frog MCP health check failed: %s", e)
            return {
                "status": "OFFLINE",
                "connected": False,
                "server_name": "seospider-mcp-server",
                "mcp_url": self.mcp_url,
                "error": str(e),
                "tools_count": 0,
                "tools": []
            }

    # High-level Screaming Frog API Methods

    def get_allowed_base_dir(self) -> Optional[str]:
        """Returns the allowed directory for reading/writing exports."""
        try:
            res = self.call_tool("sf_list_allowed_base_directory")
            if isinstance(res, str):
                return res.strip()
            if isinstance(res, dict):
                content = res.get("content", [{}])
                return content[0].get("text", "").strip() if content else None
            return None
        except Exception:
            return None

    def start_crawl(
        self,
        crawl_url: str,
        crawl_name: Optional[str] = None,
        config_path: Optional[str] = None,
        project_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Starts a crawl in Screaming Frog SEO Spider."""
        args: Dict[str, Any] = {"crawl_url": crawl_url}
        if crawl_name:
            args["crawl_name"] = crawl_name
        if config_path:
            args["config_path"] = config_path
        if project_name:
            args["project_name"] = project_name

        res = self.call_tool("sf_crawl", args)
        return {"status": "STARTED", "crawl_url": crawl_url, "details": res}

    def get_crawl_progress(self) -> Dict[str, Any]:
        """
        Returns crawl progress:
        {'active': int, 'completed': int, 'percentComplete': int, 'waiting': int}
        """
        try:
            res = self.call_tool("sf_crawl_progress")
            if isinstance(res, str):
                return json.loads(res)
            if isinstance(res, dict) and "content" in res:
                text = res["content"][0].get("text", "{}")
                return json.loads(text)
            return {"active": 0, "completed": 0, "percentComplete": 0, "waiting": 0}
        except Exception as err:
            logger.debug("Failed to get crawl progress: %s", err)
            return {"active": 0, "completed": 0, "percentComplete": 0, "waiting": 0, "error": str(err)}

    def pause_crawl(self) -> Any:
        return self.call_tool("sf_pause_crawl")

    def resume_crawl(self) -> Any:
        return self.call_tool("sf_resume_crawl")

    def clear_crawl(self) -> Any:
        return self.call_tool("sf_clear_crawl")

    def list_crawls(self, limit: int = 10) -> List[Dict[str, Any]]:
        try:
            res = self.call_tool("sf_list_crawls", {"limit": limit})
            if isinstance(res, str):
                return json.loads(res)
            return []
        except Exception:
            return []

    def export_seo_element_urls(
        self,
        seo_element_name: str = "Internal",
        filter_name: str = "All",
        data_fields: Optional[List[str]] = None,
        max_rows: Optional[int] = None,
        file_path: Optional[str] = None,
        timeout: float = 60.0
    ) -> Union[str, List[Dict[str, Any]]]:
        """
        Exports URLs and on-page SEO signals for a specific element in NDJSON format.
        If file_path is None, returns parsed records (or raw NDJSON string).
        """
        args: Dict[str, Any] = {
            "seo_element_name": seo_element_name,
            "filter_name": filter_name
        }
        if data_fields:
            args["data_fields"] = data_fields
        if max_rows is not None:
            args["max_rows"] = max_rows
        if file_path:
            args["file_path"] = file_path

        res = self.call_tool("sf_export_seo_element_urls", args, timeout=timeout)
        if isinstance(res, str):
            # Parse NDJSON lines into list of dictionaries
            records = []
            for line in res.splitlines():
                line_str = line.strip()
                if line_str:
                    try:
                        records.append(json.loads(line_str))
                    except Exception:
                        pass
            return records
        return res

    def generate_report(
        self,
        category: str = "Issues Overview",
        export_type: str = "CSV",
        file_path: Optional[str] = None,
        timeout: float = 60.0
    ) -> str:
        """
        Generates a standard Screaming Frog report (e.g. Issues Overview, Redirect Chains).
        """
        args: Dict[str, Any] = {
            "category": category,
            "export_type": export_type.upper()
        }
        if file_path:
            args["file_path"] = file_path

        res = self.call_tool("sf_generate_report", args, timeout=timeout)
        return str(res) if res is not None else ""

