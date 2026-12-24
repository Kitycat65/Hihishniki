import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class PublicHostGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def detach_app():
            names = [name for name in sys.modules if name == "app" or name.startswith("app.")]
            return {name: sys.modules.pop(name) for name in names}

        previous = detach_app()
        cls.addClassCleanup(sys.modules.update, previous)
        cls.addClassCleanup(detach_app)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = patch.dict(
            os.environ,
            STORAGE_DIR=cls.tmp.name,
            CASE_ZIP_PATH=str(Path(cls.tmp.name) / "unused.zip"),
        )
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)

        from app.database import engine
        cls.addClassCleanup(engine.dispose)

        from agent.editors import TestEditor
        from app.moderator import create_app

        cls.default_app = create_app(TestEditor(), "secret-token-for-public-host-test", port=8786)
        cls.public_app = create_app(
            TestEditor(),
            "secret-token-for-public-host-test",
            port=8786,
            allowed_hosts=["192.168.0.43:8786", "*.trycloudflare.com"],
        )

    def test_default_app_blocks_non_loopback_host(self):
        with TestClient(self.default_app, base_url="http://192.168.0.43:8786") as client:
            res = client.get("/api/projects/open-city", headers={"x-mvp": "secret-token-for-public-host-test"})
            self.assertEqual(res.status_code, 403)

    def test_public_host_accepts_lan_ip_and_wildcard_subdomain(self):
        with TestClient(self.public_app, base_url="http://192.168.0.43:8786") as lan_client:
            res_lan = lan_client.get(
                "/api/projects/open-city",
                headers={
                    "x-mvp": "secret-token-for-public-host-test",
                    "Origin": "http://192.168.0.43:8786",
                },
            )
            self.assertEqual(res_lan.status_code, 200)

        with TestClient(self.public_app, base_url="https://demo-site-123.trycloudflare.com") as cf_client:
            res_cf = cf_client.get(
                "/api/projects/open-city",
                headers={
                    "x-mvp": "secret-token-for-public-host-test",
                    "Origin": "https://demo-site-123.trycloudflare.com",
                },
            )
            self.assertEqual(res_cf.status_code, 200)

    def test_public_host_rejects_evil_host_multilevel_wildcard_and_cross_origin(self):
        with TestClient(self.public_app, base_url="https://evil.example.com") as evil_client:
            self.assertEqual(
                evil_client.get(
                    "/api/projects/open-city",
                    headers={"x-mvp": "secret-token-for-public-host-test"},
                ).status_code,
                403,
            )

        with TestClient(self.public_app, base_url="https://a.b.trycloudflare.com") as nested_client:
            self.assertEqual(
                nested_client.get(
                    "/api/projects/open-city",
                    headers={"x-mvp": "secret-token-for-public-host-test"},
                ).status_code,
                403,
            )

        with TestClient(self.public_app, base_url="https://demo-site-123.trycloudflare.com") as cf_client:
            self.assertEqual(
                cf_client.get(
                    "/api/projects/open-city",
                    headers={
                        "x-mvp": "secret-token-for-public-host-test",
                        "Origin": "https://evil.example.com",
                    },
                ).status_code,
                403,
            )


if __name__ == "__main__":
    unittest.main()
