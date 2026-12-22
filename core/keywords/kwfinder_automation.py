# -*- coding: utf-8 -*-
"""
SerpTect — KWFinder Bulk Import Automation Engine
Provides automated, quota-preserving list research via KWFinder / Mangools over Chrome CDP (Port 9222).

Architecture:
1. Optionally connects to a user-owned Chromium instance via Chrome DevTools Protocol (port 9222).
2. Navigates to KWFinder Import page (https://app.mangools.com/kwfinder/import).
3. Injects up to 700 candidate keywords per import using synthetic React event dispatching on react-tagsinput.
4. Executes bulk processing with 1 single query consumption from the user's account quota.
5. Selects all rows via master checkbox and triggers 'Export to CSV'.
6. Harvests full 12-month search volume, KD, CPC, PPC, and historical monthly trends.
"""

import socket
import base64
import os
import json
import urllib.request
import sys
import time
import shutil
import glob
from pathlib import Path
from typing import List, Dict, Any, Optional

class KWFinderBulkImporter:
    """Automates KWFinder bulk list import and CSV export via Chrome DevTools Protocol."""

    def __init__(self, cdp_port: int = 9222):
        self.cdp_port = cdp_port
        self.base_cdp_url = f"http://127.0.0.1:{cdp_port}"

    def _get_tabs(self) -> List[Dict[str, Any]]:
        req = urllib.request.Request(f"{self.base_cdp_url}/json/list")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def _get_target_tab(self, url_keyword: str) -> Optional[Dict[str, Any]]:
        tabs = self._get_tabs()
        return next((t for t in tabs if url_keyword.lower() in t.get('url', '').lower()), None)

    def _cdp_eval(self, tab_url_keyword: str, js_expr: str, timeout: int = 15) -> Any:
        tab = self._get_target_tab(tab_url_keyword)
        if not tab:
            raise RuntimeError(f"Tab matching '{tab_url_keyword}' not found in Chrome CDP.")
        
        ws_url = tab['webSocketDebuggerUrl']
        host_port = ws_url.split('/')[2]
        path = '/' + '/'.join(ws_url.split('/')[3:])
        host, port = host_port.split(':')
        port = int(port)

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, port))
        
        key = base64.b64encode(os.urandom(16)).decode('utf-8')
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        s.sendall(req.encode('utf-8'))
        s.recv(4096)

        def send_cdp(cmd_id, method, params=None):
            msg = json.dumps({"id": cmd_id, "method": method, "params": params or {}})
            payload = msg.encode('utf-8')
            length = len(payload)
            header = bytearray([0x81])
            if length <= 125:
                header.append(0x80 | length)
            elif length <= 65535:
                header.append(0x80 | 126)
                header.extend(length.to_bytes(2, 'big'))
            else:
                header.append(0x80 | 127)
                header.extend(length.to_bytes(8, 'big'))
            mask = os.urandom(4)
            header.extend(mask)
            masked_payload = bytearray(b ^ mask[i % 4] for i, b in enumerate(payload))
            s.sendall(header + masked_payload)

        def recv_cdp():
            data = s.recv(65536)
            if not data: return None
            length = data[1] & 0x7f
            idx = 2
            if length == 126:
                length = int.from_bytes(data[2:4], 'big')
                idx = 4
            elif length == 127:
                length = int.from_bytes(data[2:10], 'big')
                idx = 10
            payload = data[idx:idx+length]
            return json.loads(payload.decode('utf-8', errors='ignore'))

        send_cdp(1, "Runtime.evaluate", {"expression": js_expr, "returnByValue": True})
        res = recv_cdp()
        s.close()
        
        if res and 'result' in res and 'result' in res['result']:
            return res['result']['result'].get('value', res)
        return res

    def import_and_export(
        self,
        keywords: List[str],
        output_csv_path: Path,
        batch_size: int = 50,
        max_limit: int = 700
    ) -> Path:
        """
        Executes end-to-end list import in KWFinder and saves the exported CSV.
        """
        output_csv_path = Path(output_csv_path)
        output_csv_path.parent.mkdir(parents=True, exist_ok=True)

        if len(keywords) > max_limit:
            keywords = keywords[:max_limit]

        # 1. Ensure navigation to Import page
        self._cdp_eval("mangools.com", """
        (() => {
            if (!window.location.href.includes('/kwfinder/import')) {
                window.location.href = "https://app.mangools.com/kwfinder/import";
            }
            return { navigating: true };
        })()
        """)
        time.sleep(4)

        # 2. Clear existing keywords
        self._cdp_eval("app.mangools.com/kwfinder/import", """
        (() => {
            const clearBtn = document.querySelector('.kw-import-clear-kws');
            if (clearBtn) clearBtn.click();
            return { cleared: !!clearBtn };
        })()
        """)
        time.sleep(1)

        # 3. Populate keywords via React TagsInput
        total_batches = (len(keywords) + batch_size - 1) // batch_size
        for b_idx in range(total_batches):
            batch = keywords[b_idx*batch_size : (b_idx+1)*batch_size]
            js = f"""
            (() => {{
                const items = {json.dumps(batch, ensure_ascii=False)};
                const input = document.querySelector('.react-tagsinput-input');
                if (!input) return {{ error: "No input" }};
                const nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                for (const item of items) {{
                    nativeSetter.call(input, item);
                    input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    input.dispatchEvent(new KeyboardEvent('keydown', {{ key: 'Enter', keyCode: 13, which: 13, bubbles: true }}));
                }}
                return {{ tagCount: document.querySelectorAll('.react-tagsinput-tag').length }};
            }})()
            """
            self._cdp_eval("app.mangools.com/kwfinder/import", js)
            time.sleep(0.3)

        # 4. Click 'Process keywords'
        process_res = self._cdp_eval("app.mangools.com/kwfinder/import", """
        (() => {
            const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Process keywords'));
            if (!btn) return { error: "Process button not found" };
            btn.click();
            return { clicked: true };
        })()
        """)
        time.sleep(5)

        # 5. Wait for dashboard results table
        for _ in range(15):
            status = self._cdp_eval("app.mangools.com", """
            (() => {
                const masterCb = document.querySelector('.mg-results-th-inner input[type="checkbox"]');
                return { ready: !!masterCb, url: window.location.href };
            })()
            """)
            if status and status.get('ready'):
                break
            time.sleep(2)

        # 6. Select all keywords and trigger CSV export
        export_res = self._cdp_eval("app.mangools.com/kwfinder/dashboard", """
        (() => {
            const masterCb = document.querySelector('.mg-results-th-inner input[type="checkbox"]');
            if (masterCb && !masterCb.checked) masterCb.click();
            
            const exp = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Export');
            if (exp) exp.click();

            const csvBtn = Array.from(document.querySelectorAll('.uk-dropdown button, aside button')).find(b => b.innerText.includes('Export to CSV'));
            if (csvBtn) {
                csvBtn.click();
                return { exported: true };
            }
            return { error: "CSV button not found" };
        })()
        """)

        # 7. Locate downloaded CSV file in user Downloads
        time.sleep(3)
        downloads_dir = Path.home() / "Downloads"
        candidates = sorted(downloads_dir.glob("kwfinder*.csv"), key=os.path.getmtime, reverse=True)
        if not candidates and Path("tmp").exists():
            # Check workspace tmp directory as fallback
            candidates = sorted(Path("tmp").glob("kwfinder*.csv"), key=os.path.getmtime, reverse=True)

        if not candidates:
            raise RuntimeError("Downloaded KWFinder CSV was not found in Downloads or tmp.")

        latest_download = candidates[0]
        shutil.copyfile(latest_download, output_csv_path)
        return output_csv_path
