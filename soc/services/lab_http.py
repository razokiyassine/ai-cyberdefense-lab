from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timezone
from pathlib import Path
import json

HOST = "192.168.56.20"
PORT = 18080

LOG_FILE = Path.home() / "ai-cyber-lab/logs/http_events.jsonl"


class LabHandler(BaseHTTPRequestHandler):

    def do_GET(self):

        if self.path != "/login":
            status = 404
            message = "Not found"

        elif self.headers.get("Authorization") == "Bearer lab-ok":
            status = 200
            message = "Authentication accepted"

        else:
            status = 401
            message = "Authentication rejected"

        body = json.dumps({
            "status": status,
            "message": message
        }).encode()

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))

        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="Lab"')

        self.end_headers()
        self.wfile.write(body)

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "src_ip": self.client_address[0],
            "method": self.command,
            "path": self.path,
            "status": status,
            "response_bytes": len(body)
        }

        with LOG_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event) + "\n")

        print(json.dumps(event), flush=True)


print(f"Lab HTTP listening on {HOST}:{PORT}")

HTTPServer((HOST, PORT), LabHandler).serve_forever()
