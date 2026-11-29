"""Compatibility entry point for the integrated Review UI with Business PostgreSQL."""


def create_server(port, dsn):
    from services.review_ui.server import create_server as create_review_server

    return create_review_server('127.0.0.1', port, management_dsn=dsn)


def main():
    from services.review_ui.server import main as serve_review

    serve_review()


if __name__ == '__main__':
    main()
