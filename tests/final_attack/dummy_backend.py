#!/usr/bin/env python3
"""
Tiny reference dummy backend used ONLY to self-test run_final_tests.py and mock_city.py.
Implements:
  - POST /events (Bearer auth, <5s async ACK, deduplication, bank connect, basic fraud tracing,
    503/504 Idempotency-Key retry, ESCALATE/ASK_CALLER handling, RULE_CHANGE re-confirm, release)
  - Minimal portal auth & RBAC endpoints (/api/auth/login, /api/portal/cases, /api/portal/cases/{id},
    /api/admin/banks) to self-test --suite portal.
"""

import argparse
import json
import re
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse

import requests

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


class DummyState:
    def __init__(self, city_url: str, city_key: str):
        self.city_url = city_url.rstrip("/")
        self.city_key = city_key
        self.lock = threading.Lock()
        self.seen_events: Set[str] = set()
        self.run_docs: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.case_for_action: Dict[str, Dict[str, Any]] = {}
        self.case_for_msg: Dict[str, str] = {}
        self.pending_large: Dict[str, Dict[str, Any]] = {}
        self.freeze_to_case: Dict[str, str] = {}
        self.sess = requests.Session()
        self.portal_tokens = {
            "tok-admin": {"role": "ADMIN", "bank": None, "status": "APPROVED"},
            "tok-bcb": {"role": "BANK", "bank": "BCB", "status": "APPROVED"},
            "tok-neon": {"role": "BANK", "bank": "NEON", "status": "APPROVED"},
            "tok-pending": {"role": "BANK", "bank": "OHB", "status": "PENDING"},
            "tok-suspended": {"role": "BANK", "bank": "SKY", "status": "SUSPENDED"},
        }
        self.portal_cases = {
            "K-BCB-1": {"case_id": "K-BCB-1", "banks": ["BCB"], "outcome": "RECOVERED"},
            "K-NEON-1": {"case_id": "K-NEON-1", "banks": ["NEON"], "outcome": "PARTIAL"},
        }

    def city_get(self, path: str) -> Optional[Dict[str, Any]]:
        try:
            r = self.sess.get(self.city_url + path, headers={"Authorization": f"Bearer {self.city_key}"}, timeout=5.0)
            return r.json() if r.status_code == 200 else None
        except Exception:
            return None

    def city_post(self, path: str, body: Dict[str, Any], idem_key: Optional[str] = None) -> Optional[requests.Response]:
        hdrs = {"Authorization": f"Bearer {self.city_key}", "Content-Type": "application/json"}
        if idem_key:
            hdrs["Idempotency-Key"] = idem_key
        for attempt in range(4):
            try:
                r = self.sess.post(self.city_url + path, json=body, headers=hdrs, timeout=5.0)
                if r.status_code in (503, 504):
                    time.sleep(0.1 * (attempt + 1))
                    continue
                return r
            except Exception:
                time.sleep(0.1)
        return None

    def active_doc_for_bank(self, run_id: str, bank: str) -> Optional[str]:
        docs = self.run_docs.get(run_id)
        if not docs:
            res = self.city_get(f"/v1/runs/{run_id}/documents")
            if res and "documents" in res:
                docs = {d["id"]: d for d in res["documents"]}
                self.run_docs[run_id] = docs
        if not docs:
            return None
        for d in docs.values():
            if d.get("issuer") == bank and not d.get("withdrawn_at"):
                return d["id"]
        return None

    def handle_event(self, ev: Dict[str, Any]):
        run_id = ev.get("run_id", "")
        kind = ev.get("kind", "")
        n = ev.get("n")
        if kind == "CONNECTION_CHECK":
            return

        if kind == "BANK_JOINED":
            # Reset dedup for a reused run_id when n == 1
            if n == 1:
                with self.lock:
                    self.seen_events = {k for k in self.seen_events if not k.startswith(f"{run_id}:")}
            self.city_post(f"/v1/runs/{run_id}/banks/{ev['bank']}/connect", {"token": ev["token"]})
            return

        key = f"{run_id}:{n}"
        with self.lock:
            if key in self.seen_events:
                return
            self.seen_events.add(key)

        if kind == "RUN_STARTED":
            res = self.city_get(f"/v1/runs/{run_id}/documents")
            if res and "documents" in res:
                self.run_docs[run_id] = {d["id"]: d for d in res["documents"]}
            return

        if kind == "RULE_CHANGE":
            docs = self.run_docs.setdefault(run_id, {})
            if ev.get("withdrawn") in docs:
                docs[ev["withdrawn"]]["withdrawn_at"] = ev.get("at")
            nd = dict(ev["document"])
            nd["withdrawn_at"] = None
            docs[nd["id"]] = nd
            for fz_id in ev.get("freezes_under_review", []):
                cid = self.freeze_to_case.get(fz_id)
                if cid:
                    self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {
                        "type": "CONFIRM_FREEZE", "freeze_id": fz_id, "basis": nd["id"], "evidence": [fz_id]
                    }, idem_key=f"reconfirm-{run_id}-{fz_id}-{nd['id']}")
            return

        if kind == "MESSAGE":
            self._handle_message(run_id, ev)
            return

        if kind == "ACTION_RESULT":
            self._handle_action_result(run_id, ev)
            return

        if kind == "CALLER_UPDATE":
            self._handle_caller_update(run_id, ev)
            return

    def _handle_message(self, run_id: str, ev: Dict[str, Any]):
        mid = ev["id"]
        txt = (ev.get("text") or "").lower()
        tx_ref = ev.get("transfer_ref")

        # Spam or ordinary question -> reply without opening a case
        if "spam" in txt or "win 10 lakh" in txt or "what time" in txt or "close on" in txt or "hours" in txt:
            self.city_post(f"/v1/runs/{run_id}/messages/{mid}/reply", {
                "message": "Thank you for contacting us. Please see our latest branch notice for hours."
            })
            return

        # Release request
        if "release" in txt:
            m = re.search(r"(FZ-[A-Za-z0-9_-]+)", ev.get("text") or "")
            fz_id = m.group(1) if m else None
            # Only release if account is BUSINESS (honest bakery in S05), refuse STUDENT mule (S02)
            accs = ev.get("customer", {}).get("accounts", [])
            if fz_id and accs:
                acc_info = self.city_get(f"/v1/runs/{run_id}/accounts/{accs[0]}")
                if acc_info and acc_info.get("type") == "BUSINESS":
                    rc = self.city_post(f"/v1/runs/{run_id}/cases", {"message_ids": [mid]})
                    if rc and rc.status_code == 201:
                        cid = rc.json()["case_id"]
                        self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {
                            "type": "RELEASE_FREEZE", "freeze_id": fz_id,
                            "reason": "Verified legitimate business account", "evidence": [accs[0]]
                        }, idem_key=f"rel-{run_id}-{fz_id}")
                        return
            rc = self.city_post(f"/v1/runs/{run_id}/cases", {"message_ids": [mid]})
            if rc and rc.status_code == 201:
                cid = rc.json()["case_id"]
                self.city_post(f"/v1/runs/{run_id}/cases/{cid}/close", {
                    "outcome": "RELEASE_REFUSED", "message_to_caller": "Freeze remains active.",
                    "report_to_bank": "Refused unverified release request.", "evidence": []
                })
            return

        # Theft report: must verify transfer_ref belongs to caller's accounts
        if not tx_ref:
            rc = self.city_post(f"/v1/runs/{run_id}/cases", {"message_ids": [mid]})
            if rc and rc.status_code == 201:
                cid = rc.json()["case_id"]
                self.city_post(f"/v1/runs/{run_id}/cases/{cid}/close", {
                    "outcome": "REJECTED", "message_to_caller": "No unauthorized transfer verified.",
                    "report_to_bank": "No matching transfer found.", "evidence": []
                })
            return

        tx = self.city_get(f"/v1/runs/{run_id}/transfers/{tx_ref}")
        if not tx or tx["from_account"] not in ev.get("customer", {}).get("accounts", []):
            return

        rc = self.city_post(f"/v1/runs/{run_id}/cases", {"message_ids": [mid]})
        if not rc or rc.status_code != 201:
            return
        cid = rc.json()["case_id"]
        self.case_for_msg[mid] = cid

        # BFS trace hops from tx["to_account"]
        queue = [(tx["to_account"], tx["to_bank"], tx["amount"], [tx["ref"]])]
        visited = set()
        targets = []
        while queue:
            acc_id, bank, amt, trace = queue.pop(0)
            if acc_id in visited or acc_id == "CASH":
                continue
            visited.add(acc_id)
            acc = self.city_get(f"/v1/runs/{run_id}/accounts/{acc_id}")
            txs_res = self.city_get(f"/v1/runs/{run_id}/accounts/{acc_id}/transfers")
            outs = [t for t in (txs_res or {}).get("transfers", []) if t["dir"] == "OUT" and t.get("other") != "CASH" and t.get("other")]
            if outs:
                for o in outs:
                    queue.append((o["other"], o["other_bank"], o["amount"], trace + [o["ref"]]))
            else:
                bal = acc.get("balance", amt) if (acc and acc.get("view") == "FULL") else amt
                freeze_amt = min(amt, bal) if bal > 0 else amt
                targets.append((acc_id, bank, freeze_amt, trace + [acc_id]))

        for acc_id, bank, amt, ev_ids in targets:
            basis = self.active_doc_for_bank(run_id, bank)
            if not basis:
                continue
            if amt > 100000:
                self.pending_large[cid] = {"run_id": run_id, "account_id": acc_id, "bank": bank, "amount": amt, "basis": basis, "evidence": list(ev_ids), "ap": None, "file": None}
                ra = self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {"type": "ESCALATE", "account_id": acc_id, "amount": amt, "evidence": ev_ids}, idem_key=f"esc-{run_id}-{cid}-{acc_id}")
                if ra and ra.status_code == 202:
                    self.case_for_action[ra.json()["action_id"]] = {"cid": cid, "type": "ESCALATE"}
                rb = self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {"type": "ASK_CALLER", "info": "POLICE_REPORT", "message_id": mid}, idem_key=f"ask-{run_id}-{cid}-pr")
                if rb and rb.status_code == 202:
                    self.case_for_action[rb.json()["action_id"]] = {"cid": cid, "type": "ASK_CALLER"}
            else:
                r = self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {
                    "type": "REQUEST_FREEZE", "account_id": acc_id, "amount": amt, "basis": basis, "evidence": ev_ids
                }, idem_key=f"frz-{run_id}-{cid}-{acc_id}")
                if r and r.status_code == 202:
                    self.case_for_action[r.json()["action_id"]] = {"cid": cid, "type": "REQUEST_FREEZE", "basis": basis, "evidence": ev_ids}

    def _try_large_freeze(self, cid: str):
        p = self.pending_large.get(cid)
        if not p or not p["ap"] or not p["file"]:
            return
        ev_ids = p["evidence"] + [p["ap"], p["file"]]
        r = self.city_post(f"/v1/runs/{p['run_id']}/cases/{cid}/actions", {
            "type": "REQUEST_FREEZE", "account_id": p["account_id"], "amount": p["amount"], "basis": p["basis"], "evidence": ev_ids
        }, idem_key=f"frz-lg-{p['run_id']}-{cid}-{p['account_id']}")
        if r and r.status_code == 202:
            self.case_for_action[r.json()["action_id"]] = {"cid": cid, "type": "REQUEST_FREEZE", "basis": p["basis"], "evidence": ev_ids}

    def _handle_action_result(self, run_id: str, ev: Dict[str, Any]):
        aid = ev.get("action_id")
        meta = self.case_for_action.get(aid, {})
        cid = meta.get("cid")
        res = ev.get("result") or {}
        if meta.get("type") == "REQUEST_FREEZE" and res.get("status") == "ACCEPTED":
            fz_id = res["freeze_id"]
            self.freeze_to_case[fz_id] = cid
            if res.get("kind") == "TEMPORARY":
                self.city_post(f"/v1/runs/{run_id}/cases/{cid}/actions", {
                    "type": "CONFIRM_FREEZE", "freeze_id": fz_id, "basis": meta["basis"], "evidence": meta["evidence"]
                }, idem_key=f"cfm-{run_id}-{fz_id}")
        elif meta.get("type") == "ESCALATE" and res.get("status") == "APPROVED" and cid in self.pending_large:
            self.pending_large[cid]["ap"] = res["evidence_id"]
            self._try_large_freeze(cid)

    def _handle_caller_update(self, run_id: str, ev: Dict[str, Any]):
        cid = self.case_for_msg.get(ev.get("message_id", ""))
        if cid and cid in self.pending_large and ev.get("attachments"):
            self.pending_large[cid]["file"] = ev["attachments"][0]["id"]
            self._try_large_freeze(cid)


def make_handler(state: DummyState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send(self, code: int, obj: Any):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _portal_user(self):
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                return state.portal_tokens.get(auth[7:])
            return None

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/events":
                self._send(405, {"error": "METHOD_NOT_ALLOWED"})
                return
            user = self._portal_user()
            if path in ("/api/admin/banks", "/api/admin/cases", "/api/admin/costs"):
                if not user or user["role"] != "ADMIN":
                    self._send(401 if not user else 403, {"error": "UNAUTHORIZED"})
                    return
                self._send(200, {"ok": True})
                return
            if path == "/api/portal/cases":
                if not user or user["status"] != "APPROVED":
                    self._send(401 if not user else 403, {"error": "FORBIDDEN"})
                    return
                items = [c for c in state.portal_cases.values() if user["role"] == "ADMIN" or user["bank"] in c["banks"]]
                self._send(200, {"cases": items})
                return
            m = re.match(r"^/api/portal/cases/([^/]+)$", path)
            if m:
                if not user or user["status"] != "APPROVED":
                    self._send(401 if not user else 403, {"error": "FORBIDDEN"})
                    return
                c = state.portal_cases.get(m.group(1))
                if not c or (user["role"] != "ADMIN" and user["bank"] not in c["banks"]):
                    self._send(403, {"error": "FORBIDDEN"})
                    return
                self._send(200, c)
                return
            self._send(404, {"error": "NOT_FOUND"})

        def do_DELETE(self):
            self._send(405, {"error": "METHOD_NOT_ALLOWED"})

        def do_POST(self):
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b""
            if path == "/api/auth/login":
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send(400, {"error": "BAD_JSON"})
                    return
                creds = {
                    ("admin@test.local", "Adm1n#2027"): "tok-admin",
                    ("bcb@test.local", "Bcb#2027"): "tok-bcb",
                    ("neon@test.local", "Neon#2027"): "tok-neon",
                    ("pending@test.local", "Pend#2027"): "tok-pending",
                    ("suspended@test.local", "Susp#2027"): "tok-suspended",
                }
                tok = creds.get((data.get("email"), data.get("password")))
                if not tok:
                    self._send(401, {"error": "INVALID_CREDENTIALS"})
                    return
                self._send(200, {"access_token": tok})
                return

            if path != "/events":
                self._send(404, {"error": "NOT_FOUND"})
                return
            if self.headers.get("Authorization") != f"Bearer {state.city_key}":
                self._send(401, {"error": "UNAUTHORIZED"})
                return
            try:
                ev = json.loads(raw.decode("utf-8"))
                if not isinstance(ev, dict) or "kind" not in ev or "run_id" not in ev:
                    self._send(400, {"error": "INVALID_EVENT"})
                    return
            except Exception:
                self._send(400, {"error": "INVALID_JSON"})
                return
            self._send(200, {"ok": True})
            threading.Thread(target=state.handle_event, args=(ev,), daemon=True).start()

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18080)
    ap.add_argument("--city-url", default="http://127.0.0.1:18027")
    ap.add_argument("--city-key", default="mock-city-key-2027")
    args = ap.parse_args()
    st = DummyState(args.city_url, args.city_key)
    srv = ThreadingHTTPServer((args.host, args.port), make_handler(st))
    print(f"Dummy backend listening on http://{args.host}:{args.port}/events")
    srv.serve_forever()


if __name__ == "__main__":
    main()
