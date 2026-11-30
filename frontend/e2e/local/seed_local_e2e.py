"""Local Playwright E2E helper: seeds DB, generates test MP4s, mints sessions, and sends signed webhooks."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth import AuthenticatedUser, issue_session_token  # noqa: E402
from app.project_store import ProjectStore  # noqa: E402


def _make_mp4(dest: Path, *, duration_sec: float, w: int = 720, h: int = 1280, color: str = "#1f2937") -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s={w}x{h}:d={duration_sec:.2f}:r=30",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=mono:d={duration_sec:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(dest),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {dest}: {proc.stderr[-500:]}")


def _api(backend_url: str, method: str, path_url: str, payload: dict | None, token: str) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{backend_url}{path_url}",
        data=data,
        headers={"Cookie": f"napda_session={token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"raw": raw}
        return exc.code, body


def _upload_asset_png(backend_url: str, token: str, uid: str, pid: str, webp_rel: str) -> str:
    src_path = REPO_ROOT / "frontend" / "src" / "assets" / "thumbnails" / webp_rel
    im = Image.open(src_path).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    png_bytes = buf.getvalue()
    obj_key = f"uploads/{uid}/{pid}/seed_cover.png"
    st_pre, pre = _api(
        backend_url,
        "POST",
        "/v1/uploads/presign",
        {"object_key": obj_key, "content_type": "image/png"},
        token,
    )
    if st_pre != 200:
        raise RuntimeError(f"presign png failed: {st_pre} {pre}")
    put_url = pre["upload_url"]
    if put_url.startswith("/"):
        put_url = f"{backend_url}{put_url}"
    put_req = urllib.request.Request(
        put_url,
        data=png_bytes,
        headers={"Cookie": f"napda_session={token}", "Content-Type": "image/png"},
        method="PUT",
    )
    with urllib.request.urlopen(put_req, timeout=15) as pr:
        if pr.status not in (200, 201, 204):
            raise RuntimeError(f"put png failed: {pr.status}")
    return pre["object_key"]


def cmd_init(args: argparse.Namespace) -> None:
    temp_root = Path(args.temp_root)
    valid_mp4 = temp_root / "pva_sponge_demo.mp4"
    short_mp4 = temp_root / "too_short_2s.mp4"
    admin_tpl_mp4 = temp_root / "admin_tpl_3s.mp4"
    _make_mp4(valid_mp4, duration_sec=8.5, w=720, h=1280, color="#2563eb")
    _make_mp4(short_mp4, duration_sec=2.0, w=720, h=1280, color="#dc2626")
    _make_mp4(admin_tpl_mp4, duration_sec=3.0, w=720, h=1280, color="#059669")

    store = ProjectStore(args.db_path)
    secret = args.session_secret

    user = AuthenticatedUser(user_id="e2e-user-001", email="e2e@napda.kr", name="냅다 E2E 테스터")
    admin_user = AuthenticatedUser(user_id="e2e-admin-001", email="e2e-admin@napda.kr", name="냅다 관리자")
    creators = [
        AuthenticatedUser(user_id="creator-living", email="living@napda.kr", name="리빙스튜디오"),
        AuthenticatedUser(user_id="creator-home", email="home@napda.kr", name="자취꿀팁연구소"),
        AuthenticatedUser(user_id="creator-clean", email="clean@napda.kr", name="생활용품리뷰"),
    ]
    for u in [user, admin_user, *creators]:
        store.upsert_user(u)

    token, _ = issue_session_token(user, secret, ttl_days=1)
    admin_token, _ = issue_session_token(admin_user, secret, ttl_days=1)
    creator_tokens = {c.user_id: issue_session_token(c, secret, ttl_days=1)[0] for c in creators}

    backend_url = args.backend_url

    # Seed p1 (in-progress) with scenario + 4-frame storyboard
    st_p1, p1 = _api(
        backend_url,
        "POST",
        "/v1/projects",
        {
            "product": {"name": "초흡수 PVA 물걸레 스펀지", "category": "living", "verified_facts": ["물기 즉시 흡수"]},
            "selected_types": ["A"],
            "flow_mode": "guide_first",
        },
        token,
    )
    if st_p1 != 201:
        raise RuntimeError(f"p1 create failed: {st_p1} {p1}")
    st_scn, scn_body = _api(
        backend_url,
        "POST",
        f"/v1/projects/{p1['project_id']}/scenarios",
        {"types": ["A"], "count": 1},
        token,
    )
    if st_scn != 200 or not scn_body.get("scenarios"):
        raise RuntimeError(f"p1 scenarios failed: {st_scn} {scn_body}")
    scn_id = scn_body["scenarios"][0]["scenario_id"]
    st_sb, sb_body = _api(
        backend_url,
        "POST",
        f"/v1/projects/{p1['project_id']}/scenarios/{scn_id}/storyboard",
        {"visual_style": "blender_clay_diorama"},
        token,
    )
    if st_sb != 200 or len(sb_body.get("frames") or []) != 4:
        raise RuntimeError(f"p1 storyboard failed: {st_sb} {sb_body}")

    # Seed p2 (completed) with canonical Storybook Figma white-label cover
    st_p2, p2 = _api(
        backend_url,
        "POST",
        "/v1/projects",
        {
            "product": {"name": "매직 방수 댐 테이프", "category": "living", "verified_facts": ["실리콘 방수"]},
            "selected_types": ["B"],
            "flow_mode": "guide_first",
        },
        token,
    )
    if st_p2 != 201:
        raise RuntimeError(f"p2 create failed: {st_p2} {p2}")
    p2_key = _upload_asset_png(backend_url, token, user.user_id, p2["project_id"], "dam-tape-bulge.webp")
    st_t2, t2 = _api(
        backend_url,
        "POST",
        f"/v1/projects/{p2['project_id']}/thumbnail",
        {
            "headline_lines": ["댐 균열 테이프 100겹", "몇 초 버틸까?"],
            "highlight_word": "100겹",
            "style": "white-label",
            "source_image_key": p2_key,
        },
        token,
    )
    if st_t2 != 200 or not t2.get("image_url"):
        raise RuntimeError(f"p2 thumb failed: {st_t2} {t2}")
    store.update_project(p2["project_id"], status="DELIVERABLE_READY")

    # Seed 6 real DB-backed public community videos (2 A, 2 B, 2 C) across all 4 Figma styles
    community_seeds = [
        ("creator-living", "A", "초경량 방풍 우산", ["시속 300km 강풍 버팀"], "jet-umbrella-v1.webp", ["시속 300km 제트엔진", "뒤에서 우산을 펴면?"], "white-label", "300km", None, "시속 300km 제트엔진 앞에서도 안 뒤집히는 방풍 우산"),
        ("creator-home", "A", "진공 보온 텀블러", ["24시간 얼음 유지"], "ps2-eoljukah-v3.webp", ["영하 15도 서울 카페", "전원 '얼죽아' 생존 미션"], "invert-box", "얼죽아", None, "영하 15도 한파에도 얼음이 그대로 유지되는 진공 텀블러"),
        ("creator-clean", "B", "매직 방수 댐 테이프", ["실리콘 즉시 방수"], "dam-tape-bulge.webp", ["댐 균열 테이프 100겹", "몇 초 버틸까?"], "white-label", "100겹", None, "누수 틈새 한 번에 막는 실리콘 방수 댐 테이프"),
        ("creator-living", "B", "초강력 실리콘 실란트", ["욕실 곰팡이 차단"], "dam-tape-ragdoll.webp", ["POV: 100톤 수압 댐 균열을", "테이프 100겹으로 막아보다가", "통째로 날아간 나"], "pov-bar", "100겹", None, "수압 테스트까지 버티는 초강력 욕실 방수 실란트"),
        ("creator-clean", "C", "피에브 에어워셔", ["냄새 분자 분해"], "piev-studio-fullshot.webp", ["피에브", "에어워셔"], "serif-outline", None, "냄새 덮지 말고 잡으세요!", "냄새 덮지 말고 공기를 바로 씻어내는 에어워셔"),
        ("creator-home", "C", "무소음 휴대용 목풍기", ["저소음 3단 강풍"], "ps2-subway-hero.webp", ["POV: 한국 드라마 보고 왔는데", "출근길 서울 2호선에", "처음 타버린 나"], "pov-bar", "2호선", None, "출근길 2호선에서도 조용하고 시원한 휴대용 목풍기"),
    ]
    for uid, htype, pname, facts, asset_file, hlines, style, hi_word, badge_txt, cap in community_seeds:
        ctok = creator_tokens[uid]
        st_cp, cp = _api(
            backend_url,
            "POST",
            "/v1/projects",
            {"product": {"name": pname, "category": "living", "verified_facts": facts}, "selected_types": [htype], "flow_mode": "guide_first"},
            ctok,
        )
        if st_cp != 201:
            raise RuntimeError(f"community create failed: {st_cp} {cp}")
        cpid = cp["project_id"]
        ckey = _upload_asset_png(backend_url, ctok, uid, cpid, asset_file)
        t_payload: dict[str, object] = {"headline_lines": hlines, "style": style, "source_image_key": ckey}
        if hi_word:
            t_payload["highlight_word"] = hi_word
        if badge_txt:
            t_payload["badge"] = badge_txt
        st_ct, ct_body = _api(backend_url, "POST", f"/v1/projects/{cpid}/thumbnail", t_payload, ctok)
        if st_ct != 200 or not ct_body.get("image_url"):
            raise RuntimeError(f"community thumb failed: {st_ct} {ct_body}")
        store.update_project(cpid, status="DELIVERABLE_READY")
        st_pub, pub_body = _api(
            backend_url,
            "PATCH",
            f"/v1/projects/{cpid}/publish",
            {"is_public": True, "caption": cap},
            ctok,
        )
        if st_pub != 200 or not pub_body.get("is_public"):
            raise RuntimeError(f"community publish failed: {st_pub} {pub_body}")

    print(
        json.dumps(
            {
                "user_id": user.user_id,
                "user_token": token,
                "admin_user_id": admin_user.user_id,
                "admin_token": admin_token,
                "in_progress_id": p1["project_id"],
                "completed_id": p2["project_id"],
                "valid_mp4": str(valid_mp4),
                "short_mp4": str(short_mp4),
                "admin_tpl_mp4": str(admin_tpl_mp4),
            },
            ensure_ascii=False,
        )
    )


def cmd_mint_user(args: argparse.Namespace) -> None:
    store = ProjectStore(args.db_path)
    user = AuthenticatedUser(user_id=args.user_id, email=args.email, name=args.name)
    store.upsert_user(user)
    if args.credits > 0:
        oid = f"ord_seed_{int(time.time() * 1000)}_{os.getpid()}"
        tid = f"txn_seed_{int(time.time() * 1000)}_{os.getpid()}"
        store.create_billing_order(
            order_id=oid,
            user_id=args.user_id,
            package_id="c100",
            credits=int(args.credits),
            amount_krw=12900,
            currency="KRW",
            paddle_price_id="pri_e2e_seed",
            paddle_transaction_id=tid,
        )
        store.complete_billing_order_atomic(
            order_id=oid,
            paddle_transaction_id=tid,
            default_free_videos=0,
        )
    tok, _ = issue_session_token(user, args.session_secret, ttl_days=1)
    print(json.dumps({"user_id": args.user_id, "email": args.email, "token": tok}))


def cmd_webhook(args: argparse.Namespace) -> None:
    payload = {
        "event_id": args.event_id,
        "event_type": "transaction.completed",
        "data": {
            "id": args.transaction_id,
            "status": "completed",
            "custom_data": {
                "order_id": args.order_id,
                "user_id": args.user_id,
                "package_id": args.package_id,
            },
        },
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    secret = "wrong_tampered_secret" if args.tampered else args.webhook_secret
    sig = hmac.new(secret.encode("utf-8"), f"{ts}:".encode("ascii") + raw, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        f"{args.backend_url}/v1/billing/webhooks/paddle",
        data=raw,
        headers={"Content-Type": "application/json", "Paddle-Signature": f"ts={ts};h1={sig}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            status = r.status
            body = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw_err)
        except Exception:
            body = {"raw": raw_err}
    print(json.dumps({"status": status, "body": body}))


def cmd_create_order_and_credit(args: argparse.Namespace) -> None:
    """Create a synthetic pending billing order and immediately settle it via signed webhook (offline-safe)."""
    store = ProjectStore(args.db_path)
    order_id = f"ord_{int(time.time() * 1000)}"
    txn_id = f"txn_{int(time.time() * 1000)}"
    store.create_billing_order(
        order_id=order_id,
        user_id=args.user_id,
        package_id="c100",
        credits=100,
        amount_krw=12900,
        currency="KRW",
        paddle_price_id="pri_e2e_c100",
        paddle_transaction_id=txn_id,
    )
    args.order_id = order_id
    args.transaction_id = txn_id
    args.package_id = "c100"
    args.tampered = False
    cmd_webhook(args)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--temp-root", required=True)
    p_init.add_argument("--db-path", required=True)
    p_init.add_argument("--backend-url", required=True)
    p_init.add_argument("--session-secret", required=True)
    p_init.set_defaults(func=cmd_init)

    p_mint = sub.add_parser("mint-user")
    p_mint.add_argument("--db-path", required=True)
    p_mint.add_argument("--session-secret", required=True)
    p_mint.add_argument("--user-id", required=True)
    p_mint.add_argument("--email", required=True)
    p_mint.add_argument("--name", required=True)
    p_mint.add_argument("--credits", type=int, default=0)
    p_mint.set_defaults(func=cmd_mint_user)

    p_wh = sub.add_parser("webhook")
    p_wh.add_argument("--backend-url", required=True)
    p_wh.add_argument("--webhook-secret", required=True)
    p_wh.add_argument("--event-id", required=True)
    p_wh.add_argument("--order-id", required=True)
    p_wh.add_argument("--transaction-id", required=True)
    p_wh.add_argument("--user-id", required=True)
    p_wh.add_argument("--package-id", default="c100")
    p_wh.add_argument("--tampered", action="store_true")
    p_wh.set_defaults(func=cmd_webhook)

    p_ord = sub.add_parser("create-order-and-credit")
    p_ord.add_argument("--db-path", required=True)
    p_ord.add_argument("--backend-url", required=True)
    p_ord.add_argument("--webhook-secret", required=True)
    p_ord.add_argument("--event-id", required=True)
    p_ord.add_argument("--user-id", required=True)
    p_ord.set_defaults(func=cmd_create_order_and_credit)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
