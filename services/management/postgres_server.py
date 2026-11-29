"""Run the loopback Review UI with explicitly configured PostgreSQL storage."""
import argparse
from http.server import ThreadingHTTPServer
import os

from services.management.postgres_repository import PostgresRepository


def create_server(port, dsn):
    from services.management.service import ManagementService
    from services.review_ui.server import Handler

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if dsn:
        server.management_service = ManagementService(PostgresRepository.from_dsn(dsn))
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args()
    dsn = os.environ.get("URF_MANAGEMENT_POSTGRES_DSN")
    with create_server(args.port, dsn) as server:
        print(f"Review UI: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
