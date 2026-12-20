"""Integration smoke tests using a temporary DB and a SOAR test double."""
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

from server import make_server


class DemoSOAR:
    def __init__(self, db):
        self.db = db

    def init_db(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.executescript("""
                CREATE TABLE soar_actions(id INTEGER PRIMARY KEY, run_id TEXT, event_id TEXT,
                playbook TEXT, evidence TEXT, proposed_action TEXT, status TEXT,
                decided_at TEXT, decided_by TEXT, reason TEXT, result TEXT);
                CREATE TABLE tickets(ticket_id TEXT PRIMARY KEY, action_id INTEGER);
            """)

    def propose(self, run_id):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("INSERT OR IGNORE INTO soar_actions(id,run_id,event_id,playbook,evidence,proposed_action,status) VALUES(1,?,'event-1','authentication','{}','Ticket simule','pending')", (run_id,))

    def decide(self, action_id, decision, reason):
        with closing(sqlite3.connect(self.db)) as con, con:
            row = con.execute("SELECT status FROM soar_actions WHERE id=?", (action_id,)).fetchone()
            if row is None or row[0] != "pending":
                raise ValueError("Action deja traitee")
            con.execute("UPDATE soar_actions SET status=?, reason=? WHERE id=?", (decision, reason, action_id))
            con.execute("UPDATE events SET status=? WHERE event_id='event-1'", (decision,))
            if decision == "approved":
                con.execute("INSERT INTO tickets VALUES('SIM-0001',?)", (action_id,))


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        (root / "logs").mkdir()
        (root / "results").mkdir()
        db = root / "logs" / "soc.sqlite3"
        with closing(sqlite3.connect(db)) as con, con:
            con.executescript("""
                CREATE TABLE events(run_id TEXT,event_id TEXT,scenario TEXT,observed_at TEXT,
                received_at TEXT,payload_json TEXT,prediction INTEGER,score REAL,priority TEXT,status TEXT);
                CREATE TABLE audit(id INTEGER,timestamp TEXT,source_ip TEXT,action TEXT,details TEXT);
                INSERT INTO events VALUES('test-001','event-1','S01','2026-01-01','2026-01-01','{}',1,.95,'high','pending');
                INSERT INTO audit VALUES(1,'2026-01-01','127.0.0.1','ingest','fixture');
            """)
        self.server = make_server(root, 0, DemoSOAR(db))
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            con.request(method, path, body=body, headers=headers or {})
            response = con.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            con.close()

    def state(self):
        code, body, _ = self.request("GET", "/api/state")
        self.assertEqual(code, 200)
        return json.loads(body)

    def post(self, path, payload, token=None):
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"}
        if token:
            headers["X-CSRF-Token"] = token
        return self.request("POST", path, json.dumps(payload), headers)

    def test_assets_and_snapshot(self):
        for file in ("/", "/styles.css", "/app.js"):
            code, body, headers = self.request("GET", file)
            self.assertEqual(code, 200)
            self.assertTrue(body)
            self.assertIn("Content-Security-Policy", headers)
        data = self.state()
        self.assertEqual(data["stats"]["alerts"], 1)
        self.assertEqual(data["stats"]["unproposed"], 1)
        self.assertEqual(data["run_id"], "test-001")
        self.assertEqual(self.request("GET", "/api/state?run=absent")[0], 400)
        self.assertEqual(self.request("GET", "/", headers={"Host": "example.invalid"})[0], 403)

    def test_soar_control_flow(self):
        csrf = self.state()["csrf"]
        self.assertEqual(self.post("/api/propose", {"run_id": "test-001"})[0], 403)
        self.assertEqual(self.post("/api/propose", {"run_id": "test-001"}, csrf)[0], 200)
        self.assertEqual(self.state()["stats"]["unproposed"], 0)
        self.assertEqual(self.post("/api/decide", {"action_id": 1, "decision": "approved", "reason": ""}, csrf)[0], 400)
        decision = {"action_id": 1, "decision": "approved", "reason": "Test analyste"}
        self.assertEqual(self.post("/api/decide", decision, csrf)[0], 200)
        self.assertEqual(self.state()["stats"]["tickets"], 1)
        self.assertEqual(self.post("/api/decide", decision, csrf)[0], 400)
        self.assertEqual(self.state()["stats"]["tickets"], 1)

    def test_reject_keeps_ticket_count_zero(self):
        csrf = self.state()["csrf"]
        self.assertEqual(self.post("/api/propose", {"run_id": "test-001"}, csrf)[0], 200)
        decision = {"action_id": 1, "decision": "rejected", "reason": "Investigation necessaire"}
        self.assertEqual(self.post("/api/decide", decision, csrf)[0], 200)
        stats = self.state()["stats"]
        self.assertEqual(stats["rejected"], 1)
        self.assertEqual(stats["tickets"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
