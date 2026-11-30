"""영상 올리기의 목소리 미리 듣기: 훅 첫 대사를 고른 목소리로 읽고, 렌더와 같은 캐시를 쓴다 (2026-11-30)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from hookpipe.render import _digest  # noqa: E402
from hookpipe.service import HookPipeline  # noqa: E402
from app.storage import LocalStorageBackend  # noqa: E402
from tests.support.tempdirs import temporary_directory  # noqa: E402

WS = "crafty-mocha-3599"


class FakeTtsProvider:
    tts_extension = ".mp3"
    tts_label = "inworld:inworld-tts-2:1.1"

    def __init__(self) -> None:
        self.calls = []

    def generate_tts_beat(self, text, out_path, voice_name=None):
        self.calls.append((text, voice_name))
        Path(out_path).write_bytes(b"ID3fake-mp3")


def _settings(root: Path, **extra):
    base = dict(
        output_dir=str(root / "outputs"),
        tts_provider="gemini",
        tts_model="gemini-tts",
        inworld_voice_id=f"{WS}__gangsangyun",
        inworld_voice_ids="",
        tts_default_voice="Kore",
    )
    base.update(extra)
    return SimpleNamespace(**base)


SCENARIO = {
    "scenario_id": "scn_B_1",
    "type": "B",
    "beats": [
        {"order": 2, "narration": "두 번째 대사"},
        {"order": 1, "narration": "  "},
        {"order": 3, "narration": "세 번째 대사"},
    ],
}
PROJECT = {"project_id": "prj_1", "user_id": "u1", "product": {"name": "텀블러"}}


class TestVoicePreview(unittest.TestCase):
    def test_reads_the_first_spoken_line_once_and_reuses_it(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            fake = FakeTtsProvider()
            storage = LocalStorageBackend(root / "storage")
            hooks = HookPipeline(_settings(root), None, None, storage, provider_factory=lambda s: fake)
            voice = f"{WS}__isiu"

            first = hooks.voice_preview(PROJECT, SCENARIO, voice)
            again = hooks.voice_preview(PROJECT, SCENARIO, voice)

            self.assertEqual(fake.calls, [("두 번째 대사", voice)])
            self.assertEqual(first, again)
            # 렌더의 나레이션 캐시와 같은 이름·자리: 이 목소리로 렌더하면 이 대사는 다시 사지 않는다
            expected = hooks.cache_dir("prj_1", "scn_B_1") / f"tts_{_digest('두 번째 대사', voice, fake.tts_label)}.mp3"
            self.assertEqual(first, expected)
            # 다른 서버 인스턴스를 위해 저장소에도 올린다
            self.assertIsNotNone(storage.head_object(f"projects/prj_1/voice_preview/{expected.name}"))

    def test_another_instance_takes_the_stored_file_instead_of_paying_again(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            storage = LocalStorageBackend(root / "storage")
            voice = f"{WS}__yunyeowon"
            first = FakeTtsProvider()
            HookPipeline(_settings(root / "a"), None, None, storage, provider_factory=lambda s: first).voice_preview(
                PROJECT, SCENARIO, voice
            )
            second = FakeTtsProvider()
            path = HookPipeline(_settings(root / "b"), None, None, storage, provider_factory=lambda s: second).voice_preview(
                PROJECT, SCENARIO, voice
            )
            self.assertEqual(second.calls, [])
            self.assertEqual(path.read_bytes(), b"ID3fake-mp3")

    def test_no_spoken_line_is_an_error_not_a_paid_call(self) -> None:
        with temporary_directory() as td:
            fake = FakeTtsProvider()
            hooks = HookPipeline(_settings(Path(td)), None, None, None, provider_factory=lambda s: fake)
            with self.assertRaises(ValueError):
                hooks.voice_preview(PROJECT, {"scenario_id": "s", "beats": [{"order": 1, "narration": ""}]}, f"{WS}__isiu")
            self.assertEqual(fake.calls, [])

    def test_only_voices_of_the_servers_workspace_are_allowed(self) -> None:
        with temporary_directory() as td:
            hooks = HookPipeline(
                _settings(Path(td), inworld_voice_ids="other-ws__extra"), None, None, None
            )
            self.assertTrue(hooks.allows_preview_voice(f"{WS}__gangsangyun"))
            self.assertTrue(hooks.allows_preview_voice(f"{WS}__heohyejeong"))
            self.assertTrue(hooks.allows_preview_voice("other-ws__extra"))
            self.assertFalse(hooks.allows_preview_voice("someone-else__voice"))
            self.assertFalse(hooks.allows_preview_voice(f"{WS}__"))
            self.assertFalse(hooks.allows_preview_voice(f"{WS}__../../x"))
            self.assertFalse(hooks.allows_preview_voice(""))


class TestVoicePreviewApi(unittest.TestCase):
    def test_owner_gets_audio_others_and_unknown_voices_are_refused(self) -> None:
        from fastapi.testclient import TestClient

        from app.auth import AuthenticatedUser, SESSION_COOKIE_NAME, issue_session_token
        from app.config import Settings
        from app.project_store import ProjectStore
        from app.server import create_app
        from tests.support.projects_api import fake_google_verifier, fake_scenario_generator

        with temporary_directory() as td:
            root = Path(td)
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                google_client_id="client-id",
                session_secret="test-session-secret-0123456789abcdef",
                hook_render_mode="dry_run",
                # 가짜 공급자가 TTS 를 맡는다 (inworld 면 진짜 Inworld 로 감싼다)
                tts_provider="gemini",
                inworld_voice_id=f"{WS}__gangsangyun",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
            )
            store = ProjectStore(settings.db_path)
            fake = FakeTtsProvider()
            app = create_app(
                settings,
                project_store=store,
                storage=LocalStorageBackend(root / "storage"),
                google_token_verifier=fake_google_verifier,
                scenario_generator=fake_scenario_generator,
                provider_factory=lambda s: fake,
            )

            def client_for(uid: str) -> TestClient:
                user = AuthenticatedUser(user_id=uid, email=f"{uid}@gmail.com", name=uid)
                store.upsert_user(user)
                client = TestClient(app)
                tok, _ = issue_session_token(user, settings.session_secret)
                client.cookies.set(SESSION_COOKIE_NAME, tok)
                return client

            owner = client_for("owner")
            pid = owner.post(
                "/v1/projects",
                json={"product": {"name": "텀블러", "category": "living", "verified_facts": ["보온 12시간"]},
                      "selected_types": ["B"], "flow_mode": "guide_first"},
            ).json()["project_id"]
            sid = owner.post(f"/v1/projects/{pid}/scenarios", json={"types": ["B"], "count": 1}).json()["scenarios"][0][
                "scenario_id"
            ]
            url = f"/v1/projects/{pid}/scenarios/{sid}/voice-preview/{WS}__isiu"

            res = owner.get(url)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.headers["content-type"], "audio/mpeg")
            self.assertEqual(res.content, b"ID3fake-mp3")
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(fake.calls[0][1], f"{WS}__isiu")
            owner.get(url)
            self.assertEqual(len(fake.calls), 1, "같은 목소리는 다시 사지 않는다")

            self.assertEqual(owner.get(f"/v1/projects/{pid}/scenarios/{sid}/voice-preview/other__voice").status_code, 400)
            self.assertEqual(client_for("stranger").get(url).status_code, 404)
            self.assertEqual(len(fake.calls), 1)


if __name__ == "__main__":
    unittest.main()
