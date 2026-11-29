"""Unit tests for zero-template Track A realtime Gemini support & `use_templates` request option."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.genai_provider import MediaResult, reset_vertex_profile_pool  # noqa: E402
from app.project_schemas import GenerateScenariosRequest  # noqa: E402
from app.projects_router import _default_storyboard_generator, _resolve_ab_request  # noqa: E402
from app.storage import LocalStorageBackend  # noqa: E402
from hookpipe.workers import WorkerError, make_scenario_generator, run_worker_a  # noqa: E402
from tests.support.hookpipe import worker_scenario  # noqa: E402


def _settings(**overrides: Any) -> SimpleNamespace:
    base: Dict[str, Any] = dict(
        hook_worker_mode="auto",
        hook_max_sec=20.0,
        hook_workers_dir=str(BACKEND / "bridge-dev"),
        hook_worker_timeout_sec=5.0,
        hook_a_mode="template",
        hook_worker_gemini_model="gemini-4-hydrogen",
        hook_worker_claude_model=None,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class _RecordingStore:
    def __init__(self) -> None:
        self.usage_events: List[Dict[str, Any]] = []

    def list_scenarios(self, _project_id: str) -> List[Dict[str, Any]]:
        return []

    def record_api_usage(self, **kwargs: Any) -> None:
        self.usage_events.append(kwargs)


PROJECT: Dict[str, Any] = {
    "project_id": "proj_a_rt_01",
    "user_id": "usr_test",
    "scenario_round": 0,
    "product": {
        "name": "60분 비주얼 타이머",
        "category": "stationery",
        "verified_facts": ["60분형 아날로그 타이머"],
    },
}


class TestTrackARealtimeGemini(unittest.TestCase):
    def test_use_templates_false_with_google_bypasses_templates_and_records_gemini_telemetry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workers_root = Path(tmp)
            a_dir = workers_root / "a"
            (a_dir / "node_modules").mkdir(parents=True)

            captured_env: Dict[str, str] = {}
            captured_cmds: List[List[str]] = []
            template_calls: List[bool] = []

            def fake_run_node(cmd: List[str], _worker_dir: Path, _timeout: float, label: str, extra_env: Any = None) -> Any:
                captured_cmds.append(list(cmd))
                captured_env.update(extra_env or {})
                out_idx = cmd.index("--out") + 1
                Path(cmd[out_idx]).write_text(
                    json.dumps({"scenarios": [worker_scenario("A", "sc_a_rt_gemini")]}),
                    encoding="utf-8",
                )
                if "--usage-out" in cmd:
                    u_idx = cmd.index("--usage-out") + 1
                    Path(cmd[u_idx]).write_text(
                        json.dumps(
                            {
                                "modelId": "gemini-4-hydrogen",
                                "ideaModelId": "gemini-4-hydrogen",
                                "steps": [
                                    {"step": "abstract", "model": "gemini-4-hydrogen", "inputTokens": 400, "outputTokens": 120, "ms": 310},
                                    {"step": "ideate_1_1", "model": "gemini-4-hydrogen", "inputTokens": 500, "outputTokens": 180, "ms": 420},
                                    {"step": "bridge_1_1", "model": "gemini-4-hydrogen", "inputTokens": 600, "outputTokens": 200, "ms": 390},
                                ],
                            }
                        ),
                        encoding="utf-8",
                    )
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            def _tpl_writer(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
                template_calls.append(True)
                raise AssertionError("make_template_scenario must be bypassed when use_templates=False")

            store = _RecordingStore()
            settings = _settings(
                hook_workers_dir=str(workers_root),
                google_genai_use_vertexai=True,
                google_cloud_project="proj-a-vertex",
                google_cloud_location="global",
                gcp_workload_identity_provider="projects/123/locations/global/workloadIdentityPools/p/providers/m",
                gcp_service_account_email="sa@proj-a-vertex.iam.gserviceaccount.com",
            )
            gen = make_scenario_generator(
                settings,
                store,
                storage=object(),
                workers={"A": run_worker_a},
                template_writer=_tpl_writer,
            )

            with patch.dict(os.environ, {"A_IDEA_MODEL": "claude-sonnet-5-5"}, clear=True):
                with patch("shutil.which", return_value="/usr/local/bin/node"):
                    with patch("hookpipe.workers._run_node", side_effect=fake_run_node):
                        items = gen(
                            {
                                **PROJECT,
                                "_ab_override": {
                                    "provider": "google",
                                    "model": "gemini-4-hydrogen",
                                    "use_templates": False,
                                    "explicit": True,
                                },
                            },
                            ["A"],
                            "google",
                        )

            self.assertFalse(template_calls)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["ad_spec"]["llm_provider"], "google")
            self.assertEqual(items[0]["ad_spec"]["llm_model"], "gemini-4-hydrogen")
            self.assertEqual(captured_env["A_MODEL"], "gemini-4-hydrogen")
            self.assertEqual(captured_env["A_IDEA_MODEL"], "")
            self.assertEqual(captured_env["GOOGLE_GENAI_USE_VERTEXAI"], "true")
            self.assertEqual(captured_env["GOOGLE_CLOUD_PROJECT"], "proj-a-vertex")
            self.assertEqual(captured_env["GOOGLE_CLOUD_LOCATION"], "global")
            self.assertEqual(len(store.usage_events), 3)
            self.assertTrue(all(ev["provider"] == "google" for ev in store.usage_events))
            self.assertTrue(all(ev["model"] == "gemini-4-hydrogen" for ev in store.usage_events))
            self.assertEqual([ev["step_name"] for ev in store.usage_events], ["abstract", "ideate_1_1", "bridge_1_1"])
            self.assertEqual(store.usage_events[0]["metadata"]["vertex_profile"], "default")
            self.assertEqual(store.usage_events[0]["metadata"]["gcp_project"], "proj-a-vertex")

    def test_use_templates_none_with_google_still_uses_template_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "a_lib"
            clip_path = lib / "a_demo" / "beat_01.mp4"
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            clip_path.write_bytes(b"mp4")
            (lib / "catalog.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "templates": [
                            {
                                "template_id": "a_demo",
                                "abstract_law": "겉만 덮으면 내부 압력이 터진다",
                                "genre": "mock_documentary",
                                "hook_title": "데모 훅",
                                "tags": ["데모"],
                                "beats": [
                                    {
                                        "order": 1,
                                        "role": "어긋난 시작",
                                        "duration_sec": 9.0,
                                        "visual": "3D experiment",
                                        "narration": "겉만 덮어두면 결국 압력이 터집니다.",
                                        "caption": "겉만 덮으면 터집니다",
                                        "caption_cues": ["겉만 덮으면 터집니다", "압력이 쌓입니다"],
                                        "shows_product": False,
                                        "clip": "a_demo/beat_01.mp4",
                                    },
                                    {
                                        "order": 2,
                                        "role": "패턴 인터럽트",
                                        "duration_sec": 0.3,
                                        "hold": True,
                                        "visual": "정지",
                                        "narration": "",
                                        "caption": "",
                                        "shows_product": False,
                                        "clip": None,
                                    },
                                ],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            realtime_calls: List[bool] = []

            def fake_realtime(_worker_input: Dict[str, Any], _settings: Any) -> Dict[str, Any]:
                realtime_calls.append(True)
                return {"scenarios": [worker_scenario("A", "sc_rt_unexpected")]}

            def fake_writer(_sys: str, _prompt: str) -> Dict[str, Any]:
                return {
                    "abstract_law": "겉만 덮으면 내부 압력이 터진다",
                    "template_id": "a_demo",
                    "bridge_reason": "직관적 연결",
                    "hook_title": "데모 훅 제목",
                    "replacement_test_note": "타 제품 이식 가능",
                    "product_taboo_keywords": ["60분 비주얼 타이머", "타이머", "원판"],
                    "front_narration": "거대한 구조물을 접착 띠로만 막아두면 결국 압력이 터집니다. 임시방편은 곧 무너집니다.",
                    "front_caption_cues": [
                        "거대한 구조물을 막아두면\n결국 압력이 터집니다",
                        "임시방편은 결국\n곧 무너집니다",
                    ],
                    "twist_callback_line": "죄송해요, 눈금 하나 보여주려고 거대한 실험까지 했습니다.",
                }

            settings = _settings(
                hook_a_templates=str(lib),
                hook_a_ai_landing=False,
                hook_planner_llm="gemini-4-neon",
                hook_critic_llm="gemini-4-neon",
                hook_worker_llm="gemini-4-hydrogen",
            )
            gen = make_scenario_generator(
                settings,
                _RecordingStore(),
                storage=object(),
                workers={"A": fake_realtime},
                template_writer=fake_writer,
            )

            items = gen(
                {**PROJECT, "_ab_override": {"provider": "google", "model": None, "use_templates": None, "explicit": True}},
                ["A"],
                "google",
            )
            self.assertFalse(realtime_calls)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["ad_spec"]["template_id"], "a_demo")

    def test_resolve_ab_request_and_generate_scenarios_request_use_templates(self) -> None:
        settings = Settings(_env_file=None)
        req_false = GenerateScenariosRequest(provider="google", use_templates=False, count=1)
        eff, ov = _resolve_ab_request(settings, req_false, user_id="u1", project_id="p1")
        self.assertEqual(eff, "google")
        self.assertIs(ov["use_templates"], False)
        self.assertTrue(ov["explicit"])

        req_default = GenerateScenariosRequest(provider="google", count=1)
        self.assertIsNone(req_default.use_templates)
        eff2, ov2 = _resolve_ab_request(settings, req_default, user_id="u1", project_id="p1")
        self.assertEqual(eff2, "google")
        self.assertIsNone(ov2["use_templates"])

    def test_worker_a_rotates_and_fails_over_vertex_profiles_and_fallback_usage(self) -> None:
        reset_vertex_profile_pool()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                workers_root = Path(tmp)
                (workers_root / "a" / "node_modules").mkdir(parents=True)
                seen_envs: List[Dict[str, str]] = []
                usage_events: List[Dict[str, Any]] = []

                def fake_run_node(cmd: List[str], _worker_dir: Path, _timeout: float, _label: str, extra_env: Any = None) -> Any:
                    env_copy = dict(extra_env or {})
                    seen_envs.append(env_copy)
                    if env_copy.get("GOOGLE_CLOUD_PROJECT") == "proj-dev1":
                        raise WorkerError("429 RESOURCE_EXHAUSTED quota exceeded on proj-dev1")
                    out_idx = cmd.index("--out") + 1
                    Path(cmd[out_idx]).write_text(
                        json.dumps({"scenarios": [worker_scenario("A", "sc_a_failover")]}),
                        encoding="utf-8",
                    )
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                settings = _settings(
                    hook_workers_dir=str(workers_root),
                    hook_worker_llm="gemini-4-hydrogen",
                    google_genai_use_vertexai=True,
                    google_cloud_location="global",
                    gcp_vertex_routing_mode="round_robin",
                    gcp_vertex_cooldown_sec=300.0,
                    gcp_vertex_profiles_json=json.dumps(
                        [
                            {"name": "dev1", "project": "proj-dev1", "location": "global"},
                            {"name": "dev2", "project": "proj-dev2", "location": "global"},
                        ]
                    ),
                    _resolved_llm_provider="google",
                    _resolved_llm_model="gemini-4-hydrogen",
                    _resolved_llm_explicit=True,
                    _on_usage=lambda **kw: usage_events.append(kw),
                )
                inp = {
                    "hook_type": "A",
                    "project_id": "proj_failover",
                    "round": 1,
                    "count": 1,
                    "product_info": PROJECT["product"],
                    "previous_scenarios": [],
                }
                with patch.dict(os.environ, {}, clear=True):
                    with patch("shutil.which", return_value="/usr/local/bin/node"):
                        with patch("hookpipe.workers._run_node", side_effect=fake_run_node):
                            resp = run_worker_a(inp, settings)

            self.assertEqual(resp["scenarios"][0]["scenario_id"], "sc_a_failover")
            self.assertEqual([e.get("GOOGLE_CLOUD_PROJECT") for e in seen_envs], ["proj-dev1", "proj-dev2"])
            self.assertEqual(seen_envs[1]["A_MODEL"], "gemini-4-hydrogen")
            # Fallback single usage event (no --usage-out file written by mock) must still record google + dev2
            self.assertEqual(len(usage_events), 1)
            self.assertEqual(usage_events[0]["provider"], "google")
            self.assertEqual(usage_events[0]["model"], "gemini-4-hydrogen")
            self.assertEqual(usage_events[0]["metadata"]["vertex_profile"], "dev2")
            self.assertEqual(usage_events[0]["metadata"]["gcp_project"], "proj-dev2")
        finally:
            reset_vertex_profile_pool()

    def test_zero_template_track_a_storyboard_uses_ai_generation_not_template_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tpl_dir = root / "tpl_a"
            tpl_dir.mkdir(parents=True, exist_ok=True)
            (tpl_dir / "a_dam_tape_3d.mp4").write_bytes(b"fake-template-mp4")
            (tpl_dir / "manifest.json").write_text(
                json.dumps(
                    [
                        {
                            "id": "a_dam_tape_3d",
                            "filename": "a_dam_tape_3d.mp4",
                            "duration_sec": 10.0,
                            "default_hook_captions": ["댐 균열 테이프 실험"],
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
                track_a_template_dir=str(tpl_dir),
            )
            storage = LocalStorageBackend(root / "objects")
            store = _RecordingStore()
            gen = _default_storyboard_generator(settings, storage, project_store=store)

            project = {"project_id": "prj_zt_sb", "user_id": "usr_1", "product": PROJECT["product"]}
            scenario = {
                "scenario_id": "sc_zt_sb",
                "type": "A",
                "ad_spec": {
                    "track_archetype": "A_bgrade_reversal",
                    "a_genre_archetype": "extreme_physics_experiment",
                    "visual_style": "blender_3d_physics",
                    "llm_provider": "google",
                    "llm_model": "gemini-4-hydrogen",
                },
                "beats": [
                    {"order": 1, "role": "어긋난 시작", "duration_sec": 2.5, "visual": "Molten iron sphere", "caption": "쇳덩어리 겉만 얼리면"},
                    {"order": 2, "role": "빌드업", "duration_sec": 3.0, "visual": "Ice shell boiling inside", "caption": "속에서 열기가 끓어오름"},
                    {"order": 3, "role": "패턴 인터럽트", "duration_sec": 2.0, "visual": "Explosion freeze frame", "caption": "안과 밖이 뒤엉켜 폭발"},
                    {"order": 4, "role": "담백한 실물 착지", "duration_sec": 4.0, "visual": "Real product jar reveal", "caption": "향으로 덮지 않고 흡착 제거"},
                ],
            }

            gen_calls: List[Dict[str, Any]] = []

            def fake_gen_ref(_self: Any, prompt: str, out_path: Any, **kwargs: Any) -> MediaResult:
                p = Path(out_path)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"\x89PNG\r\n\x1a\nfake-png")
                gen_calls.append({"prompt": prompt, "out_path": str(p), "kwargs": kwargs})
                return MediaResult(path=str(p), model=settings.image_model, elapsed_sec=0.4, bytes_written=12)

            with (
                patch("app.projects_router._select_track_a_template", side_effect=AssertionError("must not fall back to template")),
                patch("app.genai_provider.GenAIMediaProvider.generate_reference_image", autospec=True, side_effect=fake_gen_ref),
            ):
                frames = gen(project, scenario, "blender_3d_physics")

            self.assertEqual(len(frames), 3)
            self.assertEqual(len(gen_calls), 3)
            self.assertIn("Molten iron sphere", gen_calls[0]["prompt"])
            self.assertIn("Ice shell boiling inside", gen_calls[1]["prompt"])
            self.assertIn("Real product jar reveal", gen_calls[2]["prompt"])
            self.assertEqual([f["beat_order"] for f in frames], [1, 2, 4])
            self.assertEqual(
                [f["caption"] for f in frames],
                ["쇳덩어리 겉만 얼리면", "속에서 열기가 끓어오름", "향으로 덮지 않고 흡착 제거"],
            )
            self.assertEqual(len(store.usage_events), 3)
            self.assertTrue(all(ev["stage"] == "storyboard" for ev in store.usage_events))
            self.assertTrue(all(ev["provider"] == "google" for ev in store.usage_events))
            self.assertTrue(all(ev["model"] == settings.image_model for ev in store.usage_events))


if __name__ == "__main__":
    unittest.main()
