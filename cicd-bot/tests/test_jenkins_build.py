"""Runs jenkins-build.sh against a fake Jenkins. Usage: python3 cicd-bot/tests/test_jenkins_build.py"""
import base64, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT = Path(__file__).resolve().parents[1] / "skills/jenkins/scripts/jenkins-build.sh"
AUTH = "Basic " + base64.b64encode(b"dev:tok").decode()
LOG = [b"Started\n", b"[Pipeline] stage (test)\n", b"boom\nFinished: X\n"]


class Fake(BaseHTTPRequestHandler):
    result = "FAILURE"
    calls = []

    def log_message(self, *a):
        pass

    def send(self, code, body=b"", headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        assert self.headers["Authorization"] == AUTH
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        Fake.calls.append((self.path, parse_qs(body)))
        self.send(201, headers=[("Location", f"http://{self.headers['Host']}/queue/item/7/")])

    def do_GET(self):
        assert self.headers["Authorization"] == AUTH
        u = urlparse(self.path)
        Fake.calls.append((u.path, None))
        polls = sum(1 for p, _ in Fake.calls if p == u.path)
        if u.path == "/queue/item/7/api/json":
            body = '{"why":"Waiting for next available executor"}' if polls < 2 else \
                f'{{"executable":{{"url":"http://{self.headers["Host"]}/job/app/42/"}}}}'
            return self.send(200, body.encode())
        if u.path == "/job/app/42/logText/progressiveText":
            start = int(parse_qs(u.query)["start"][0])
            sizes = [sum(len(c) for c in LOG[: i + 1]) for i in range(len(LOG))]
            i = sizes.index(next(s for s in sizes if s > start)) if start < sizes[-1] else len(LOG) - 1
            chunk = b"".join(LOG)[start: sizes[i]]
            hdrs = [("X-Text-Size", str(sizes[i]))] + ([("X-More-Data", "true")] if i < len(LOG) - 1 else [])
            return self.send(200, chunk, hdrs)
        if u.path == "/job/app/42/api/json":
            return self.send(200, b'{"result":null}' if polls < 2 else f'{{"result":"{Fake.result}"}}'.encode())
        self.send(404)


def run(*args):
    env = dict(os.environ, JENKINS_USER="dev", JENKINS_TOKEN="tok", JENKINS_POLL="0", TMPDIR=tmp)
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=30)


srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
tmp = tempfile.mkdtemp()

# Trigger with parameters, build fails.
r = run(f"{base}/job/app/", "ENV=dev", "NOTE=a b&c=d")
assert r.returncode == 1, r
assert ("/job/app/buildWithParameters", {"ENV": ["dev"], "NOTE": ["a b&c=d"]}) in Fake.calls, Fake.calls
assert "waiting: Waiting for next available executor" in r.stdout, r.stdout
assert "result: FAILURE" in r.stdout and "boom" in r.stdout, r.stdout
log = next(l.split(": ", 1)[1] for l in r.stdout.splitlines() if l.startswith("log: "))
assert Path(log).read_bytes() == b"".join(LOG)

# No parameters uses /build; SUCCESS exits 0 and prints no tail.
Fake.calls, Fake.result = [], "SUCCESS"
r = run(f"{base}/job/app")
assert r.returncode == 0 and ("/job/app/build", {}) in Fake.calls, (r, Fake.calls)
assert "--- last" not in r.stdout

# Attach to an existing build; UNSTABLE exits 2.
Fake.calls, Fake.result = [], "UNSTABLE"
r = run("--follow", f"{base}/job/app/42/")
assert r.returncode == 2 and "started:" in r.stdout and not any(p.endswith("build") for p, _ in Fake.calls), r

srv.shutdown()
print("ok")
