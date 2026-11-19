"""Run the local server with a loopback-only default bind."""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="EBOOK FACTORY local server")
    parser.add_argument("--host", default="127.0.0.1", help="Interface de escuta (padrão: localhost)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("Por segurança, a aplicação só pode escutar em localhost.")
    uvicorn.run("app.api:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
