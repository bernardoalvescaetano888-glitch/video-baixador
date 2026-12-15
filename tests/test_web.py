import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from app.web import Handler


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str):
        return urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}{path}", timeout=5
        )

    def test_page_is_served(self) -> None:
        with self._get("/") as response:
            body = response.read().decode("utf-8")
        self.assertEqual(response.status, 200)
        self.assertIn("Video Baixador", body)
        self.assertIn("viewport", body)

    def test_health(self) -> None:
        with self._get("/api/health") as response:
            data = json.loads(response.read())
        self.assertTrue(data["ok"])

    def test_state(self) -> None:
        with self._get("/api/state?since=0") as response:
            data = json.loads(response.read())
        self.assertIn("status", data)
        self.assertIn("progress", data)
        self.assertIn("logs", data)


if __name__ == "__main__":
    unittest.main()
