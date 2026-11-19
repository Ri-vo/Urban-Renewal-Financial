"""Check the deployment database once, optionally serving a minimal readiness response."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import sys


class ReadinessHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/" else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format, *args):
        pass  # This endpoint needs no request logs.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        sys.exit("db_probe: DATABASE_URL missing")
    try:
        import psycopg
    except ImportError:
        sys.exit("db_probe: psycopg unavailable")
    try:
        with psycopg.connect(dsn, connect_timeout=10) as connection:
            connection.read_only = True
            database, schema = connection.execute(
                "SELECT current_database(), current_schema()"
            ).fetchone()
    except psycopg.Error:
        sys.exit("db_probe: database connection or query failed")
    print(json.dumps({"db_probe": "ok", "database": database, "schema": schema}), flush=True)
    if args.serve:
        with HTTPServer(("0.0.0.0", int(os.getenv("PORT", "3000"))), ReadinessHandler) as server:
            server.serve_forever()


if __name__ == "__main__":
    main()
