"""관리자가 예시 영상을 구경하기에 올리는 `/v1/admin/community/featured` 검증."""

from __future__ import annotations

import base64
import json
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.auth import AuthenticatedUser  # noqa: E402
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


def _key_of(url: str) -> str:
    """로컬 저장소의 /v1/media/<base64 payload>.<sig> 주소에서 객체 키를 꺼낸다."""
    payload = url.rsplit("/", 1)[-1].split(".", 1)[0]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["k"]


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
            Image.new("RGB", (1080, 1920), (200, 30, 80)).save(storage_root / "featured/v1/cover.png")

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
            self.assertEqual(_key_of(item["thumbnail_url"]), "featured/v1/cover_card.webp")
            with Image.open(storage_root / "featured/v1/cover_card.webp") as card:
                self.assertEqual(card.size, (720, 1280))

            expires = datetime.fromisoformat(store.get_project(pid)["expires_at"])
            self.assertGreater(expires, datetime.now(timezone.utc) + timedelta(days=365))

    def test_featured_video_can_be_hidden(self) -> None:
        with temporary_directory() as tmp:
            root = Path(tmp)
            client, store, storage_root = self._client(root)
            (storage_root / "featured/v1").mkdir(parents=True)
            (storage_root / "featured/v1/master_with_cover.mp4").write_bytes(b"mp4")
            Image.new("RGB", (1080, 1920)).save(storage_root / "featured/v1/cover.png")
            pid = client.post("/v1/admin/community/featured", json=self._body(), headers=BEARER).json()["project_id"]
            store.create_project("prj_user", "someone", product={"name": "x"}, selected_types=["A"], flow_mode="x")

            self.assertEqual(client.delete("/v1/admin/community/featured/prj_user", headers=BEARER).status_code, 404)
            self.assertEqual(client.delete(f"/v1/admin/community/featured/{pid}").status_code, 401)
            res = client.delete(f"/v1/admin/community/featured/{pid}", headers=BEARER)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(client.get("/v1/community/videos").json()["items"], [])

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

    def test_existing_public_project_gets_card_thumbnail_lazily(self) -> None:
        with temporary_directory() as tmp:
            root = Path(tmp)
            client, store, storage_root = self._client(root)
            (storage_root / "old").mkdir(parents=True)
            Image.new("RGB", (1080, 1920), (10, 120, 200)).save(storage_root / "old/cover.png")
            (storage_root / "old/master.mp4").write_bytes(b"mp4")
            store.upsert_user(AuthenticatedUser(user_id="u1", email="u1@x.io", name="사장", picture=None))
            store.create_project("prj_old", "u1", product={"name": "컵"}, selected_types=["A"], flow_mode="x")
            store.update_project(
                "prj_old",
                status="DELIVERABLE_READY",
                thumbnail={"object_key": "old/cover.png", "video_with_cover_key": "old/master.mp4"},
            )
            store.set_project_public("prj_old", True)
            before = store.get_project("prj_old")["updated_at"]

            first = client.get("/v1/community/videos").json()["items"][0]
            self.assertEqual(_key_of(first["thumbnail_url"]), "old/cover.png")  # 아직 없으면 원본

            for _ in range(50):
                if (store.get_project("prj_old")["thumbnail"] or {}).get("card_key"):
                    break
                time.sleep(0.05)
            second = client.get("/v1/community/videos").json()["items"][0]
            self.assertEqual(_key_of(second["thumbnail_url"]), "old/cover_card.webp")
            self.assertEqual(store.get_project("prj_old")["updated_at"], before)  # 피드 순서 유지


if __name__ == "__main__":
    unittest.main()
