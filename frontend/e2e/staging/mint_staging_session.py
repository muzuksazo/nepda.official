"""staging 전용 테스트 세션 토큰 발급기.

`NAPDA_SESSION_SECRET` 환경변수가 있으면 그것을 쓰고, 없으면 gcloud Secret Manager 의
staging 전용 시크릿(`napda-staging-session-secret`)을 읽는다. 운영 시크릿은 절대 읽지 않는다.
토큰은 표준 출력 JSON 으로만 내보내고 파일에 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.auth import AuthenticatedUser, issue_session_token  # noqa: E402

GCP_PROJECT = os.environ.get("NAPDA_GCP_PROJECT", "gentle-voltage-464223-h6")
SECRET_NAME = os.environ.get("NAPDA_SESSION_SECRET_NAME", "napda-staging-session-secret")


def _resolve_secret() -> str:
    direct = (os.environ.get("NAPDA_SESSION_SECRET") or "").strip()
    if direct:
        return direct
    if "staging" not in SECRET_NAME:
        raise SystemExit(f"거부: staging 시크릿만 허용합니다 (요청: {SECRET_NAME})")
    gcloud_bin = (
        os.environ.get("NAPDA_GCLOUD_BIN")
        or shutil.which("gcloud")
        or str(Path.home() / "google-cloud-sdk/bin/gcloud")
    )
    if not Path(gcloud_bin).exists():
        raise SystemExit("NAPDA_SESSION_SECRET 환경변수도 없고 gcloud 도 찾지 못했습니다.")
    proc = subprocess.run(
        [gcloud_bin, "secrets", "versions", "access", "latest", "--secret", SECRET_NAME, "--project", GCP_PROJECT],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SystemExit(f"staging 시크릿({SECRET_NAME}) 읽기 실패: 이 계정에 Secret Manager 읽기 권한이 있는지 확인하세요.")
    return proc.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="냅다 staging 테스터")
    args = parser.parse_args()

    user = AuthenticatedUser(user_id=args.user_id, email=args.email, name=args.name, picture=None)
    token, expires_at = issue_session_token(user, _resolve_secret(), ttl_days=1)
    print(json.dumps({"user_id": args.user_id, "email": args.email, "token": token, "expires_at": expires_at}))


if __name__ == "__main__":
    main()
