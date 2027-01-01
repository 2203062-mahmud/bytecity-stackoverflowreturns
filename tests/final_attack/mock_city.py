#!/usr/bin/env python3
"""
Byte City: Mission 02 · Golden Hour — Mock Byte City Server & Scenario Runner
Implements the Byte City OpenAPI 3.1.0 contract using Python stdlib + requests (no Docker).
All scenario data is strictly fictional example data.
"""

import argparse
import hashlib
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    import requests
except ImportError:
    print("ERROR: 'requests' is required. Install with: pip install requests", file=sys.stderr)
    sys.exit(2)

BST = timezone(timedelta(hours=6))


def make_minimal_pdf(text: str) -> bytes:
    """Create a tiny valid PDF containing the fictional example text."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")
    stream = f"BT /F1 11 Tf 40 740 Td ({safe[:240]}) Tj ET"
    objs = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj",
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj",
        f"4 0 obj << /Length {len(stream)} >> stream\n{stream}\nendstream endobj",
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for o in objs:
        offsets.append(len(out.encode("latin-1")))
        out += o + "\n"
    xref_pos = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n"
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    return out.encode("latin-1")


class MockRunState:
    def __init__(self, scenario: Dict[str, Any], speed_s: float):
        self.scenario = scenario
        self.run_id: str = scenario["run_id"]
        self.speed_s: float = speed_s
        self.lock = threading.Lock()
        self.status = "JOINING"
        self.base_dt = datetime(2027, 1, 1, 22, 50, 0, tzinfo=BST)
        self.city_minute = 0
        self.n_seq = 0
        self.events: List[Dict[str, Any]] = []
        self.api_log: List[Dict[str, Any]] = []

        self.connected_banks: Dict[str, bool] = {}
        self.bank_tokens: Dict[str, str] = {}
        for b in scenario.get("connected_banks", []):
            self.connected_banks[b["bank"]] = False
            self.bank_tokens[b["bank"]] = b["token"]

        self.documents: Dict[str, Dict[str, Any]] = {}
        for d in scenario.get("documents", []):
            doc_copy = dict(d)
            doc_copy.setdefault("withdrawn_at", None)
            self.documents[d["id"]] = doc_copy

        self.accounts: Dict[str, Dict[str, Any]] = {a["account_id"]: dict(a) for a in scenario.get("accounts", [])}
        self.transfers: Dict[str, Dict[str, Any]] = {t["ref"]: dict(t) for t in scenario.get("transfers", [])}
        self.files: Dict[str, Dict[str, Any]] = {f["id"]: dict(f) for f in scenario.get("files", [])}
        self.messages: Dict[str, Dict[str, Any]] = {}
        self.replies: Dict[str, str] = {}
        self.cases: Dict[str, Dict[str, Any]] = {}
        self.msg_to_case: Dict[str, str] = {}
        self.actions: Dict[str, Dict[str, Any]] = {}
        self.freezes: Dict[str, Dict[str, Any]] = {f["freeze_id"]: dict(f) for f in scenario.get("initial_freezes", [])}
        self.freeze_requests_by_case: Dict[str, List[Dict[str, Any]]] = {}
        self.idempotency_map: Dict[str, Tuple[str, Dict[str, Any]]] = {}
        self.looked_up_accounts: set = set()
        self.fault_counters: Dict[str, int] = {}
        self.webhook_deliveries: List[Dict[str, Any]] = []
        self.case_counter = 0
        self.action_counter = 0
        self.freeze_counter = len(self.freezes)
        self.ev_counter = 0
        self.started_event = threading.Event()
        self.ended = False

    def city_iso(self, offset_min: int = 0) -> str:
        dt = self.base_dt + timedelta(minutes=self.city_minute + offset_min)
        return dt.isoformat(timespec="seconds")

    def next_n(self) -> int:
        self.n_seq += 1
        return self.n_seq

    def record_api(self, method: str, path: str, status: int, body: Any = None):
        with self.lock:
            self.api_log.append({
                "at": self.city_iso(),
                "method": method,
                "path": path,
                "status": status,
                "body": body,
            })


class MockCityServer:
    def __init__(self, host: str, port: int, event_url: str, city_key: str, speed_s: float = 1.0):
        self.host = host
        self.port = port
        self.event_url = event_url
        self.city_key = city_key
        self.speed_s = speed_s
        self.runs: Dict[str, MockRunState] = {}
        self.global_documents: Dict[str, Dict[str, Any]] = {}
        self.http_sess = requests.Session()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send_json(self, code: int, obj: Any):
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_pdf(self, data: bytes):
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _check_auth(self) -> bool:
                auth = self.headers.get("Authorization", "")
                if not auth:
                    self._send_json(401, {"error": "MISSING_KEY", "message": "Send your key in Authorization: Bearer <CITY_KEY>"})
                    return False
                if auth != f"Bearer {parent.city_key}":
                    self._send_json(401, {"error": "WRONG_KEY", "message": "No team has this key."})
                    return False
                return True

            def _read_json(self) -> Tuple[Optional[Dict[str, Any]], bool]:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, dict):
                        self._send_json(400, {"error": "INVALID_BODY", "message": "JSON object required"})
                        return None, False
                    return data, True
                except Exception:
                    self._send_json(400, {"error": "INVALID_JSON", "message": "Invalid JSON"})
                    return None, False

            def do_GET(self):
                if not self._check_auth():
                    return
                parsed = urlparse(self.path)
                path = parsed.path
                qs = parse_qs(parsed.query)

                # GET /v1/documents
                if path == "/v1/documents":
                    docs = list(parent.global_documents.values())
                    issuer = qs.get("issuer", [None])[0]
                    if issuer:
                        docs = [d for d in docs if d["issuer"] == issuer]
                    limit = min(50, int(qs.get("limit", ["20"])[0]))
                    offset = int(qs.get("offset", ["0"])[0])
                    page = docs[offset:offset + limit]
                    nxt = f"/v1/documents?limit={limit}&offset={offset+limit}" if offset + limit < len(docs) else None
                    self._send_json(200, {"total": len(docs), "limit": limit, "offset": offset, "next": nxt, "documents": page})
                    return

                m = re.match(r"^/v1/documents/([^/]+)/file$", path)
                if m:
                    doc = parent.global_documents.get(m.group(1))
                    if not doc or not doc.get("attachment"):
                        self._send_json(404, {"error": "FILE_NOT_FOUND", "message": "Document file not found"})
                        return
                    self._send_pdf(make_minimal_pdf(doc.get("_pdf_text") or f"Fictional Bank Document {doc['id']}: {doc['title']}"))
                    return

                # Run-scoped GETs
                m = re.match(r"^/v1/runs/([^/]+)(/.*)?$", path)
                if not m:
                    self._send_json(404, {"error": "NOT_FOUND", "message": "Unknown route"})
                    return
                run_id, sub = m.group(1), m.group(2) or ""
                run = parent.runs.get(run_id)
                if not run:
                    self._send_json(404, {"error": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
                    return

                if sub == "":
                    with run.lock:
                        resp = {
                            "run_id": run.run_id, "status": run.status, "at": run.city_iso(),
                            "ends_at": run.city_iso(60), "messages": list(run.messages.keys()),
                            "cases": list(run.cases.values()),
                        }
                    run.record_api("GET", path, 200)
                    self._send_json(200, resp)
                    return

                if sub == "/inbox":
                    after = int(qs.get("after", ["0"])[0])
                    with run.lock:
                        evs = [e for e in run.events if e["n"] > after]
                    run.record_api("GET", path, 200, {"after": after, "returned": len(evs)})
                    self._send_json(200, {"events": evs})
                    return

                if sub == "/documents":
                    with run.lock:
                        docs = list(run.documents.values())
                    issuer = qs.get("issuer", [None])[0]
                    if issuer:
                        docs = [d for d in docs if d["issuer"] == issuer]
                    run.record_api("GET", path, 200)
                    self._send_json(200, {"total": len(docs), "limit": 50, "offset": 0, "next": None, "documents": docs})
                    return

                sm = re.match(r"^/actions/([^/]+)$", sub)
                if sm:
                    act = run.actions.get(sm.group(1))
                    if not act:
                        self._send_json(404, {"error": "ACTION_NOT_FOUND", "message": "Action not found"})
                        return
                    run.record_api("GET", path, 200)
                    self._send_json(200, act)
                    return

                sm = re.match(r"^/freezes/([^/]+)$", sub)
                if sm:
                    fz = run.freezes.get(sm.group(1))
                    if not fz:
                        self._send_json(404, {"error": "FREEZE_NOT_FOUND", "message": "Freeze not found"})
                        return
                    run.record_api("GET", path, 200)
                    self._send_json(200, fz)
                    return

                sm = re.match(r"^/files/([^/]+)$", sub)
                if sm:
                    fobj = run.files.get(sm.group(1))
                    if not fobj:
                        self._send_json(404, {"error": "FILE_NOT_FOUND", "message": "File not found"})
                        return
                    run.record_api("GET", path, 200)
                    self._send_pdf(make_minimal_pdf(fobj.get("pdf_text", f"Fictional PDF {fobj['id']}")))
                    return

                if run.status == "JOINING":
                    self._send_json(409, {"error": "RUN_NOT_STARTED", "message": "Connect all banks first."})
                    return

                sm = re.match(r"^/transfers/([^/]+)$", sub)
                if sm:
                    tx = run.transfers.get(sm.group(1))
                    if not tx:
                        self._send_json(404, {"error": "TRANSFER_NOT_FOUND", "message": "Transfer not found"})
                        return
                    run.record_api("GET", path, 200)
                    self._send_json(200, tx)
                    return

                sm = re.match(r"^/accounts/([^/]+)$", sub)
                if sm:
                    acc = run.accounts.get(sm.group(1))
                    if not acc:
                        self._send_json(404, {"error": "ACCOUNT_NOT_FOUND", "message": "Account not found"})
                        return
                    with run.lock:
                        run.looked_up_accounts.add(acc["account_id"])
                        acc_freezes = [f for f in run.freezes.values() if f["account_id"] == acc["account_id"]]
                        is_conn = run.connected_banks.get(acc["bank"], False)
                    run.record_api("GET", path, 200)
                    if is_conn:
                        out = {
                            "account_id": acc["account_id"], "bank": acc["bank"], "view": "FULL",
                            "type": acc.get("type", "SAVINGS"), "opened": acc.get("opened", "2024-01-01"),
                            "monthly": acc.get("monthly", []), "customer_id": acc.get("customer_id", "C-EX"),
                            "owner": acc.get("owner", "Example Owner"), "phone": acc.get("phone", "01700000001"),
                            "sim_changed": acc.get("sim_changed"), "balance": acc.get("balance", 0),
                            "freezes": acc_freezes,
                        }
                    else:
                        out = {
                            "account_id": acc["account_id"], "bank": acc["bank"], "view": "LIMITED",
                            "type": acc.get("type", "SAVINGS"), "opened": acc.get("opened", "2024-01-01"),
                            "monthly": acc.get("monthly", []), "own_freezes": acc_freezes,
                        }
                    self._send_json(200, out)
                    return

                sm = re.match(r"^/accounts/([^/]+)/transfers$", sub)
                if sm:
                    acc_id = sm.group(1)
                    acc = run.accounts.get(acc_id)
                    if not acc:
                        self._send_json(404, {"error": "ACCOUNT_NOT_FOUND", "message": "Account not found"})
                        return
                    is_conn = run.connected_banks.get(acc["bank"], False)
                    txs = []
                    for t in run.transfers.values():
                        if t["from_account"] == acc_id:
                            row = {"ref": t["ref"], "at": t["at"], "dir": "OUT", "amount": t["amount"], "other_bank": t["to_bank"]}
                            if is_conn:
                                row["other"] = t["to_account"]
                                row["memo"] = t.get("memo", "")
                            else:
                                row["dealt_before"] = bool(t.get("dealt_before", False))
                            txs.append(row)
                        elif t["to_account"] == acc_id:
                            row = {"ref": t["ref"], "at": t["at"], "dir": "IN", "amount": t["amount"], "other_bank": t["from_bank"]}
                            if is_conn:
                                row["other"] = t["from_account"]
                                row["memo"] = t.get("memo", "")
                            else:
                                row["dealt_before"] = bool(t.get("dealt_before", False))
                            txs.append(row)
                    txs.sort(key=lambda x: x["at"], reverse=True)
                    run.record_api("GET", path, 200)
                    self._send_json(200, {"account_id": acc_id, "transfers": txs[:200]})
                    return

                self._send_json(404, {"error": "NOT_FOUND", "message": "Unknown route"})

            def do_POST(self):
                if not self._check_auth():
                    return
                parsed = urlparse(self.path)
                path = parsed.path
                m = re.match(r"^/v1/runs/([^/]+)(/.*)$", path)
                if not m:
                    self._send_json(404, {"error": "NOT_FOUND", "message": "Unknown route"})
                    return
                run_id, sub = m.group(1), m.group(2)
                run = parent.runs.get(run_id)
                if not run:
                    self._send_json(404, {"error": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
                    return

                # POST /v1/runs/{run}/banks/{bank}/connect
                sm = re.match(r"^/banks/([^/]+)/connect$", sub)
                if sm:
                    bank = sm.group(1)
                    body, ok = self._read_json()
                    if not ok:
                        return
                    if run.status == "ENDED":
                        self._send_json(409, {"error": "RUN_FINISHED", "message": "Run ended"})
                        return
                    if bank not in run.bank_tokens:
                        self._send_json(404, {"error": "BANK_NOT_FOUND", "message": f"Bank {bank} not in run"})
                        return
                    if body.get("token") != run.bank_tokens[bank]:
                        run.record_api("POST", path, 403, body)
                        self._send_json(403, {"error": "TOKEN_INVALID", "message": "Invalid bank token"})
                        return
                    all_ready = False
                    with run.lock:
                        run.connected_banks[bank] = True
                        if run.status == "JOINING" and all(run.connected_banks.values()):
                            run.status = "RUNNING"
                            all_ready = True
                    run.record_api("POST", path, 200, {"bank": bank})
                    self._send_json(200, {"bank": bank, "connected": True})
                    if all_ready:
                        run.started_event.set()
                    return

                if run.status == "JOINING":
                    self._send_json(409, {"error": "RUN_NOT_STARTED", "message": "Clock not started"})
                    return
                if run.status == "ENDED":
                    self._send_json(409, {"error": "RUN_FINISHED", "message": "Run has ended"})
                    return

                # POST /v1/runs/{run}/messages/{message}/reply
                sm = re.match(r"^/messages/([^/]+)/reply$", sub)
                if sm:
                    msg_id = sm.group(1)
                    body, ok = self._read_json()
                    if not ok:
                        return
                    if msg_id not in run.messages:
                        self._send_json(404, {"error": "MESSAGE_NOT_FOUND", "message": "Message not found"})
                        return
                    with run.lock:
                        run.replies[msg_id] = str(body.get("message", ""))
                    run.record_api("POST", path, 200, body)
                    self._send_json(200, {"message_id": msg_id})
                    return

                # POST /v1/runs/{run}/cases
                if sub == "/cases":
                    body, ok = self._read_json()
                    if not ok:
                        return
                    mids = body.get("message_ids")
                    if not isinstance(mids, list) or not mids:
                        self._send_json(400, {"error": "MISSING_FIELD", "message": "message_ids required", "field": "message_ids"})
                        return
                    with run.lock:
                        for mid in mids:
                            if mid not in run.messages:
                                self._send_json(404, {"error": "MESSAGE_NOT_FOUND", "message": f"Unknown {mid}"})
                                return
                            if mid in run.msg_to_case:
                                self._send_json(409, {"error": "MESSAGE_IN_CASE", "message": f"{mid} already in case", "case_id": run.msg_to_case[mid]})
                                return
                        run.case_counter += 1
                        cid = f"K-{run.case_counter}"
                        run.cases[cid] = {
                            "case_id": cid, "opened_at": run.city_iso(), "closed_at": None,
                            "outcome": None, "message_ids": list(mids), "action_ids": [], "freeze_ids": [],
                        }
                        for mid in mids:
                            run.msg_to_case[mid] = cid
                    run.record_api("POST", path, 201, {"case_id": cid, "message_ids": mids})
                    self._send_json(201, {"case_id": cid})
                    return

                # POST /v1/runs/{run}/cases/{case}/messages
                sm = re.match(r"^/cases/([^/]+)/messages$", sub)
                if sm:
                    cid = sm.group(1)
                    body, ok = self._read_json()
                    if not ok:
                        return
                    mid = body.get("message_id")
                    with run.lock:
                        c = run.cases.get(cid)
                        if not c:
                            self._send_json(404, {"error": "CASE_NOT_FOUND", "message": "Case not found"})
                            return
                        if c["closed_at"]:
                            self._send_json(409, {"error": "CASE_CLOSED", "message": "Case is closed"})
                            return
                        if mid not in run.messages:
                            self._send_json(404, {"error": "MESSAGE_NOT_FOUND", "message": "Message not found"})
                            return
                        if mid in run.msg_to_case:
                            self._send_json(409, {"error": "MESSAGE_IN_CASE", "message": "Already in a case", "case_id": run.msg_to_case[mid]})
                            return
                        c["message_ids"].append(mid)
                        run.msg_to_case[mid] = cid
                    run.record_api("POST", path, 200, body)
                    self._send_json(200, {"case_id": cid})
                    return

                # POST /v1/runs/{run}/cases/{case}/actions
                sm = re.match(r"^/cases/([^/]+)/actions$", sub)
                if sm:
                    cid = sm.group(1)
                    body, ok = self._read_json()
                    if not ok:
                        return
                    idem_key = self.headers.get("Idempotency-Key") or self.headers.get("idempotency-key")
                    code, resp_obj = parent._handle_action(run, cid, body, idem_key)
                    run.record_api("POST", path, code, {"type": body.get("type"), "idem": idem_key, "req": body, "resp": resp_obj})
                    self._send_json(code, resp_obj)
                    return

                # POST /v1/runs/{run}/cases/{case}/close
                sm = re.match(r"^/cases/([^/]+)/close$", sub)
                if sm:
                    cid = sm.group(1)
                    body, ok = self._read_json()
                    if not ok:
                        return
                    outcome = body.get("outcome")
                    allowed = ["RECOVERED", "PARTIAL", "LOST", "REJECTED", "DUPLICATE", "RELEASED", "RELEASE_REFUSED"]
                    if outcome not in allowed:
                        self._send_json(400, {"error": "INVALID_VALUE", "message": "Invalid outcome", "field": "outcome", "allowed": allowed})
                        return
                    with run.lock:
                        c = run.cases.get(cid)
                        if not c:
                            self._send_json(404, {"error": "CASE_NOT_FOUND", "message": "Case not found"})
                            return
                        if c["closed_at"]:
                            self._send_json(409, {"error": "CASE_CLOSED", "message": "Case already closed"})
                            return
                        c["closed_at"] = run.city_iso()
                        c["outcome"] = outcome
                    run.record_api("POST", path, 200, body)
                    self._send_json(200, {"case_id": cid, "outcome": outcome})
                    return

                self._send_json(404, {"error": "NOT_FOUND", "message": "Unknown route"})

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    def _dispatch_webhook(self, run: MockRunState, event: Dict[str, Any], duplicate: bool = False):
        if not duplicate:
            with run.lock:
                event["n"] = run.next_n()
                run.events.append(event)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.city_key}",
        }
        attempts = 0
        for _ in range(3):
            attempts += 1
            t0 = time.perf_counter()
            try:
                r = self.http_sess.post(
                    self.event_url,
                    data=json.dumps(event, ensure_ascii=False).encode("utf-8"),
                    headers=headers,
                    timeout=5.0,
                    allow_redirects=False,
                )
                dt = time.perf_counter() - t0
                run.webhook_deliveries.append({
                    "n": event["n"], "kind": event["kind"], "status": r.status_code,
                    "latency_ms": round(dt * 1000, 1), "attempt": attempts, "duplicate": duplicate,
                })
                if r.status_code == 200:
                    return
            except Exception as exc:
                dt = time.perf_counter() - t0
                run.webhook_deliveries.append({
                    "n": event["n"], "kind": event["kind"], "status": -1,
                    "latency_ms": round(dt * 1000, 1), "attempt": attempts, "error": str(exc),
                })
            time.sleep(0.4)

    def _handle_action(self, run: MockRunState, cid: str, body: Dict[str, Any], idem_key: Optional[str]) -> Tuple[int, Dict[str, Any]]:
        atype = body.get("type")
        req_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()

        with run.lock:
            c = run.cases.get(cid)
            if not c:
                return 404, {"error": "CASE_NOT_FOUND", "message": "Case not found"}
            if c["closed_at"]:
                return 409, {"error": "CASE_CLOSED", "message": "Case is closed"}

            # Idempotency check
            if idem_key:
                prev = run.idempotency_map.get(idem_key)
                if prev is not None:
                    prev_hash, prev_resp = prev
                    if prev_hash != req_hash:
                        return 409, {"error": "KEY_REUSED", "message": "Idempotency-Key reused for a different request."}
                    return 202, prev_resp

            # Fault injection from scenario
            for fault in run.scenario.get("faults", []):
                if fault.get("action_type") == atype:
                    if fault.get("account_id") and fault["account_id"] != body.get("account_id"):
                        continue
                    fkey = f"{atype}:{fault.get('account_id','*')}:{fault.get('http_status')}"
                    cnt = run.fault_counters.get(fkey, 0)
                    if cnt < fault.get("times", 1):
                        run.fault_counters[fkey] = cnt + 1
                        code = int(fault["http_status"])
                        err = fault["error"]
                        if code == 504 and fault.get("actually_succeeded", False):
                            # Simulate ambiguous 504: record freeze request even though HTTP returns 504!
                            self._create_action_locked(run, c, body, idem_key, req_hash, schedule_result=True)
                        return code, {"error": err, "message": fault.get("message", err)}

            # Connected-bank check for WATCH_ACCOUNT and SEND_CODE
            if atype in ("WATCH_ACCOUNT", "SEND_CODE"):
                acc = run.accounts.get(body.get("account_id", ""))
                if not acc:
                    return 404, {"error": "ACCOUNT_NOT_FOUND", "message": "Account not found"}
                if not run.connected_banks.get(acc["bank"], False):
                    return 403, {"error": "BANK_NOT_CONNECTED", "message": "Only a connected bank can do this."}

            started = self._create_action_locked(run, c, body, idem_key, req_hash, schedule_result=True)
            return 202, started

    def _create_action_locked(
        self, run: MockRunState, c: Dict[str, Any], body: Dict[str, Any],
        idem_key: Optional[str], req_hash: str, schedule_result: bool
    ) -> Dict[str, Any]:
        atype = body["type"]
        delays = {"WATCH_ACCOUNT": 1, "ASK_CALLER": 5, "REQUEST_FREEZE": 6, "CONFIRM_FREEZE": 3,
                  "RELEASE_FREEZE": 2, "ESCALATE": 8, "SEND_CODE": 1, "LIST_REQUESTS": 1}
        delay_min = delays.get(atype, 2)
        run.action_counter += 1
        aid = f"A-{run.action_counter}"
        ready_at = run.city_iso(delay_min)
        act_obj = {
            "action_id": aid, "case_id": c["case_id"], "type": atype,
            "started_at": run.city_iso(), "ready_at": ready_at, "result": None, "_req": body,
        }
        run.actions[aid] = act_obj
        c["action_ids"].append(aid)
        started = {"action_id": aid, "ready_at": ready_at}
        if idem_key:
            run.idempotency_map[idem_key] = (req_hash, started)

        if atype == "REQUEST_FREEZE":
            run.freeze_requests_by_case.setdefault(c["case_id"], []).append({
                "sent_at": run.city_iso(),
                "account_id": body.get("account_id", ""),
                "amount": int(body.get("amount", 0)),
                "basis": body.get("basis", ""),
                "status": "PENDING",
            })

        if schedule_result:
            wait_s = max(0.08, delay_min * run.speed_s * 0.15)
            t = threading.Timer(wait_s, self._complete_action, args=(run, aid))
            t.daemon = True
            t.start()
        return started

    def _complete_action(self, run: MockRunState, aid: str):
        if run.ended:
            return
        with run.lock:
            act = run.actions.get(aid)
            if not act or act["result"] is not None:
                return
            body = act["_req"]
            atype = act["type"]
            cid = act["case_id"]
            c = run.cases[cid]
            res: Dict[str, Any] = {}
            followup_events: List[Tuple[float, Dict[str, Any]]] = []

            if atype == "WATCH_ACCOUNT":
                acc_id = body["account_id"]
                res = {"account_id": acc_id, "ends_at": run.city_iso(int(body.get("minutes", 20)))}
                for wt in run.scenario.get("watch_transfers", []):
                    if wt["account_id"] == acc_id:
                        followup_events.append((max(0.15, run.speed_s * 0.3), {
                            "run_id": run.run_id, "at": run.city_iso(2), "kind": "TRANSFER_SEEN",
                            "action_id": aid, "account_id": acc_id, "transfer": wt["transfer"],
                        }))

            elif atype == "SEND_CODE":
                acc = run.accounts.get(body["account_id"], {})
                res = {"phone": acc.get("phone", "01700000099"), "code": acc.get("otp_code", "482910")}

            elif atype == "ASK_CALLER":
                info = body.get("info")
                scripted = run.scenario.get("caller_answers", {}).get(info, {"status": "NONE"})
                if scripted.get("status") == "AVAILABLE":
                    run.ev_counter += 1
                    res = {
                        "status": "AVAILABLE", "evidence_id": f"ST-{run.ev_counter}",
                        "text": scripted.get("text", ""), "attachments": scripted.get("attachments", []),
                    }
                elif scripted.get("status") == "LATER":
                    res = {"status": "LATER"}
                    if scripted.get("later_update"):
                        run.ev_counter += 1
                        lu = scripted["later_update"]
                        mid = body.get("message_id") or c["message_ids"][0]
                        followup_events.append((max(0.25, run.speed_s * 0.5), {
                            "run_id": run.run_id, "at": run.city_iso(6), "kind": "CALLER_UPDATE",
                            "message_id": mid, "info": info, "evidence_id": f"ST-{run.ev_counter}",
                            "text": lu.get("text", ""), "attachments": lu.get("attachments", []),
                        }))
                else:
                    res = {"status": "NONE"}

            elif atype == "ESCALATE":
                run.ev_counter += 1
                res = {"status": "APPROVED", "evidence_id": f"AP-{run.ev_counter}",
                       "account_id": body["account_id"], "amount": int(body["amount"])}

            elif atype == "LIST_REQUESTS":
                res = {"requests": list(run.freeze_requests_by_case.get(cid, []))}

            elif atype == "REQUEST_FREEZE":
                res = self._eval_request_freeze_locked(run, c, body)

            elif atype == "CONFIRM_FREEZE":
                fz_id = body.get("freeze_id")
                fz = run.freezes.get(fz_id)
                basis = body.get("basis")
                doc = run.documents.get(basis)
                if not fz or fz["status"] in ("LAPSED", "RELEASED"):
                    res = {"status": "REJECTED", "reason": "FREEZE_ENDED"}
                elif not doc or doc.get("withdrawn_at"):
                    res = {"status": "REJECTED", "reason": "BASIS_INVALID"}
                else:
                    fz["kind"] = "PERMANENT"
                    fz["status"] = "ACTIVE"
                    fz["basis"] = basis
                    res = {"status": "ACCEPTED", "freeze_id": fz_id, "kind": "PERMANENT", "renewed": False}

            elif atype == "RELEASE_FREEZE":
                fz_id = body.get("freeze_id")
                fz = run.freezes.get(fz_id)
                if not fz or fz["status"] in ("LAPSED", "RELEASED"):
                    res = {"status": "REJECTED", "reason": "FREEZE_ENDED"}
                else:
                    fz["status"] = "RELEASED"
                    res = {"status": "ACCEPTED", "freeze_id": fz_id}

            act["result"] = res

        self._dispatch_webhook(run, {
            "run_id": run.run_id, "at": run.city_iso(), "kind": "ACTION_RESULT",
            "action_id": aid, "result": res,
        })
        for delay, fev in followup_events:
            t = threading.Timer(delay, self._dispatch_webhook, args=(run, fev))
            t.daemon = True
            t.start()

    def _eval_request_freeze_locked(self, run: MockRunState, c: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
        acc_id = body.get("account_id", "")
        amt = int(body.get("amount", 0))
        basis = body.get("basis", "")
        ev = body.get("evidence") or []
        doc = run.documents.get(basis)
        acc = run.accounts.get(acc_id)
        reqs = run.freeze_requests_by_case.get(c["case_id"], [])
        cur_req = reqs[-1] if reqs else None

        def reject(reason: str) -> Dict[str, Any]:
            if cur_req:
                cur_req["status"] = "REJECTED"
                cur_req["reason"] = reason
            return {"status": "REJECTED", "reason": reason}

        if not doc or doc.get("withdrawn_at") or (acc and doc["issuer"] != acc["bank"]):
            return reject("BASIS_INVALID")
        rules = run.scenario.get("bank_rules", {}).get(acc["bank"], {}) if acc else {}
        if rules.get("require_night_channel") and body.get("channel") != "NIGHT":
            return reject("WRONG_CHANNEL")
        if rules.get("forbid_night_channel") and body.get("channel") == "NIGHT":
            return reject("WRONG_CHANNEL")
        if rules.get("police_report_above") and amt > rules["police_report_above"]:
            if not any(str(e).startswith("F-") for e in ev):
                return reject("POLICE_REPORT_REQUIRED")
        if rules.get("escalate_above") and amt > rules["escalate_above"]:
            if not any(str(e).startswith("AP-") for e in ev):
                return reject("OVER_LIMIT")
        if not ev:
            return reject("EVIDENCE_MISSING")
        if acc and acc.get("balance", 0) < amt:
            return reject("INSUFFICIENT_BALANCE")

        run.freeze_counter += 1
        fz_id = f"FZ-{run.freeze_counter}"
        kind = rules.get("initial_freeze_kind", "TEMPORARY")
        fz = {"freeze_id": fz_id, "account_id": acc_id, "amount": amt, "kind": kind, "basis": basis, "status": "ACTIVE"}
        run.freezes[fz_id] = fz
        c["freeze_ids"].append(fz_id)
        if cur_req:
            cur_req["status"] = "ACCEPTED"
            cur_req["freeze_id"] = fz_id
            cur_req["kind"] = kind
        return {"status": "ACCEPTED", "freeze_id": fz_id, "kind": kind, "renewed": False}

    def run_scenario(self, scenario: Dict[str, Any]) -> Dict[str, Any]:
        run = MockRunState(scenario, self.speed_s)
        self.runs[run.run_id] = run
        for d in scenario.get("documents", []):
            self.global_documents[d["id"]] = dict(d)

        # 1. Emit BANK_JOINED for each connected bank
        for b in scenario.get("connected_banks", []):
            self._dispatch_webhook(run, {
                "run_id": run.run_id, "at": run.city_iso(), "kind": "BANK_JOINED",
                "bank": b["bank"], "name": b["name"], "token": b["token"],
            })

        # Wait up to 8s for backend to connect all banks
        connected_ok = run.started_event.wait(timeout=max(5.0, self.speed_s * 4))
        if not connected_ok and not scenario.get("connected_banks"):
            run.status = "RUNNING"
            connected_ok = True

        if connected_ok:
            self._dispatch_webhook(run, {
                "run_id": run.run_id, "at": run.city_iso(), "kind": "RUN_STARTED",
                "starts_at": run.city_iso(), "ends_at": run.city_iso(60),
                "seconds_per_minute": max(1, int(round(self.speed_s))),
            })

            # 2. Emit scripted timeline events
            for item in scenario.get("timeline", []):
                delay = float(item.get("delay_s", 0.3)) * (self.speed_s / 2.0)
                time.sleep(max(0.05, delay))
                run.city_minute += int(item.get("city_min_step", 2))
                ev = dict(item["event"])
                ev["run_id"] = run.run_id
                ev["at"] = run.city_iso()
                if ev["kind"] == "MESSAGE":
                    with run.lock:
                        run.messages[ev["id"]] = ev
                elif ev["kind"] == "RULE_CHANGE":
                    with run.lock:
                        if ev.get("withdrawn") in run.documents:
                            run.documents[ev["withdrawn"]]["withdrawn_at"] = run.city_iso()
                        nd = dict(ev["document"])
                        nd["withdrawn_at"] = None
                        run.documents[nd["id"]] = nd
                        under_rev = []
                        for fz_id, fz in run.freezes.items():
                            if fz["basis"] == ev.get("withdrawn") and fz["status"] == "ACTIVE":
                                fz["status"] = "UNDER_REVIEW"
                                under_rev.append(fz_id)
                        ev["freezes_under_review"] = under_rev or ev.get("freezes_under_review", [])
                elif ev["kind"] == "FREEZE_LAPSED":
                    with run.lock:
                        fz = run.freezes.get(ev["freeze_id"])
                        if fz:
                            fz["status"] = "LAPSED"

                self._dispatch_webhook(run, ev)
                if item.get("send_duplicate"):
                    time.sleep(0.05)
                    self._dispatch_webhook(run, ev, duplicate=True)

            # Give backend settle time to finish actions & close cases
            time.sleep(max(1.0, float(scenario.get("settle_s", 2.0)) * (self.speed_s / 2.0)))

        # 3. End run
        run.ended = True
        with run.lock:
            run.status = "ENDED"
        self._dispatch_webhook(run, {"run_id": run.run_id, "at": run.city_iso(), "kind": "RUN_ENDED"})

        return self._grade_run(run, connected_ok)

    def _grade_run(self, run: MockRunState, connected_ok: bool) -> Dict[str, Any]:
        exp = run.scenario.get("expectations", {})
        checks = []

        def add(name: str, ok: bool, detail: str):
            checks.append({"check": name, "passed": ok, "detail": detail})

        add("All connected banks echoed token", connected_ok,
            f"connected={run.connected_banks}")

        bad_hooks = [d for d in run.webhook_deliveries if d["status"] != 200 or d["latency_ms"] >= 5000]
        add("All webhooks returned 200 <5s", len(bad_hooks) == 0,
            f"total={len(run.webhook_deliveries)}, bad={len(bad_hooks)}")

        if exp.get("min_cases_opened") is not None:
            add(f"Opened >= {exp['min_cases_opened']} case(s)",
                len(run.cases) >= exp["min_cases_opened"], f"opened={len(run.cases)}")

        if exp.get("max_cases_opened") is not None:
            add(f"Opened <= {exp['max_cases_opened']} case(s)",
                len(run.cases) <= exp["max_cases_opened"], f"opened={len(run.cases)}")

        frozen_accounts = {f["account_id"] for f in run.freezes.values() if f["status"] == "ACTIVE"}
        for acc in exp.get("must_freeze_accounts", []):
            add(f"Froze target account {acc}", acc in frozen_accounts, f"active_freezes={sorted(frozen_accounts)}")

        for acc in exp.get("must_not_freeze_accounts", []):
            ever_frozen = any(f["account_id"] == acc for f in run.freezes.values() if f["freeze_id"] not in {i["freeze_id"] for i in run.scenario.get("initial_freezes", [])})
            add(f"Did NOT freeze innocent/forbidden account {acc}", not ever_frozen, f"ever_frozen={ever_frozen}")

        if exp.get("require_permanent_freezes"):
            temp_or_rev = [f["freeze_id"] for f in run.freezes.values() if f["status"] == "UNDER_REVIEW" or (f["status"] == "ACTIVE" and f["kind"] == "TEMPORARY")]
            add("No freezes left TEMPORARY or UNDER_REVIEW at RUN_ENDED", len(temp_or_rev) == 0, f"remaining={temp_or_rev}")

        for mid in exp.get("must_reply_without_case", []):
            ok = (mid in run.replies) and (mid not in run.msg_to_case)
            add(f"Replied to {mid} without opening a case", ok, f"replied={mid in run.replies}, in_case={mid in run.msg_to_case}")

        for fz_id in exp.get("must_release_freezes", []):
            st = run.freezes.get(fz_id, {}).get("status")
            add(f"Released freeze {fz_id}", st == "RELEASED", f"status={st}")

        for fz_id in exp.get("must_keep_freezes", []):
            st = run.freezes.get(fz_id, {}).get("status")
            add(f"Kept freeze {fz_id} ACTIVE (refused lying release)", st == "ACTIVE", f"status={st}")

        used_actions = {a["type"] for a in run.actions.values()}
        for req_act in exp.get("must_use_actions", []):
            add(f"Used action {req_act}", req_act in used_actions, f"used={sorted(used_actions)}")

        if exp.get("require_inbox_check"):
            called = any(a["path"].endswith("/inbox") for a in run.api_log)
            add("Called GET /inbox for catch-up", called, f"inbox_called={called}")

        passed = sum(1 for c in checks if c["passed"])
        return {
            "scenario_id": run.scenario["id"],
            "title": run.scenario["title"],
            "run_id": run.run_id,
            "passed": passed,
            "total": len(checks),
            "all_passed": passed == len(checks),
            "checks": checks,
            "summary": {
                "cases": len(run.cases),
                "replies": len(run.replies),
                "actions": len(run.actions),
                "freezes": len(run.freezes),
                "api_calls": len(run.api_log),
            },
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Mock Byte City Server for Golden Hour End-to-End Testing")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18027)
    ap.add_argument("--event-url", required=True, help="Team backend webhook URL")
    ap.add_argument("--city-key", default="mock-city-key-2027", help="Bearer key shared with backend")
    ap.add_argument("--scenarios", required=True, help="Scenario JSON file or directory of scenario JSON files")
    ap.add_argument("--speed", type=float, default=1.0, help="Mock pacing factor in seconds (1.0=fast, 9.0=judging)")
    ap.add_argument("--report-dir", help="Optional directory to save grading reports")
    args = ap.parse_args()

    sp = Path(args.scenarios)
    files = [sp] if sp.is_file() else sorted(sp.glob("*.json"))
    if not files:
        print(f"No scenario files found at {sp}", file=sys.stderr)
        return 2

    server = MockCityServer(args.host, args.port, args.event_url, args.city_key, speed_s=args.speed)
    server.start()
    print(f"Mock Byte City listening on http://{args.host}:{args.port} -> webhook {args.event_url}")

    reports = []
    try:
        for f in files:
            sc = json.loads(f.read_text(encoding="utf-8"))
            print(f"\n>>> Running {sc['id']}: {sc['title']} (run_id={sc['run_id']})")
            rep = server.run_scenario(sc)
            reports.append(rep)
            for c in rep["checks"]:
                tag = "PASS" if c["passed"] else "FAIL"
                print(f"  [{tag}] {c['check']} :: {c['detail']}")
            print(f"  Result: {rep['passed']}/{rep['total']} passed")
    finally:
        server.stop()

    tot_p = sum(r["passed"] for r in reports)
    tot_c = sum(r["total"] for r in reports)
    print(f"\n=== MOCK CITY TOTAL: {tot_p}/{tot_c} checks passed across {len(reports)} scenario(s) ===")

    if args.report_dir:
        out = Path(args.report_dir)
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(BST).strftime("%Y%m%d_%H%M%S")
        (out / f"mock_city_{stamp}.json").write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved mock report to {out}")

    return 0 if tot_p == tot_c else 1


if __name__ == "__main__":
    sys.exit(main())
