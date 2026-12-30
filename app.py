"""Runs a batch of internet speed tests and serves the results and their average."""
import json
import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

METRICS = ("download", "upload", "ping", "jitter")
PAGE = Path(__file__).with_name("index.html")


def log(message):
    print(message, flush=True)


def parse(output):
    """Turn the Ookla CLI's JSON into Mbps / ms figures."""
    data = json.loads(output)
    return {
        # The CLI reports bandwidth in bytes per second.
        "download": data["download"]["bandwidth"] * 8 / 1e6,
        "upload": data["upload"]["bandwidth"] * 8 / 1e6,
        "ping": data["ping"]["latency"],
        "jitter": data["ping"]["jitter"],
        "server": f'{data["server"]["name"]}, {data["server"]["location"]}',
    }


def error_text(output):
    """The last line of the CLI's error output, unwrapped if it is a JSON log entry."""
    last = (output.strip().splitlines() or [""])[-1]
    try:
        return str(json.loads(last)["message"])
    except (ValueError, KeyError, TypeError):
        return last


def run_test(server_id="", timeout=180):
    """Run one test. Failures come back as {"error": ...} so the batch goes on."""
    cmd = ["speedtest", "--accept-license", "--accept-gdpr", "--format=json"]
    if server_id:
        cmd.append(f"--server-id={server_id}")
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if done.returncode:
            return {"error": error_text(done.stderr or done.stdout) or f"exit code {done.returncode}"}
        return parse(done.stdout)
    except subprocess.TimeoutExpired:
        return {"error": f"timed out after {timeout} s"}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def average(results):
    """Mean of the successful tests, or None if there were none."""
    good = [r for r in results if "error" not in r]
    if not good:
        return None
    return {m: sum(r[m] for r in good) / len(good) for m in METRICS}


def describe(r):
    return (f'down {r["download"]:.1f} Mbps | up {r["upload"]:.1f} Mbps | '
            f'ping {r["ping"]:.1f} ms | jitter {r["jitter"]:.1f} ms')


class Batch:
    def __init__(self, runs, pause, test):
        self.runs, self.pause, self.test = runs, pause, test
        self.lock = threading.Lock()
        self.running = False
        self.finished = None
        self.results = []

    def start(self):
        """Start a batch in the background; False if one is already running."""
        with self.lock:
            if self.running:
                return False
            self.running, self.finished, self.results = True, None, []
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self):
        try:
            log(f"Starting {self.runs} speed tests")
            for i in range(1, self.runs + 1):
                result = self.test()
                with self.lock:
                    self.results.append(result)
                text = f'FAILED: {result["error"]}' if "error" in result else describe(result)
                log(f"Test {i}/{self.runs}: {text}")
                if i < self.runs:
                    time.sleep(self.pause)
            good = sum("error" not in r for r in self.results)
            avg = average(self.results)
            log(f"AVERAGE ({good} of {self.runs} tests): {describe(avg)}" if avg
                else "All tests failed, no average")
        finally:
            with self.lock:
                self.running, self.finished = False, time.time()

    def status(self):
        with self.lock:
            return {"running": self.running, "finished": self.finished, "runs": self.runs,
                    "results": list(self.results), "average": average(self.results)}


def make_handler(batch):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/status":
                self.reply(200, json.dumps(batch.status()).encode())
            else:
                self.reply(404, b"{}")

        def do_POST(self):
            if self.path != "/api/run":
                self.reply(404, b"{}")
            elif self.headers.get("X-Speedtest") != "1":
                # Other websites cannot send this header, so they cannot start tests.
                self.reply(403, b"{}")
            else:
                self.reply(202 if batch.start() else 409, b"{}")

        def log_message(self, *args):
            pass  # keep the container log to test results only

    return Handler


def main():
    server_id = os.environ.get("SERVER_ID", "").strip()
    batch = Batch(max(1, int(os.environ.get("RUNS", "10"))),
                  max(0.0, float(os.environ.get("PAUSE_SECONDS", "5"))),
                  lambda: run_test(server_id))
    server = ThreadingHTTPServer(("", 8080), make_handler(batch))
    if os.environ.get("RUN_ON_START", "true").lower() == "true":
        batch.start()
    server.serve_forever()


if __name__ == "__main__":
    main()
