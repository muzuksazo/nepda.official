"""내 영상 지우기: DELETE /v1/projects/{id} (2026-11-29)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.auth import AuthenticatedUser, SESSION_COOKIE_NAME, issue_session_token  # noqa: E402
from app.config import Settings  # noqa: E402
from app.project_store import ProjectStore  # noqa: E402
from app.server import create_app  # noqa: E402
from app.storage import LocalStorageBackend  # noqa: E402
from tests.support.projects_api import fake_google_verifier, fake_scenario_generator  # noqa: E402
from tests.support.tempdirs import temporary_directory  # noqa: E402


class TestProjectDelete(unittest.TestCase):
    def _setup(self, root: Path):
        settings = Settings(
            _env_file=None,
            gemini_api_key="dummy-key",
            google_client_id="client-id",
            session_secret="test-session-secret-0123456789abcdef",
            hook_render_mode="dry_run",
            credits_per_video=12,
            initial_free_videos=0,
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
        )
        return app, settings, store, storage

    def _client_for(self, app, settings, store, user_id: str) -> TestClient:
        user = AuthenticatedUser(user_id=user_id, email=f"{user_id}@gmail.com", name=user_id)
        store.upsert_user(user)
        client = TestClient(app)
        tok, _ = issue_session_token(user, settings.session_secret)
        client.cookies.set(SESSION_COOKIE_NAME, tok)
        return client

    def test_deleting_a_project_does_not_reset_the_daily_render_quota(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            _app, _settings, store, _storage = self._setup(root)
            user = AuthenticatedUser(user_id="u-quota", email="u-quota@gmail.com", name="u-quota")
            store.upsert_user(user)
            store.create_project(
                project_id="prj_quota",
                user_id="u-quota",
                flow_mode="guide_first",
                product={"name": "스펀지", "category": "living", "verified_facts": ["물기 흡수"]},
                selected_types=["A"],
            )
            store.record_render_usage("u-quota", "prj_quota", "job_quota_1")
            self.assertEqual(store.count_user_renders_today("u-quota"), 1)

            store.delete_project_cascade("prj_quota")

            self.assertIsNone(store.get_project("prj_quota"))
            self.assertEqual(store.count_user_renders_today("u-quota"), 1)

    def test_free_scenarios_are_capped_per_project_before_any_model_call(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            app, settings, store, _storage = self._setup(root)
            settings.max_scenarios_per_project = 2
            client = self._client_for(app, settings, store, "u-cap")
            created = client.post(
                "/v1/projects",
                json={
                    "product": {"name": "스펀지", "category": "living", "verified_facts": ["물기 흡수"]},
                    "selected_types": ["A"],
                    "flow_mode": "guide_first",
                },
            )
            self.assertEqual(created.status_code, 201, created.text)
            pid = created.json()["project_id"]

            for _ in range(2):
                ok = client.post(f"/v1/projects/{pid}/scenarios", json={"types": ["A"], "count": 1})
                self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(len(store.list_scenarios(pid)), 2)

            blocked = client.post(f"/v1/projects/{pid}/scenarios", json={"types": ["A"], "count": 1})
            self.assertEqual(blocked.status_code, 429, blocked.text)
            self.assertIn("SCENARIO_LIMIT_REACHED", blocked.text)
            self.assertEqual(len(store.list_scenarios(pid)), 2)

            # 한 번에 여러 개를 요청해 상한을 넘기는 것도 막는다
            burst = client.post(f"/v1/projects/{pid}/scenarios", json={"types": ["A", "B", "C"], "count": 5})
            self.assertEqual(burst.status_code, 429, burst.text)

    def test_storyboard_is_drawn_once_per_scenario_and_then_reused(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                google_client_id="client-id",
                session_secret="test-session-secret-0123456789abcdef",
                hook_render_mode="dry_run",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
            )
            store = ProjectStore(settings.db_path)
            calls: list[str] = []

            def counting_storyboard(project, scenario, visual_style):
                calls.append(scenario["scenario_id"])
                return [
                    {"beat_order": 1, "image_url": f"https://cdn.example.com/{scenario['scenario_id']}/f1.png", "caption": "장면 1"}
                ]

            app = create_app(
                settings,
                project_store=store,
                storage=LocalStorageBackend(root / "storage"),
                google_token_verifier=fake_google_verifier,
                scenario_generator=fake_scenario_generator,
                storyboard_generator=counting_storyboard,
            )
            client = self._client_for(app, settings, store, "u-sb")
            pid = client.post(
                "/v1/projects",
                json={
                    "product": {"name": "스펀지", "category": "living", "verified_facts": ["물기 흡수"]},
                    "selected_types": ["A"],
                    "flow_mode": "guide_first",
                },
            ).json()["project_id"]
            sid = client.post(f"/v1/projects/{pid}/scenarios", json={"types": ["A"], "count": 1}).json()["scenarios"][-1][
                "scenario_id"
            ]

            first = client.post(f"/v1/projects/{pid}/scenarios/{sid}/storyboard", json={"visual_style": "default"})
            self.assertEqual(first.status_code, 200, first.text)
            again = client.post(f"/v1/projects/{pid}/scenarios/{sid}/storyboard", json={"visual_style": "default"})
            self.assertEqual(again.status_code, 200, again.text)

            self.assertEqual(calls, [sid])
            self.assertEqual(again.json()["frames"], first.json()["frames"])

    def test_owner_deletes_finished_project_and_its_files(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            app, settings, store, storage = self._setup(root)
            client = self._client_for(app, settings, store, "usr_owner")
            proj = store.create_project(
                "prj_del_done", "usr_owner", product={"name": "스펀지", "verified_facts": ["가볍다"]},
                selected_types=["B"], flow_mode="guide_first",
            )
            key = "uploads/usr_owner/prj_del_done/shot_01.mp4"
            (root / "storage" / key).parent.mkdir(parents=True, exist_ok=True)
            (root / "storage" / key).write_bytes(b"clip")
            store.update_project(proj["project_id"], uploads={"clips": [{"shot_no": 1, "object_key": key}]})
            work = root / "work" / proj["project_id"]
            work.mkdir(parents=True)
            (work / "a.txt").write_text("x", encoding="utf-8")

            other = self._client_for(app, settings, store, "usr_other")
            self.assertEqual(other.delete(f"/v1/projects/{proj['project_id']}").status_code, 404)  # 남의 영상은 못 지운다

            resp = client.delete(f"/v1/projects/{proj['project_id']}")
            self.assertEqual(resp.status_code, 204, resp.text)
            self.assertIsNone(store.get_project(proj["project_id"]))
            self.assertFalse((root / "storage" / key).exists())
            self.assertFalse(work.exists())
            self.assertEqual(client.delete(f"/v1/projects/{proj['project_id']}").status_code, 404)

    def test_deleting_a_running_project_cancels_and_refunds_first(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            app, settings, store, _storage = self._setup(root)
            client = self._client_for(app, settings, store, "usr_run")
            store.refund_wallet_credits("usr_run", 12)
            self.assertTrue(store.deduct_wallet_credits("usr_run", 12))
            proj = store.create_project(
                "prj_del_run", "usr_run", product={"name": "타이머", "verified_facts": ["60분형"]},
                selected_types=["C"], flow_mode="guide_first",
            )
            job_store = app.state.store
            job_store.create_job(
                "job_del_run", proj["project_id"], {"pipeline": "hookpipe"}, status="RUNNING",
                stage="HOOK:CLIP 1/2", deducted_credits=12, refunded_credits=0,
            )
            store.update_project(proj["project_id"], status="RENDERING", latest_job_id="job_del_run")

            resp = client.delete(f"/v1/projects/{proj['project_id']}")
            self.assertEqual(resp.status_code, 204, resp.text)
            self.assertIsNone(store.get_project(proj["project_id"]))
            self.assertEqual(job_store.get_job("job_del_run")["status"], "CANCELED")
            wallet = store.get_or_create_wallet("usr_run", default_free_videos=0)
            self.assertEqual(wallet["credits"], 12)


if __name__ == "__main__":
    unittest.main()
