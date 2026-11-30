#!/usr/bin/env bash
# 광고에 쓰는 재료를 저장소 원본에서 public/ 으로 모은다.
# 영상(*.mp4)은 저장소 .gitignore 에 걸려 커밋되지 않으므로, 새로 받은 사람은 이 스크립트를 먼저 돌린다.
#   bash ads/napda-promo/scripts/prepare-assets.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PUB="$ROOT/ads/napda-promo/public"
TPL="$ROOT/backend/data/templates/track_a"
mkdir -p "$PUB/hooks" "$PUB/story" "$PUB/footage" "$PUB/brand" "$PUB/fonts"

# 1) 브랜드: 로고, 냅다곰, 글꼴
sips -Z 1400 "$ROOT/asset/logo/logo.png" --out "$PUB/brand/logo.png" >/dev/null
for pair in "lyingdown:bear-lying" "happy:bear-happy" "holding_clapboard:bear-clapboard" "surprised:bear-surprised"; do
  sips -Z 900 "$ROOT/asset/Character/${pair%%:*}.png" --out "$PUB/brand/${pair##*:}.png" >/dev/null
done
cp "$ROOT/frontend/src/assets/fonts/Paperlogy-7Bold.woff2" "$ROOT/frontend/src/assets/fonts/OFL.txt" "$PUB/fonts/"

# 2) 냅다가 붙여 주는 실제 훅 영상 (A 유형 템플릿, 저장소에 커밋돼 있음)
enc() { # 입력, 출력, 길이(초)
  ffmpeg -v error -y -i "$1" -t "$3" -an -vf "scale=720:1280:flags=lanczos,fps=30" \
    -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -movflags +faststart "$2"
}
enc "$TPL/a_domino_docu_3d.mp4"       "$PUB/hooks/domino.mp4"       9.9
enc "$TPL/a_jet_umbrella_3d.mp4"      "$PUB/hooks/jet.mp4"          10
enc "$TPL/a_ps2_eoljukah_cafe.mp4"    "$PUB/hooks/cafe.mp4"         10
enc "$TPL/a_office_revenge_drama.mp4" "$PUB/hooks/office.mp4"       10

# 3) 그림 콘티 4장: 앱과 같은 방식으로 훅 영상에서 장면을 뽑는다
i=1
for t in 1.6 4.6 7.6 9.4; do
  ffmpeg -v error -y -ss "$t" -i "$TPL/a_domino_docu_3d.mp4" -frames:v 1 -vf "scale=720:-2" -q:v 3 "$PUB/story/domino-$i.jpg"
  i=$((i + 1))
done

# 4) 사용자가 찍는 제품 영상 샘플 (로컬 E2E 용 촬영본. backend/data 는 커밋되지 않는다)
CLIP="$ROOT/backend/data/e2e_clips/1_sponge_block_15s.mp4"
if [ -f "$CLIP" ]; then
  ffmpeg -v error -y -i "$CLIP" -an -vf "scale=720:1280:flags=lanczos,fps=30" \
    -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -movflags +faststart "$PUB/footage/sponge.mp4"
else
  echo "경고: $CLIP 이 없어 촬영 샘플을 만들지 못했습니다." >&2
fi

echo "재료 준비 끝: $PUB"
