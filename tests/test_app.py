import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import app

SAMPLE = {
    "ping": {"jitter": 0.5, "latency": 8.0},
    "download": {"bandwidth": 117_500_000},
    "upload": {"bandwidth": 12_500_000},
    "server": {"name": "Example ISP", "location": "Denver, CO"},
}


def result(n):
    return {"download": n, "upload": n, "ping": n, "jitter": n, "server": "s"}


def wait(batch):
    deadline = time.time() + 5
    while batch.status()["running"]:
        assert time.time() < deadline, "batch did not finish"
        time.sleep(0.01)
    return batch.status()


class RunTest(unittest.TestCase):
    def cli(self, script, **kwargs):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d, "speedtest")
            exe.write_text("#!/bin/sh\n" + script)
            exe.chmod(0o755)
            with mock.patch.dict(os.environ, PATH=f"{d}:{os.environ['PATH']}"):
                return app.run_test(**kwargs)

    def test_converts_bytes_per_second_to_mbps(self):
        r = self.cli(f"echo '{json.dumps(SAMPLE)}'")
        self.assertEqual((r["download"], r["upload"], r["ping"]), (940, 100, 8))

    def test_failures_are_reported(self):
        self.assertEqual(self.cli("echo 'no network' >&2; exit 2"), {"error": "no network"})
        self.assertEqual(self.cli("""echo '{"type":"log","message":"No config"}' >&2; exit 2"""),
                         {"error": "No config"})
        self.assertEqual(self.cli("exit 3"), {"error": "exit code 3"})
        self.assertIn("error", self.cli("echo garbage"))
        self.assertIn("timed out", self.cli("exec sleep 5", timeout=0.2)["error"])


class BatchTest(unittest.TestCase):
    def test_ten_runs_averaged(self):
        values = iter(range(1, 11))
        b = app.Batch(10, 0, lambda: result(next(values)))
        b.start()
        s = wait(b)
        self.assertEqual(len(s["results"]), 10)
        self.assertEqual(s["average"]["download"], 5.5)

    def test_failed_runs_do_not_lower_the_average(self):
        self.assertEqual(app.average([result(100), {"error": "x"}])["download"], 100)
        self.assertIsNone(app.average([{"error": "x"}]))

    def test_http_start_and_no_overlap(self):
        gate = threading.Event()
        b = app.Batch(1, 0, lambda: gate.wait(5) and result(1))
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(b))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(headers):
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/api/run", method="POST", headers=headers)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                with e:
                    return e.code

        self.assertEqual(post({}), 403)
        self.assertEqual(post({"X-Speedtest": "1"}), 202)
        self.assertEqual(post({"X-Speedtest": "1"}), 409)
        gate.set()
        self.assertEqual(len(wait(b)["results"]), 1)


if __name__ == "__main__":
    unittest.main()
