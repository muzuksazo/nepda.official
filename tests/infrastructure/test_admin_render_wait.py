"""어드민이 보여 주는 '사용자가 실제로 기다린 생성 시간'(만들기 시작 → 완성) 집계 테스트."""

from __future__ import annotations

import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.auth import AuthenticatedUser  # noqa: E402
from app.config import Settings  # noqa: E402
from app.project_store import ProjectStore  # noqa: E402
from app.render_wait import summarize_render_waits  # noqa: E402
from app.server import create_app  # noqa: E402
from app.store import JobStore  # noqa: E402
from tests.support.tempdirs import temporary_directory  # noqa: E402


def _settings(root: Path) -> Settings:
    return Settings(
        _env_file=None,
        gemini_api_key="dummy-key",
        session_secret="test-session-secret-32bytes-minimum",
        admin_emails="admin@napda.ai",
        api_bearer_token="adm-secret-token",
        work_root=str(root / "work"),
        output_dir=str(root / "outputs"),
        db_path=str(root / "napda.db"),
    )


def _set_times(db_path: str, job_id: str, *, created: datetime, completed: datetime | None, updated: datetime) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE jobs SET created_at = ?, completed_at = ?, updated_at = ? WHERE id = ?",
            (
                created.isoformat(),
                completed.isoformat() if completed else None,
                updated.isoformat(),
                job_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()


class TestRenderWaitStats(unittest.TestCase):
    def test_percentiles_use_real_samples_and_flag_small_sets(self) -> None:
        base = datetime(2026, 11, 1, tzinfo=timezone.utc)
        rows = [
            {
                "id": f"job_{i}",
                "project_id": "prj",
                "payload": {},
                "created_at": base.isoformat(),
                "completed_at": (base + timedelta(seconds=sec)).isoformat(),
                "approx": False,
            }
            for i, sec in enumerate([300, 360, 420, 480, 540, 600, 660, 720, 780, 1200])
        ]
        out = summarize_render_waits(rows, track_of=lambda _row: "A", outcomes={"QC_READY": 10, "FAILED": 2})
        tracks = {t["track"]: t for t in out["by_track"]}
        self.assertEqual(set(tracks), {"ALL", "A"})
        a = tracks["A"]
        self.assertEqual(a["count"], 10)
        self.assertEqual(a["median_sec"], 540.0)
        self.assertEqual(a["p90_sec"], 780.0)
        self.assertEqual(a["max_sec"], 1200.0)
        self.assertEqual(a["avg_sec"], 606.0)
        self.assertTrue(a["enough_samples"])
        self.assertEqual(out["outcomes"], {"completed": 10, "failed": 2, "canceled": 0, "in_progress": 0})

        few = summarize_render_waits(rows[:2], track_of=lambda _row: "B")
        self.assertFalse(few["by_track"][0]["enough_samples"])

    def test_completed_at_is_written_once_and_survives_later_updates(self) -> None:
        with temporary_directory() as td:
            store = JobStore(str(Path(td) / "napda.db"))
            store.create_job("job_x", "prj_x", {"pipeline": "hookpipe"})
            self.assertIsNone(store.get_job("job_x")["completed_at"])
            store.update_job("job_x", status="RUNNING", stage="HOOK")
            self.assertIsNone(store.get_job("job_x")["completed_at"])
            done = store.update_job("job_x", status="QC_READY", stage="QC_READY")
            first = done["completed_at"]
            self.assertTrue(first)
            later = store.update_job("job_x", artifacts={"pipeline": "hookpipe", "thumbnails": ["t"]})
            self.assertEqual(later["completed_at"], first)
            again = store.update_job("job_x", status="QC_READY")
            self.assertEqual(again["completed_at"], first)

    def test_admin_summary_reports_wait_by_hook_type(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            settings = _settings(root)
            projects = ProjectStore(settings.db_path)
            jobs = JobStore(settings.db_path)
            user = AuthenticatedUser(user_id="usr_wait", email="user@example.com", name="User")
            projects.upsert_user(user)
            now = datetime.now(timezone.utc)

            def add(job_id: str, hook_type: str, wait_sec: int, *, legacy: bool = False, status: str = "QC_READY") -> None:
                project_id = f"prj_{job_id}"
                projects.create_project(
                    project_id,
                    user.user_id,
                    flow_mode="guide_first",
                    product={"name": "제품", "category": "living", "verified_facts": ["특징"]},
                    selected_types=[hook_type],
                )
                scenario_id = f"scn_{job_id}"
                projects.save_scenarios(
                    project_id,
                    [{"scenario_id": scenario_id, "type": hook_type, "hook_title": "훅", "beats": []}],
                )
                jobs.create_job(job_id, project_id, {"pipeline": "hookpipe", "scenario_id": scenario_id})
                jobs.update_job(job_id, status=status, stage=status)
                created = now - timedelta(hours=1)
                finished = created + timedelta(seconds=wait_sec)
                _set_times(
                    settings.db_path,
                    job_id,
                    created=created,
                    completed=None if (legacy or status != "QC_READY") else finished,
                    updated=finished,
                )

            add("a1", "A", 480)
            add("a2", "A", 540)
            add("b1", "B", 600)
            add("b2", "B", 900, legacy=True)
            add("f1", "B", 60, status="FAILED")
            # 본편 편집 경로: 시나리오 없이 트랙 이름만 작업에 적힌 경우도 유형으로 묶인다
            jobs.create_job("job_c1", "prj_c1", {"track_archetype": "C_direct_proof"})
            jobs.update_job("job_c1", status="QC_READY", stage="QC_READY")
            _set_times(
                settings.db_path,
                "job_c1",
                created=now - timedelta(hours=2),
                completed=now - timedelta(hours=2) + timedelta(seconds=75),
                updated=now,
            )

            client = TestClient(create_app(settings, store=jobs, project_store=projects))
            res = client.get("/v1/admin/usage/summary", headers={"Authorization": "Bearer adm-secret-token"})
            self.assertEqual(res.status_code, 200, res.text)
            wait = res.json()["render_wait"]
            tracks = {t["track"]: t for t in wait["by_track"]}
            self.assertEqual(tracks["ALL"]["count"], 5)
            self.assertEqual(tracks["C"]["count"], 1)
            self.assertEqual(tracks["C"]["median_sec"], 75.0)
            self.assertNotIn("OTHER", tracks)
            self.assertEqual(tracks["A"]["count"], 2)
            self.assertEqual(tracks["A"]["median_sec"], 480.0)
            self.assertEqual(tracks["A"]["max_sec"], 540.0)
            self.assertEqual(tracks["B"]["count"], 2)
            self.assertEqual(tracks["B"]["max_sec"], 900.0)
            # 완성 시각을 따로 적기 전의 작업은 마지막 갱신 시각으로 대신하고 그 건수를 밝힌다
            self.assertEqual(tracks["B"]["approx_count"], 1)
            self.assertEqual(tracks["A"]["approx_count"], 0)
            self.assertTrue(tracks["ALL"]["enough_samples"])
            self.assertFalse(tracks["A"]["enough_samples"])
            self.assertEqual(wait["outcomes"]["completed"], 5)
            self.assertEqual(wait["outcomes"]["failed"], 1)
            self.assertEqual(len(wait["recent"]), 5)
            self.assertTrue(all(r["wait_sec"] > 0 for r in wait["recent"]))

    def test_user_estimate_uses_measured_waits_only_when_there_are_enough(self) -> None:
        from app.auth import issue_session_token
        from app.render_wait import render_estimate

        # 표본이 없으면 고정 문구
        self.assertEqual(render_estimate(None)["label"], "보통 5~10분")
        self.assertEqual(render_estimate(None)["source"], "default")

        with temporary_directory() as td:
            root = Path(td)
            settings = _settings(root)
            projects = ProjectStore(settings.db_path)
            jobs = JobStore(settings.db_path)
            user = AuthenticatedUser(user_id="usr_est", email="user@example.com", name="User")
            projects.upsert_user(user)
            now = datetime.now(timezone.utc)
            client = TestClient(create_app(settings, store=jobs, project_store=projects))
            cookies = {"napda_session": issue_session_token(user, settings.session_secret)[0]}

            def add(job_id: str, track: str, wait_sec: int, *, legacy: bool = False) -> None:
                jobs.create_job(job_id, f"prj_{job_id}", {"track_archetype": track})
                jobs.update_job(job_id, status="QC_READY", stage="QC_READY")
                created = now - timedelta(hours=3)
                finished = created + timedelta(seconds=wait_sec)
                _set_times(
                    settings.db_path, job_id, created=created, completed=None if legacy else finished, updated=finished
                )

            self.assertEqual(client.get("/v1/render-time-estimate").status_code, 401)

            # 추정(완성 시각 없는 옛 작업)만 있으면 사용자 화면에는 쓰지 않는다
            for i in range(6):
                add(f"old{i}", "B_info_hook_offset", 3000, legacy=True)
            res = client.get("/v1/render-time-estimate?hook_type=B", cookies=cookies)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["source"], "default")
            self.assertEqual(res.json()["label"], "보통 5~10분")

            # B안 실측 5건: 중앙값 7분, 10건 중 9건이 11분 5초 안 → 올림해서 12분
            for i, sec in enumerate([360, 400, 420, 500, 665]):
                add(f"b{i}", "B_info_hook_offset", sec)
            body = client.get("/v1/render-time-estimate?hook_type=B", cookies=cookies).json()
            self.assertEqual(body["source"], "measured_type")
            self.assertEqual(body["sample_count"], 5)
            self.assertEqual(body["median_sec"], 420.0)
            self.assertEqual(body["p90_sec"], 665.0)
            self.assertEqual(body["label"], "보통 7~12분")

            # A안은 표본이 없으므로 전체 실측으로 대신한다
            other = client.get("/v1/render-time-estimate?hook_type=A", cookies=cookies).json()
            self.assertEqual(other["source"], "measured_all")
            self.assertEqual(other["label"], "보통 7~12분")


if __name__ == "__main__":
    unittest.main()
