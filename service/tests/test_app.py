import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from app import create_server


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def get_json(self, path):
        with urllib.request.urlopen(self.base_url + path, timeout=2) as response:
            return response.status, json.loads(response.read())

    def test_root_uses_environment(self):
        with tempfile.TemporaryDirectory() as config_dir, patch.dict(
            os.environ,
            {"APP_NAME": "from-env", "VERSION": "2.4.1", "CONFIG_DIR": config_dir},
            clear=False,
        ):
            status, payload = self.get_json("/")
        self.assertEqual(status, 200)
        self.assertEqual(payload["app"], "from-env")
        self.assertEqual(payload["version"], "2.4.1")
        self.assertTrue(payload["pod"])

    def test_projected_config_files_update_without_restart(self):
        with tempfile.TemporaryDirectory() as config_dir, patch.dict(
            os.environ,
            {"APP_NAME": "from-env", "VERSION": "1.0.0", "CONFIG_DIR": config_dir},
            clear=False,
        ):
            Path(config_dir, "APP_NAME").write_text("from-configmap\n", encoding="utf-8")
            Path(config_dir, "VERSION").write_text("9.9.9\n", encoding="utf-8")
            _, payload = self.get_json("/")
            self.assertEqual(payload["app"], "from-configmap")
            self.assertEqual(payload["version"], "9.9.9")

            Path(config_dir, "APP_NAME").write_text("patched-name\n", encoding="utf-8")
            _, patched = self.get_json("/")
            self.assertEqual(patched["app"], "patched-name")

    def test_health_and_not_found(self):
        status, payload = self.get_json("/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"status": "ok"})
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(self.base_url + "/missing", timeout=2)
        self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
