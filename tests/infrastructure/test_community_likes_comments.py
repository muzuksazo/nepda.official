"""구경하기 좋아요·댓글이 서버에 저장되고 다시 열어도 남는지 검증."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.auth import SESSION_COOKIE_NAME, AuthenticatedUser, issue_session_token  # noqa: E402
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

SECRET = "test-session-secret-0123456789abcdef"


class TestCommunityLikesComments(unittest.TestCase):
    def _app(self, root: Path):
        settings = Settings(
            _env_file=None,
            gemini_api_key="dummy-key",
            google_client_id="client-id",
            session_secret=SECRET,
            hook_render_mode="dry_run",
            work_root=str(root / "work"),
            output_dir=str(root / "outputs"),
            db_path=str(root / "napda.db"),
        )
        store = ProjectStore(settings.db_path)
        app = create_app(
            settings,
            project_store=store,
            storage=LocalStorageBackend(root / "storage"),
            google_token_verifier=fake_google_verifier,
            scenario_generator=fake_scenario_generator,
            storyboard_generator=fake_storyboard_generator,
        )
        store.upsert_user(AuthenticatedUser(user_id="owner", email="o@x.io", name="사장", picture=None))
        store.create_project("prj_pub", "owner", product={"name": "컵"}, selected_types=["A"], flow_mode="x")
        store.set_project_public("prj_pub", True)
        store.create_project("prj_priv", "owner", product={"name": "숨김"}, selected_types=["A"], flow_mode="x")
        return app, store

    @staticmethod
    def _client(app, uid: str | None) -> TestClient:
        c = TestClient(app)
        if uid:
            tok, _ = issue_session_token(
                AuthenticatedUser(user_id=uid, email=f"{uid}@x.io", name=f"이름{uid}", picture=None), SECRET, ttl_days=1
            )
            c.cookies.set(SESSION_COOKIE_NAME, tok)
        return c

    def _feed_item(self, client: TestClient) -> dict:
        return client.get("/v1/community/videos").json()["items"][0]

    def test_like_is_saved_per_user_and_survives_reload(self) -> None:
        with temporary_directory() as tmp:
            app, _ = self._app(Path(tmp))
            a, b, anon = self._client(app, "a"), self._client(app, "b"), self._client(app, None)

            r = a.put("/v1/community/videos/prj_pub/like", json={"liked": True})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json(), {"project_id": "prj_pub", "is_liked": True, "like_count": 1})
            a.put("/v1/community/videos/prj_pub/like", json={"liked": True})  # 두 번 눌러도 1
            b.put("/v1/community/videos/prj_pub/like", json={"liked": True})

            self.assertEqual(self._feed_item(a)["like_count"], 2)
            self.assertTrue(self._feed_item(a)["is_liked"])
            self.assertFalse(self._feed_item(anon)["is_liked"])

            a.put("/v1/community/videos/prj_pub/like", json={"liked": False})
            item = self._feed_item(a)
            self.assertEqual(item["like_count"], 1)
            self.assertFalse(item["is_liked"])

    def test_like_requires_login_and_public_video(self) -> None:
        with temporary_directory() as tmp:
            app, _ = self._app(Path(tmp))
            self.assertEqual(
                self._client(app, None).put("/v1/community/videos/prj_pub/like", json={"liked": True}).status_code, 401
            )
            self.assertEqual(
                self._client(app, "a").put("/v1/community/videos/prj_priv/like", json={"liked": True}).status_code, 404
            )

    def test_comments_saved_listed_and_only_author_can_delete(self) -> None:
        with temporary_directory() as tmp:
            app, _ = self._app(Path(tmp))
            a, b, anon = self._client(app, "a"), self._client(app, "b"), self._client(app, None)

            r = a.post("/v1/community/videos/prj_pub/comments", json={"text": "  좋네요  ", "author_name": "냅다곰<b>"})
            self.assertEqual(r.status_code, 201, r.text)
            cid = r.json()["id"]
            self.assertEqual(r.json()["text"], "좋네요")
            self.assertEqual(r.json()["author_name"], "냅다곰b")
            self.assertTrue(r.json()["is_mine"])
            b.post("/v1/community/videos/prj_pub/comments", json={"text": "저도요"})

            listed = anon.get("/v1/community/videos/prj_pub/comments").json()["items"]
            self.assertEqual([c["text"] for c in listed], ["좋네요", "저도요"])
            self.assertEqual(listed[1]["author_name"], "이름b")
            self.assertFalse(any(c["is_mine"] for c in listed))
            self.assertEqual(self._feed_item(anon)["comment_count"], 2)

            self.assertEqual(b.delete(f"/v1/community/videos/prj_pub/comments/{cid}").status_code, 404)
            self.assertEqual(a.delete(f"/v1/community/videos/prj_pub/comments/{cid}").status_code, 204)
            self.assertEqual(self._feed_item(anon)["comment_count"], 1)

    def test_empty_comment_rejected(self) -> None:
        with temporary_directory() as tmp:
            app, _ = self._app(Path(tmp))
            a = self._client(app, "a")
            self.assertEqual(a.post("/v1/community/videos/prj_pub/comments", json={"text": "   "}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
