"""The bot and the Mini App API on the project's own server.

app/api/index.py is written for Vercel: one `handler` class (BaseHTTPRequestHandler). Here the
same class runs in a threaded HTTP server on 127.0.0.1; Caddy (deploy/Caddyfile) serves
app/public itself and passes /api/* to this port. The systemd unit deploy/uzei-app.service
starts it with the settings in /etc/uzei/app.env. Beside it one thread keeps the channels'
pictures up to date.
"""
import os
import sys
import threading
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app", "api"))

import index  # noqa: E402  (app/api/index.py)


class Server(ThreadingHTTPServer):
    daemon_threads = True          # a slow client never blocks a restart
    request_queue_size = 64


def main():
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8000"))
    server = Server((host, port), index.handler)
    print(f"{index.bot.BRAND}: listening on {host}:{port}", flush=True)
    threading.Thread(target=index.keep_pictures, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
