"""Local preview of flyaiworld.com (2026-10-25): docs/ like Vercel serves it, so links work as on the live site.

  python .claude/serve-docs.py [port]        (default 8090; .claude/launch.json "docs")

- clean URLs: /desk -> desk.html, /simulation/ -> simulation/index.html
- /traderflies/* -> the Trader Flies dev server (vite with VITE_BASE=/traderflies/ on 5173, launch.json "traderflies"),
  so the app is the working copy, not the published build in docs/traderflies
- /mapi/* -> the mine server, as vercel.json rewrites it (public reads: leaderboards, fly views)
- anything else docs/ lacks -> the live site (the shared sign-in, simulation, flybook: built by vercel-build.sh)
"""
import http.server, os, sys, urllib.error, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
APP = "http://localhost:5173"   # vite listens on localhost (IPv6 ::1 on Windows), not 127.0.0.1
MINE = "https://flyai-mine.fly.dev"
SITE = "https://www.flyaiworld.com"   # what the local docs/ lacks (vercel-build output)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def proxy(self, url, data=None, content_type=None):
        try:
            headers = {"User-Agent": "fly-local-preview"}
            if content_type:
                headers["Content-Type"] = content_type
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                body, status, ctype = r.read(), r.status, r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            body, status, ctype = e.read(), e.code, e.headers.get("Content-Type", "")
        except Exception as e:  # the dev server isn't running, the network is down
            body, status, ctype = f"proxy error: {e}".encode(), 502, "text/plain"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/traderflies" or path.startswith("/traderflies/"):
            return self.proxy(APP + self.path)
        if path.startswith("/mapi/"):
            return self.proxy(MINE + self.path[len("/mapi"):])
        local = os.path.join(ROOT, path.lstrip("/"))
        if not os.path.exists(local) and os.path.exists(local + ".html"):
            self.path = path + ".html" + self.path[len(path):]
        elif not os.path.exists(local):
            # built only by scripts/vercel-build.sh (the shared sign-in /compute/mine/web/account.js, simulation, flybook,
            # the games): borrow the live copy, or the nav's Sign in does nothing here
            return self.proxy(SITE + self.path)
        return super().do_GET()

    def do_POST(self):
        # The proxied routes are apps, not static files: without this every
        # POST from the Trader Flies working copy (or to /mapi/*, or to a
        # live-only page) got BaseHTTPRequestHandler's 501 here, while the
        # same request works on the live site. Forward body and type as-is.
        path = self.path.split("?", 1)[0]
        if path == "/traderflies" or path.startswith("/traderflies/"):
            url = APP + self.path
        elif path.startswith("/mapi/"):
            url = MINE + self.path[len("/mapi"):]
        elif not os.path.exists(os.path.join(ROOT, path.lstrip("/"))):
            url = SITE + self.path
        else:
            return self.send_error(501, "POST to a static local file")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        data = self.rfile.read(length) if length > 0 else b""
        return self.proxy(url, data=data, content_type=self.headers.get("Content-Type"))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # always the working copy
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
