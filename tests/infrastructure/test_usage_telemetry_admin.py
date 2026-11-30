"""Tests for per-stage usage telemetry, cost estimation, Admin API auth, and worker capture."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.auth import AuthenticatedUser, issue_session_token  # noqa: E402
from app.config import Settings  # noqa: E402
from app.genai_provider import (  # noqa: E402
    FailoverGenAIClient,
    VertexProfile,
    VertexProfilePool,
    clear_last_vertex_profile,
    get_last_vertex_profile,
)
from app.project_store import ProjectStore  # noqa: E402
from app.server import create_app  # noqa: E402
from app.storage import S3StorageBackend, _infer_content_type  # noqa: E402
from app.usage_telemetry import estimate_cost_usd, parse_pricing_overrides, pricing_catalog, record_usage_safe  # noqa: E402
from hookpipe.body_edit import make_body  # noqa: E402
from hookpipe.render import render_hook  # noqa: E402
from hookpipe.workers import _SettingsOverlay, make_scenario_generator, run_worker_c  # noqa: E402
from tests.support.hookpipe import FakeMediaProvider, fake_body_writer, make_video, tools_or_none, worker_scenario  # noqa: E402
from tests.support.tempdirs import temporary_directory  # noqa: E402


class TestUsageTelemetryAndAdmin(unittest.TestCase):
    def test_estimate_cost_usd_models_thinking_cache_and_overrides(self) -> None:
        # Gemini 3.5 Flash: $1.5/1M in, $9.0/1M out (+thinking billed at output rate)
        usd, label = estimate_cost_usd(
            "gemini-3.5-flash",
            input_tokens=100_000,
            output_tokens=20_000,
            thinking_tokens=30_000,
        )
        self.assertEqual(label, "$1.5/$9 / 1M tok")
        # 0.1 * 1.5 + 0.05 * 9 = 0.15 + 0.45 = 0.60
        self.assertAlmostEqual(usd or 0.0, 0.6, places=6)

        # Cache hit is always $0
        usd_cached, label_cached = estimate_cost_usd(
            "gemini-3.5-flash",
            input_tokens=100_000,
            output_tokens=20_000,
            cache_hit=True,
        )
        self.assertEqual(usd_cached, 0.0)
        self.assertEqual(label_cached, "cache_hit ($0)")

        # Built-in media pricing: image, video sec, and Inworld TTS char
        usd_img, label_img = estimate_cost_usd(
            "gemini-nano-banana-2.1",
            media_unit="image",
            media_qty=3.0,
        )
        self.assertAlmostEqual(usd_img or 0.0, 0.1008, places=6)
        self.assertEqual(label_img, "$0.0336 / image")

        usd_vid, label_vid = estimate_cost_usd(
            "gemini-omni-flash-preview",
            media_unit="sec",
            media_qty=12.0,
        )
        self.assertAlmostEqual(usd_vid or 0.0, 1.2, places=6)
        self.assertEqual(label_vid, "$0.1 / sec")

        usd_tts, label_tts = estimate_cost_usd(
            "inworld-tts-2",
            media_unit="char",
            media_qty=1000.0,
        )
        self.assertAlmostEqual(usd_tts or 0.0, 0.025, places=6)
        self.assertEqual(label_tts, "$25 / 1M char")

        # Unknown model still returns None instead of fabricated pricing
        usd_unknown, label_unknown = estimate_cost_usd(
            "unknown-custom-video-model",
            media_unit="sec",
            media_qty=12.0,
        )
        self.assertIsNone(usd_unknown)
        self.assertEqual(label_unknown, "단가 미등록")

        # Pricing overrides JSON supports per-unit media pricing override
        overrides = parse_pricing_overrides(
            json.dumps({"gemini-omni-flash-preview": {"per_unit": 0.05, "unit": "sec"}})
        )
        usd_ov, label_ov = estimate_cost_usd(
            "gemini-omni-flash-preview",
            media_unit="sec",
            media_qty=12.0,
            overrides=overrides,
        )
        self.assertAlmostEqual(usd_ov or 0.0, 0.6, places=6)
        self.assertEqual(label_ov, "$0.05 / sec")

        catalog_by_model = {row["model"]: row for row in pricing_catalog()}
        for expected_model, expected_unit in [
            ("gemini-nano-banana-2.1", "image"),
            ("gemini-omni-flash-preview", "sec"),
            ("inworld-tts-2", "char"),
        ]:
            self.assertIn(expected_model, catalog_by_model)
            self.assertEqual(catalog_by_model[expected_model]["kind"], "media_per_unit")
            self.assertEqual(catalog_by_model[expected_model]["unit"], expected_unit)
            self.assertEqual(catalog_by_model[expected_model]["source"], "builtin")

    def test_admin_auth_and_end_to_end_worker_usage_capture(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            secret = "test-session-secret-32bytes-minimum"
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                session_secret=secret,
                admin_emails="admin@napda.ai",
                api_bearer_token="adm-secret-token",
                usd_krw_rate=1400.0,
                hook_workers_dir=str(BACKEND / "bridge-dev"),
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
            )
            store = ProjectStore(settings.db_path)
            admin_user = AuthenticatedUser(user_id="usr_admin", email="admin@napda.ai", name="Admin")
            normal_user = AuthenticatedUser(user_id="usr_norm", email="user@example.com", name="User")
            store.upsert_user(admin_user)
            store.upsert_user(normal_user)

            proj = store.create_project(
                "prj_tel01",
                normal_user.user_id,
                flow_mode="guide_first",
                product={
                    "name": "60분 비주얼 타이머",
                    "category": "stationery",
                    "verified_facts": ["60분형 아날로그 타이머"],
                },
                selected_types=["C"],
            )
            pid = proj["project_id"]

            # Simulate scenario worker C returning steps[] telemetry
            c_generate = SimpleNamespace(
                generate_scenarios=lambda data, **_kw: {
                    "response": {
                        "project_id": data["project_id"],
                        "status": "SCENARIOS_READY",
                        "round": 1,
                        "scenarios": [worker_scenario("C", "sc_tel_c")],
                    },
                    "checks": [{"errors": []}],
                    "steps": [
                        {
                            "step": "scenarios",
                            "model": "claude-sonnet-5-5",
                            "inputTokens": 5000,
                            "outputTokens": 1200,
                            "costUsd": 0.022,
                            "ms": 840,
                        }
                    ],
                }
            )
            gen = make_scenario_generator(settings, store, workers={"C": run_worker_c})
            with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}, clear=True):
                with patch("hookpipe.workers._import_c_generate", return_value=c_generate):
                    generated = gen({**proj, "_ab_override": {"provider": "anthropic", "model": "claude-sonnet-5-5", "explicit": True}}, ["C"], "anthropic")
            store.append_scenarios(pid, generated)

            # Also record a video clip cache hit to test media summary
            store.record_api_usage(
                project_id=pid,
                user_id=normal_user.user_id,
                hook_type="C",
                stage="video_clip",
                step_name="beat_1",
                provider="google",
                model="gemini-omni-flash-preview",
                media_unit="sec",
                media_qty=4.0,
                estimated_cost_usd=0.0,
                unit_price_label="cache_hit ($0)",
                cache_hit=True,
                latency_ms=0,
            )

            app = create_app(settings=settings, project_store=store)
            client = TestClient(app)

            # 1) Unauthenticated -> 401
            self.assertEqual(client.get("/v1/admin/usage/summary").status_code, 401)

            # 2) Non-admin user -> 403
            norm_tok, _ = issue_session_token(normal_user, secret, ttl_days=1)
            self.assertEqual(
                client.get("/v1/admin/usage/summary", headers={"Authorization": f"Bearer {norm_tok}"}).status_code,
                403,
            )

            # 3) Allowlisted admin email -> 200
            adm_tok, _ = issue_session_token(admin_user, secret, ttl_days=1)
            res = client.get("/v1/admin/usage/summary", headers={"Authorization": f"Bearer {adm_tok}"})
            self.assertEqual(res.status_code, 200, res.text)
            summary = res.json()
            self.assertEqual(summary["totals"]["total_calls"], 2)
            self.assertEqual(summary["totals"]["cache_hits"], 1)
            self.assertEqual(summary["totals"]["input_tokens"], 5000)
            self.assertEqual(summary["totals"]["output_tokens"], 1200)
            # 5000 * $2/1M + 1200 * $10/1M = 0.01 + 0.012 = 0.022
            self.assertAlmostEqual(summary["totals"]["estimated_cost_usd"], 0.022, places=6)
            self.assertEqual(summary["recent_projects"][0]["project_id"], pid)
            self.assertEqual(summary["usd_krw_rate"], 1400.0)
            proj_row = summary["recent_projects"][0]
            self.assertIn("has_final_video", proj_row)
            self.assertIn("has_thumbnail", proj_row)
            self.assertIn("thumbnail_url", proj_row)
            self.assertIn("storyboard_count", proj_row)
            self.assertIn("hook_count", proj_row)
            by_stage = {row["stage"]: row for row in summary["by_stage"]}
            self.assertEqual(by_stage["scenario_c"]["stage_label"], "C안 시나리오 기획")
            self.assertTrue(by_stage["scenario_c"]["output_description"])
            self.assertEqual(by_stage["video_clip"]["stage_label"], "훅 영상 클립 생성")

            # Add storyboard (with object_key), tts (with object_key), video_clip (with object_key),
            # plus a hook artifact so video_clip without object_key exercises fallback matching.
            store.create_hook(
                hook_id="hook_match_01",
                project_id=pid,
                user_id=normal_user.user_id,
                scenario_id=generated[0]["scenario_id"],
                job_id="job_match_01",
                tts={"enabled": True, "voice": "test"},
                output_dir=str(root / "hook_out"),
                status="done",
            )
            store.update_hook(
                "hook_match_01",
                files={"hook_video": f"projects/{pid}/hooks/hook_match_01/hook.mp4"},
            )
            store.record_api_usage(
                project_id=pid,
                user_id=normal_user.user_id,
                hook_type="C",
                stage="storyboard",
                step_name="frame_01",
                provider="google",
                model="gemini-nano-banana-2.1",
                media_unit="image",
                media_qty=1.0,
                estimated_cost_usd=0.0336,
                unit_price_label="$0.0336 / image",
                metadata={
                    "prompt": "frame prompt",
                    "object_key": f"projects/{pid}/storyboards/sc_tel_c/frame_01.png",
                },
            )
            store.record_api_usage(
                project_id=pid,
                user_id=normal_user.user_id,
                hook_type="C",
                stage="video_clip",
                step_name="beat_2",
                provider="google",
                model="gemini-omni-flash-preview",
                media_unit="sec",
                media_qty=4.0,
                estimated_cost_usd=0.4,
                unit_price_label="$0.1 / sec",
                metadata={
                    "prompt": "clip prompt",
                    "clip_sec": 4,
                    "resolution": "720p",
                    "object_key": f"projects/{pid}/usage_artifacts/video_clip/beat_2_abc123.mp4",
                },
            )
            store.record_api_usage(
                project_id=pid,
                user_id=normal_user.user_id,
                hook_type="C",
                stage="tts",
                step_name="beat_1",
                provider="inworld",
                model="inworld-tts-2",
                media_unit="char",
                media_qty=20.0,
                estimated_cost_usd=0.0005,
                unit_price_label="$25 / 1M char",
                metadata={
                    "text": "이건 정말 신세계에요",
                    "voice": "test",
                    "object_key": f"projects/{pid}/usage_artifacts/tts/beat_1_abc123.mp3",
                },
            )

            # 4) API_BEARER_TOKEN also allowed for project drill-down
            det_res = client.get(
                f"/v1/admin/usage/projects/{pid}",
                headers={"Authorization": "Bearer adm-secret-token"},
            )
            self.assertEqual(det_res.status_code, 200, det_res.text)
            detail = det_res.json()
            self.assertEqual(detail["project"]["product_name"], "60분 비주얼 타이머")
            self.assertEqual(len(detail["events"]), 5)
            by_key = {(e["stage"], e.get("step_name")): e for e in detail["events"]}
            self.assertEqual(by_key[("scenario_c", "scenarios")]["stage_label"], "C안 시나리오 기획")
            self.assertIn("hook_titles", by_key[("scenario_c", "scenarios")]["metadata"])

            scn_match = by_key[("scenario_c", "scenarios")]["matched_artifact"]
            self.assertEqual(scn_match["media_type"], "text")
            self.assertTrue(scn_match["is_exact"])
            self.assertIn("C안 시나리오", scn_match["label"])

            sb_match = by_key[("storyboard", "frame_01")]["matched_artifact"]
            self.assertEqual(sb_match["media_type"], "image")
            self.assertTrue(sb_match["is_exact"])
            self.assertTrue(sb_match["preview_url"])

            vc_exact = by_key[("video_clip", "beat_2")]["matched_artifact"]
            self.assertEqual(vc_exact["media_type"], "video")
            self.assertTrue(vc_exact["is_exact"])
            self.assertIn("/v1/media", vc_exact["preview_url"])

            vc_fb = by_key[("video_clip", "beat_1")]["matched_artifact"]
            self.assertEqual(vc_fb["media_type"], "video")
            self.assertFalse(vc_fb["is_exact"])
            self.assertIn("/v1/media", vc_fb["preview_url"])

            tts_match = by_key[("tts", "beat_1")]["matched_artifact"]
            self.assertEqual(tts_match["media_type"], "audio")
            self.assertTrue(tts_match["is_exact"])
            self.assertIn("이건 정말 신세계에요", tts_match["text_preview"])

            sb_chips = {s["stage"]: s for s in detail["stage_breakdown"]}
            self.assertEqual(sb_chips["video_clip"]["calls"], 2)
            self.assertEqual(sb_chips["video_clip"]["cache_hits"], 1)
            self.assertAlmostEqual(sb_chips["video_clip"]["estimated_cost_usd"], 0.4, places=6)

            self.assertIsNotNone(detail["artifacts"])
            self.assertEqual(detail["artifacts"]["product"]["name"], "60분 비주얼 타이머")
            self.assertEqual(len(detail["artifacts"]["scenarios"]), 1)
            self.assertTrue(detail["artifacts"]["scenarios"][0]["scenario_id"].startswith("sc_tel_c"))
            self.assertGreaterEqual(len(detail["artifacts"]["scenarios"][0]["beats"]), 1)

    @unittest.skipUnless(tools_or_none() is not None, "ffmpeg required")
    def test_render_hook_publish_artifact_attaches_object_keys(self) -> None:
        tools = tools_or_none()
        assert tools is not None
        with temporary_directory() as td:
            root = Path(td)
            provider = FakeMediaProvider(tools)
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
                image_model="gemini-nano-banana-2.1",
                video_model="gemini-omni-flash-preview",
            )
            scenario = worker_scenario("C", "sc_pub_01")
            events: list[dict] = []
            published: list[tuple[str, str, str]] = []

            def _publish(stage: str, step_name: str, path: Path) -> str:
                key = f"projects/prj_pub/usage_artifacts/{stage}/{step_name}{path.suffix}"
                published.append((stage, step_name, key))
                return key

            render_hook(
                scenario,
                {"name": "60분 비주얼 타이머", "verified_facts": ["60분형 아날로그 타이머"]},
                root / "hook_out",
                provider=provider,
                settings=settings,
                tools=tools,
                on_usage=lambda **kw: events.append(kw),
                publish_artifact=_publish,
            )
            by_stage: dict[str, list[dict]] = {}
            for ev in events:
                by_stage.setdefault(ev["stage"], []).append(ev)
            self.assertTrue(by_stage.get("tts"))
            self.assertTrue(all((e.get("metadata") or {}).get("object_key") for e in by_stage["tts"]))
            self.assertTrue(by_stage.get("ref_image"))
            self.assertTrue(all((e.get("metadata") or {}).get("object_key") for e in by_stage["ref_image"]))
            self.assertTrue(by_stage.get("video_clip"))
            self.assertTrue(all((e.get("metadata") or {}).get("object_key") for e in by_stage["video_clip"]))
            self.assertGreaterEqual(len(published), 3)

    def test_s3_storage_sets_content_type_on_upload_and_presign(self) -> None:
        self.assertEqual(_infer_content_type("renders/job_1/master.mp4"), "video/mp4")
        self.assertEqual(_infer_content_type("thumbnails/t1/cover.png"), "image/png")
        self.assertEqual(_infer_content_type("usage/tts/beat_1.mp3"), "audio/mpeg")
        self.assertEqual(_infer_content_type("renders/job_1/final.srt"), "text/plain; charset=utf-8")

        fake_client = SimpleNamespace(
            upload_calls=[],
            presign_calls=[],
        )

        def _upload_file(filename, bucket, key, **kwargs):
            fake_client.upload_calls.append((filename, bucket, key, kwargs))

        def _generate_presigned_url(op, Params=None, ExpiresIn=3600):
            fake_client.presign_calls.append((op, Params, ExpiresIn))
            return f"https://r2.example/{Params['Bucket']}/{Params['Key']}?ct={Params.get('ResponseContentType', '')}"

        fake_client.upload_file = _upload_file
        fake_client.generate_presigned_url = _generate_presigned_url

        with temporary_directory() as td:
            sample = Path(td) / "master_with_cover.mp4"
            sample.write_bytes(b"ftypisom")
            settings = Settings(
                _env_file=None,
                storage_backend="r2",
                s3_bucket="napda",
                s3_endpoint_url="https://example.r2.cloudflarestorage.com",
                s3_access_key_id="k",
                s3_secret_access_key="s",
                gemini_api_key="dummy-key",
            )
            with patch("boto3.client", return_value=fake_client):
                backend = S3StorageBackend(settings)
            url = backend.upload_file(sample, "projects/p1/master_with_cover.mp4")

        self.assertEqual(len(fake_client.upload_calls), 1)
        self.assertEqual(
            fake_client.upload_calls[0][3],
            {"ExtraArgs": {"ContentType": "video/mp4"}},
        )
        self.assertEqual(
            fake_client.presign_calls[0][1]["ResponseContentType"],
            "video/mp4",
        )
        self.assertIn("ResponseContentType=video/mp4" if False else "ct=video/mp4", url)

    def test_round_robin_billing_account_attribution_and_admin_breakdown(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            profiles = [
                VertexProfile(name="dev1", project="proj-dev1", location="global"),
                VertexProfile(name="dev2", project="proj-dev2", location="global"),
            ]
            settings = Settings(
                _env_file=None,
                gemini_api_key=None,
                google_genai_use_vertexai=True,
                google_cloud_project="proj-dev1",
                gcp_vertex_routing_mode="round_robin",
                gcp_vertex_profiles_json=json.dumps(
                    [
                        {"name": "dev1", "project": "proj-dev1", "location": "global"},
                        {"name": "dev2", "project": "proj-dev2", "location": "global"},
                    ]
                ),
                session_secret="test-session-secret-32bytes-minimum",
                admin_emails="admin@napda.ai",
                api_bearer_token="adm-secret-token",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
            )
            store = ProjectStore(settings.db_path)
            user = AuthenticatedUser(user_id="usr_rr", email="user@example.com", name="User")
            store.upsert_user(user)
            proj = store.create_project(
                "prj_rr01",
                user.user_id,
                flow_mode="guide_first",
                product={"name": "방수 테이프", "category": "living", "verified_facts": ["초강력 접착"]},
                selected_types=["B"],
            )

            pool = VertexProfilePool()
            client = FailoverGenAIClient(settings, profiles, pool=pool)
            fake_sdk = {
                "dev1": SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_kw: "resp-dev1")),
                "dev2": SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_kw: "resp-dev2")),
            }
            client._client_for = lambda prof: fake_sdk[prof.name]  # type: ignore[method-assign]

            clear_last_vertex_profile()
            self.assertEqual(client.models.generate_content(model="gemini-4-hydrogen"), "resp-dev1")
            last1 = get_last_vertex_profile()
            self.assertIsNotNone(last1)
            self.assertEqual(last1["vertex_profile"], "dev1")
            record_usage_safe(
                store,
                settings,
                project_id=proj["project_id"],
                user_id=user.user_id,
                stage="storyboard",
                step_name="frame_01",
                provider="google",
                model="gemini-nano-banana-2.1",
                media_unit="image",
                media_qty=1.0,
            )

            self.assertEqual(client.models.generate_content(model="gemini-4-hydrogen"), "resp-dev2")
            last2 = get_last_vertex_profile()
            self.assertIsNotNone(last2)
            self.assertEqual(last2["vertex_profile"], "dev2")
            record_usage_safe(
                store,
                settings,
                project_id=proj["project_id"],
                user_id=user.user_id,
                stage="video_clip",
                step_name="beat_1",
                provider="google",
                model="gemini-omni-flash-preview",
                media_unit="sec",
                media_qty=4.0,
            )

            app = create_app(settings=settings, project_store=store)
            api = TestClient(app)
            sum_res = api.get(
                "/v1/admin/usage/summary",
                headers={"Authorization": "Bearer adm-secret-token"},
            )
            self.assertEqual(sum_res.status_code, 200, sum_res.text)
            sum_data = sum_res.json()
            self.assertEqual(sum_data["vertex_routing_mode"], "round_robin")
            self.assertEqual(
                [p["name"] for p in sum_data["configured_vertex_profiles"]],
                ["dev1", "dev2"],
            )
            by_acct = {row["account_key"]: row for row in sum_data["by_billing_account"]}
            self.assertAlmostEqual(by_acct["google:dev1"]["estimated_cost_usd"], 0.0336, places=6)
            self.assertEqual(by_acct["google:dev1"]["gcp_project"], "proj-dev1")
            self.assertAlmostEqual(by_acct["google:dev2"]["estimated_cost_usd"], 0.4, places=6)
            self.assertEqual(by_acct["google:dev2"]["gcp_project"], "proj-dev2")

            det_res = api.get(
                f"/v1/admin/usage/projects/{proj['project_id']}",
                headers={"Authorization": "Bearer adm-secret-token"},
            )
            self.assertEqual(det_res.status_code, 200, det_res.text)
            events = det_res.json()["events"]
            self.assertEqual(events[0]["billing_account"], "dev1")
            self.assertEqual(events[0]["gcp_project"], "proj-dev1")
            self.assertEqual(events[1]["billing_account"], "dev2")
            self.assertEqual(events[1]["gcp_project"], "proj-dev2")

    @unittest.skipUnless(tools_or_none() is not None, "ffmpeg required")
    def test_make_body_records_body_tts_usage(self) -> None:
        tools = tools_or_none()
        assert tools is not None
        with temporary_directory() as td:
            root = Path(td)
            clip = make_video(tools, root / "clip.mp4", seconds=6.0, width=360, height=640)
            provider = FakeMediaProvider(tools)
            provider.tts_label = "inworld:inworld-tts-2"
            events: list[dict] = []
            base_settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
                body_target_sec=10.0,
            )
            overlay = _SettingsOverlay(base_settings, _on_usage=lambda **kw: events.append(kw))
            make_body(
                [clip],
                {"name": "60분 비주얼 타이머", "verified_facts": ["60분형 아날로그 타이머"]},
                root / "body",
                provider=provider,
                settings=overlay,
                tools=tools,
                writer=fake_body_writer,
            )
            tts_events = [e for e in events if e.get("stage") == "body_tts"]
            self.assertEqual(len(tts_events), 2)
            self.assertEqual(tts_events[0]["provider"], "inworld")
            self.assertEqual(tts_events[0]["model"], "inworld-tts-2")
            self.assertEqual(tts_events[0]["media_unit"], "char")
            self.assertGreater(tts_events[0]["media_qty"], 0.0)

    def test_estimate_cost_usd_applies_cached_token_discount(self) -> None:
        # cached_tokens == 0 keeps exact list price & label unchanged
        usd_plain, label_plain = estimate_cost_usd(
            "gemini-4-neon",
            input_tokens=100_000,
            output_tokens=10_000,
            cached_tokens=0,
            thinking_tokens=5_000,
        )
        # 0.1 * 3.0 + 0.015 * 15.0 = 0.30 + 0.225 = 0.525
        self.assertAlmostEqual(usd_plain or 0.0, 0.525, places=6)
        self.assertEqual(label_plain, "$3/$15 / 1M tok")

        # cached_tokens > 0 applies 90% discount (0.10x) on cached portion & updates label
        usd_cached, label_cached = estimate_cost_usd(
            "gemini-4-neon",
            input_tokens=100_000,
            output_tokens=10_000,
            cached_tokens=80_000,
            thinking_tokens=5_000,
        )
        # uncached: 0.02 * 3.0 = 0.06; cached: 0.08 * 3.0 * 0.10 = 0.024; out: 0.015 * 15.0 = 0.225 -> 0.309
        self.assertAlmostEqual(usd_cached or 0.0, 0.309, places=6)
        self.assertEqual(label_cached, "$3/$15 / 1M tok (cache 90% off)")

        # Clamps cached_tokens to billable input_tokens and keeps label unchanged when billable_in == 0
        usd_clamped, label_clamped = estimate_cost_usd(
            "gemini-4-neon",
            input_tokens=10_000,
            output_tokens=0,
            cached_tokens=50_000,
        )
        self.assertAlmostEqual(usd_clamped or 0.0, 0.003, places=6)
        self.assertEqual(label_clamped, "$3/$15 / 1M tok (cache 90% off)")

        usd_zero_in, label_zero_in = estimate_cost_usd(
            "gemini-4-neon",
            input_tokens=0,
            output_tokens=1_000,
            cached_tokens=500,
        )
        self.assertAlmostEqual(usd_zero_in or 0.0, 0.015, places=6)
        self.assertEqual(label_zero_in, "$3/$15 / 1M tok")

    def test_admin_usage_summary_includes_per_cycle_and_per_stage_unit_costs(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            secret = "test-session-secret-32bytes-minimum"
            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                session_secret=secret,
                admin_emails="admin@napda.ai",
                api_bearer_token="adm-secret-token",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
            )
            store = ProjectStore(settings.db_path)
            user = AuthenticatedUser(user_id="usr_cyc", email="user@example.com", name="User")
            store.upsert_user(user)

            # Completed Track A project #1 (cost = 0.01 + 0.0672 = 0.0772, 2 calls, 1200ms)
            store.create_project(
                "prj_a1",
                user.user_id,
                flow_mode="guide_first",
                product={"name": "제품A1", "category": "living", "verified_facts": ["특징1"]},
                selected_types=["A"],
            )
            store.update_project("prj_a1", status="DELIVERABLE_READY")
            store.record_api_usage(
                project_id="prj_a1",
                user_id=user.user_id,
                hook_type="A",
                stage="a_template",
                step_name="plan",
                provider="google",
                model="gemini-4-neon",
                input_tokens=2000,
                output_tokens=500,
                cached_tokens=1000,
                estimated_cost_usd=0.01,
                unit_price_label="$3/$15 / 1M tok",
                latency_ms=400,
            )
            store.record_api_usage(
                project_id="prj_a1",
                user_id=user.user_id,
                hook_type="A",
                stage="storyboard",
                step_name="frame_01",
                provider="google",
                model="gemini-nano-banana-2.1",
                media_unit="image",
                media_qty=2.0,
                estimated_cost_usd=0.0672,
                unit_price_label="$0.0336 / image",
                latency_ms=800,
            )

            # Completed Track A project #2 (cost = 0.02 + 0.0336 = 0.0536, 2 calls, 1000ms)
            store.create_project(
                "prj_a2",
                user.user_id,
                flow_mode="guide_first",
                product={"name": "제품A2", "category": "living", "verified_facts": ["특징2"]},
                selected_types=["A"],
            )
            store.update_project("prj_a2", status="DELIVERABLE_READY")
            store.record_api_usage(
                project_id="prj_a2",
                user_id=user.user_id,
                hook_type="A",
                stage="a_template",
                step_name="plan",
                provider="google",
                model="gemini-4-neon",
                input_tokens=3000,
                output_tokens=800,
                cached_tokens=2000,
                estimated_cost_usd=0.02,
                unit_price_label="$3/$15 / 1M tok",
                latency_ms=500,
            )
            store.record_api_usage(
                project_id="prj_a2",
                user_id=user.user_id,
                hook_type="A",
                stage="storyboard",
                step_name="frame_01",
                provider="google",
                model="gemini-nano-banana-2.1",
                media_unit="image",
                media_qty=1.0,
                estimated_cost_usd=0.0336,
                unit_price_label="$0.0336 / image",
                latency_ms=500,
            )

            # Incomplete Track A project #3 (cost = 0.01, 1 call, 300ms)
            store.create_project(
                "prj_a3",
                user.user_id,
                flow_mode="guide_first",
                product={"name": "제품A3", "category": "living", "verified_facts": ["특징3"]},
                selected_types=["A"],
            )
            store.record_api_usage(
                project_id="prj_a3",
                user_id=user.user_id,
                hook_type="A",
                stage="a_template",
                step_name="plan",
                provider="google",
                model="gemini-4-neon",
                input_tokens=1500,
                output_tokens=300,
                cached_tokens=0,
                estimated_cost_usd=0.01,
                unit_price_label="$3/$15 / 1M tok",
                latency_ms=300,
            )

            # Completed Track C project #1 (cost = 0.4, 1 call, 2000ms)
            store.create_project(
                "prj_c1",
                user.user_id,
                flow_mode="guide_first",
                product={"name": "제품C1", "category": "living", "verified_facts": ["특징4"]},
                selected_types=["C"],
            )
            store.update_project("prj_c1", status="DELIVERABLE_READY")
            store.record_api_usage(
                project_id="prj_c1",
                user_id=user.user_id,
                hook_type="C",
                stage="video_clip",
                step_name="beat_1",
                provider="google",
                model="gemini-omni-flash-preview",
                media_unit="sec",
                media_qty=4.0,
                estimated_cost_usd=0.4,
                unit_price_label="$0.1 / sec",
                latency_ms=2000,
            )

            app = create_app(settings=settings, project_store=store)
            client = TestClient(app)
            res = client.get(
                "/v1/admin/usage/summary?limit=1",
                headers={"Authorization": "Bearer adm-secret-token"},
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()

            # by_cycle should remain un-truncated by limit=1
            by_cycle = {row["track"]: row for row in data["by_cycle"]}
            self.assertEqual([row["track"] for row in data["by_cycle"]], ["ALL", "A", "C"])

            row_all = by_cycle["ALL"]
            self.assertEqual(row_all["label"], "전체 평균")
            self.assertEqual(row_all["project_count"], 4)
            self.assertEqual(row_all["completed_cycles"], 3)
            self.assertAlmostEqual(row_all["total_cost_usd"], 0.5408, places=6)
            self.assertAlmostEqual(row_all["avg_cost_per_project_usd"], 0.1352, places=6)
            self.assertAlmostEqual(row_all["completed_total_cost_usd"], 0.5308, places=6)
            self.assertAlmostEqual(row_all["avg_cost_per_completed_cycle_usd"], 0.176933, places=6)
            self.assertAlmostEqual(row_all["min_completed_cycle_cost_usd"], 0.0536, places=6)
            self.assertAlmostEqual(row_all["max_completed_cycle_cost_usd"], 0.4, places=6)
            self.assertAlmostEqual(row_all["avg_calls_per_completed_cycle"], 1.67, places=2)
            self.assertEqual(row_all["avg_latency_ms_per_completed_cycle"], 1400)
            self.assertEqual(row_all["avg_cached_tokens_per_project"], 750)

            row_a = by_cycle["A"]
            self.assertEqual(row_a["label"], "A안 (무맥락 반전)")
            self.assertEqual(row_a["project_count"], 3)
            self.assertEqual(row_a["completed_cycles"], 2)
            self.assertAlmostEqual(row_a["avg_cost_per_project_usd"], 0.046933, places=6)
            self.assertAlmostEqual(row_a["avg_cost_per_completed_cycle_usd"], 0.0654, places=6)
            self.assertAlmostEqual(row_a["min_completed_cycle_cost_usd"], 0.0536, places=6)
            self.assertAlmostEqual(row_a["max_completed_cycle_cost_usd"], 0.0772, places=6)

            row_c = by_cycle["C"]
            self.assertEqual(row_c["label"], "C안 (직관 증명)")
            self.assertEqual(row_c["project_count"], 1)
            self.assertEqual(row_c["completed_cycles"], 1)
            self.assertAlmostEqual(row_c["avg_cost_per_completed_cycle_usd"], 0.4, places=6)

            by_stage = {row["stage"]: row for row in data["by_stage"]}
            st_tpl = by_stage["a_template"]
            self.assertEqual(st_tpl["project_count"], 3)
            self.assertEqual(st_tpl["cached_tokens"], 3000)
            self.assertAlmostEqual(st_tpl["avg_calls_per_project"], 1.0, places=2)
            self.assertAlmostEqual(st_tpl["avg_cost_per_call_usd"], 0.013333, places=6)
            self.assertAlmostEqual(st_tpl["avg_cost_per_project_usd"], 0.013333, places=6)
            self.assertAlmostEqual(st_tpl["cost_share_pct"], 7.4, places=1)
            self.assertEqual(st_tpl["total_latency_ms"], 1200)
            self.assertEqual(st_tpl["avg_latency_ms"], 400)
            self.assertEqual(st_tpl["avg_latency_ms_per_project"], 400)
            self.assertAlmostEqual(st_tpl["latency_share_pct"], 26.7, places=1)

            st_sb = by_stage["storyboard"]
            self.assertEqual(st_sb["project_count"], 2)
            self.assertAlmostEqual(st_sb["avg_calls_per_project"], 1.0, places=2)
            self.assertAlmostEqual(st_sb["avg_cost_per_call_usd"], 0.0504, places=6)
            self.assertAlmostEqual(st_sb["avg_cost_per_project_usd"], 0.0504, places=6)
            self.assertAlmostEqual(st_sb["cost_share_pct"], 18.6, places=1)
            self.assertEqual(st_sb["total_latency_ms"], 1300)
            self.assertEqual(st_sb["avg_latency_ms"], 650)
            self.assertEqual(st_sb["avg_latency_ms_per_project"], 650)
            self.assertAlmostEqual(st_sb["latency_share_pct"], 28.9, places=1)

            st_vc = by_stage["video_clip"]
            self.assertEqual(st_vc["project_count"], 1)
            self.assertAlmostEqual(st_vc["cost_share_pct"], 74.0, places=1)
            self.assertEqual(st_vc["total_latency_ms"], 2000)
            self.assertEqual(st_vc["avg_latency_ms"], 2000)
            self.assertEqual(st_vc["avg_latency_ms_per_project"], 2000)
            self.assertAlmostEqual(st_vc["latency_share_pct"], 44.4, places=1)

            total_latency_share = sum(row["latency_share_pct"] for row in data["by_stage"])
            self.assertAlmostEqual(total_latency_share, 100.0, places=1)


if __name__ == "__main__":
    unittest.main()
