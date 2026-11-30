"""관리자가 예시 영상을 구경하기에 올리는 `/v1/admin/community/featured` 검증."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.project_store import ProjectStore  # noqa: E402
from app.server import create_app  # noqa: E402
from app.storage import LocalStorageBackend  # noqa: E402
from tests.support.projects_api import (  # noqa: E402
    fake_google_verifier,
    fake_scenario_generator,
    fake_storyboard_generator,
)
from tests.support.tempdirs import temporary_directory  # noqa: E402

BEARER = {"Authorization": "Bearer adm-secret"}


class TestAdminFeaturedCommunity(unittest.TestCase):
    def _client(self, root: Path):
        settings = Settings(
            _env_file=None,
            gemini_api_key="dummy-key",
            google_client_id="client-id",
            session_secret="test-session-secret-0123456789abcdef",
            admin_emails="",
            api_bearer_token="adm-secret",
            hook_render_mode="dry_run",
            work_root=str(root / "work"),
            output_dir=str(root / "outputs"),
            db_path=str(root / "napda.db"),
        )
        store = ProjectStore(settings.db_path)
        storage = LocalStorageBackend(root / "storage")
        app = create_app(
            settings,
            project_store=store,
            storage=storage,
            google_token_verifier=fake_google_verifier,
            scenario_generator=fake_scenario_generator,
            storyboard_generator=fake_storyboard_generator,
        )
        return TestClient(app), store, root / "storage"

    def _body(self, **over):
        body = {
            "product_name": "틈새 스펀지 블록",
            "hook_type": "B",
            "hook_title": "만년필 펜촉의 가느다란 홈",
            "caption": "물기를 싹 잡는 틈새 스펀지 블록",
            "video_key": "featured/v1/master_with_cover.mp4",
            "thumbnail_key": "featured/v1/cover.png",
        }
        body.update(over)
        return body

    def test_featured_video_appears_in_feed_without_expiry(self) -> None:
        with temporary_directory() as tmp:
            root = Path(tmp)
            client, store, storage_root = self._client(root)
            (storage_root / "featured/v1").mkdir(parents=True)
            (storage_root / "featured/v1/master_with_cover.mp4").write_bytes(b"mp4")
            (storage_root / "featured/v1/cover.png").write_bytes(b"png")

            res = client.post("/v1/admin/community/featured", json=self._body(), headers=BEARER)
            self.assertEqual(res.status_code, 201, res.text)
            pid = res.json()["project_id"]

            feed = client.get("/v1/community/videos").json()["items"]
            self.assertEqual(len(feed), 1)
            item = feed[0]
            self.assertEqual(item["project_id"], pid)
            self.assertEqual(item["creator_name"], "냅다 예시")
            self.assertEqual(item["hook_type"], "B")
            self.assertEqual(item["title"], "만년필 펜촉의 가느다란 홈")
            self.assertEqual(item["caption"], "물기를 싹 잡는 틈새 스펀지 블록")
            self.assertTrue(item["video_url"])
            self.assertTrue(item["thumbnail_url"])

            expires = datetime.fromisoformat(store.get_project(pid)["expires_at"])
            self.assertGreater(expires, datetime.now(timezone.utc) + timedelta(days=365))

    def test_missing_object_is_rejected(self) -> None:
        with temporary_directory() as tmp:
            client, _, _ = self._client(Path(tmp))
            res = client.post("/v1/admin/community/featured", json=self._body(), headers=BEARER)
            self.assertEqual(res.status_code, 400, res.text)
            self.assertEqual(client.get("/v1/community/videos").json()["items"], [])

    def test_requires_admin(self) -> None:
        with temporary_directory() as tmp:
            client, _, _ = self._client(Path(tmp))
            res = client.post("/v1/admin/community/featured", json=self._body())
            self.assertIn(res.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
