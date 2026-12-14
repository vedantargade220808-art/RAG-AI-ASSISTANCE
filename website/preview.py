"""Serve Vedantix AI with its local RAG backend on the loopback interface."""

import argparse
import hashlib
import webbrowser
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Thread

PUBLIC = Path(__file__).resolve().parents[1] / "docs"
HOST = "127.0.0.1"
PREVIEW_HEADER = "X-Vedantix-Preview"
SITE_ID = hashlib.sha256(str(PUBLIC).encode()).hexdigest()


def is_project_preview(port):
    """Distinguish this checkout from any other website using the port."""
    connection = HTTPConnection(HOST, port, timeout=0.5)
    try:
        connection.request("HEAD", "/")
        with connection.getresponse() as response:
            return response.status == 200 and response.getheader(PREVIEW_HEADER) == SITE_ID
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="Preferred port. Use 0 for an available port.")
    parser.add_argument("--no-browser", action="store_true", help="Print the address without opening it.")
    args = parser.parse_args()
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    if not (PUBLIC / "index.html").is_file():
        parser.exit(1, "The website is missing docs/index.html. Run this from a complete checkout.\n")

    try:
        from app import app
        from werkzeug.serving import make_server
    except ModuleNotFoundError as error:
        parser.exit(1, f"Missing Python dependency ({error.name}). Install requirements-web.txt first.\n")

    @app.after_request
    def identify_preview(response):
        response.headers[PREVIEW_HEADER] = SITE_ID
        return response

    ports = (args.port,) if args.port is not None else (*range(8765, 8770), 0)
    for port in ports:
        if port and is_project_preview(port):
            url = f"http://{HOST}:{port}/"
            print(f"Vedantix AI is already running at {url}", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            return
        try:
            server = make_server(HOST, port, app, threaded=True)
        except (OSError, SystemExit):
            continue
        with server:
            url = f"http://{HOST}:{server.server_port}/"
            print(f"Vedantix AI is running at {url}", flush=True)
            if not args.no_browser:
                Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            print("Press Ctrl+C to stop the preview.", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nVedantix AI preview stopped.", flush=True)
        return
    parser.exit(1, f"Could not start the local preview on port {args.port}. Choose another --port.\n")


if __name__ == "__main__":
    main()
