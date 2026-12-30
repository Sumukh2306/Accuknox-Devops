import contextlib
import http.server
import io
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app_health  # noqa: E402
import system_health  # noqa: E402


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(int(self.path.strip("/")))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


class AppHealthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_2xx_is_up(self):
        self.assertTrue(app_health.check(f"{self.base}/200", 2)[0])

    def test_error_statuses_are_down(self):
        for status in (404, 500, 503):
            up, detail, _ = app_health.check(f"{self.base}/{status}", 2)
            self.assertFalse(up)
            self.assertEqual(detail, f"HTTP {status}")

    def test_no_server_is_down(self):
        self.assertFalse(app_health.check("http://127.0.0.1:1", 2)[0])

    def test_malformed_url_is_down(self):
        self.assertFalse(app_health.check("not-a-url", 2)[0])

    def test_exit_status(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(app_health.main([f"{self.base}/200"]), 0)
            self.assertEqual(app_health.main([f"{self.base}/200", f"{self.base}/500"]), 1)


class SystemHealthTest(unittest.TestCase):
    def proc(self, files):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        for name, text in files.items():
            path = pathlib.Path(root.name, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return root.name

    def test_cpu(self):
        proc = self.proc({"stat": "cpu 10 0 10 70 10 0 0 0 5 0\n"})
        self.assertEqual(system_health.cpu_times(proc), (80, 100))
        self.assertAlmostEqual(system_health.cpu_percent((80, 100), (100, 200)), 80.0)

    def test_memory(self):
        proc = self.proc({"meminfo": "MemTotal: 1000 kB\nMemAvailable: 250 kB\n"})
        self.assertAlmostEqual(system_health.memory_percent(proc), 75.0)

    def test_processes(self):
        proc = self.proc({"7/status": "Name:\tsleep\nState:\tZ (zombie)\n",
                          "self/status": "Name:\tignored\n"})
        self.assertEqual(system_health.processes(proc), [(7, "sleep", "Z", 0)])


if __name__ == "__main__":
    unittest.main()
