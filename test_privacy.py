import os
import unittest
from unittest.mock import patch
from runpy import run_path
from pathlib import Path


class PrivacyTests(unittest.TestCase):
    def load(self, **env):
        with patch.dict(os.environ, env, clear=True):
            return run_path(str(Path(__file__).with_name("server.py")), run_name="server")

    def test_no_private_defaults(self):
        app = self.load()
        with patch.dict(os.environ, {}, clear=True), patch("urllib.request.urlopen") as http:
            self.assertIsNone(app["fetch_battery"]())
            self.assertIsNone(app["fetch_bal"]())
            http.assert_not_called()
        self.assertEqual({row[0] for row in app["NET_SITES"]},
                         {"net_google", "net_github", "net_baidu", "net_deepseek"})

    def test_local_configuration(self):
        app = self.load(FUNNYCOO_DEVICE_ID="test-device", FUNNYCOO_DEVICE_PASSWORD="test-only",
                        NET_HOME_URL="https://example.org", LAYOUT_FILE="test.json")
        self.assertEqual(app["FUNNYCOO_DEV"], "test-device")
        self.assertEqual(app["FUNNYCOO_PW"], "test-only")
        self.assertEqual(app["LAYOUT_FILE"], "test.json")
        self.assertIn("https://example.org", [row[2] for row in app["NET_SITES"]])
