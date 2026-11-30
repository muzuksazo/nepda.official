import { Interactive, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, DISPLAY, SANS, pop, ramp } from "../theme";

// 예시 문장은 backend/app/projects_router.py HOOK_TYPE_CATALOG의 example_hook 그대로
const EXAMPLES = [
  {
    type: "A",
    kind: "뜻밖의 상황",
    quote:
      "어젯밤 밀실 금고에 보관된 흔적이 1초 만에 감쪽같이 사라졌습니다",
  },
  {
    type: "B",
    kind: "원리·정보",
    quote:
      "뇌도 심장도 없는데 6억 년 넘게 살아남은 바다의 원시 생명체는 구멍으로 모든 걸 빨아들입니다",
  },
  {
    type: "C",
    kind: "불편 직격",
    quote: "행주로 닦아도 물자국만 번지고 금방 찝찝해지죠",
  },
] as const;

const PER = 90;

const HookExamplesSceneInner = () => {
  const frame = useCurrentFrame();
  const index = Math.min(EXAMPLES.length - 1, Math.floor(frame / PER));
  const local = frame - index * PER;
  const ex = EXAMPLES[index];
  const leaving = index < EXAMPLES.length - 1 ? ramp(local, PER - 8, 8) : 0;

  return (
    <>
      <Stage>
        {/* A·B·C 탭 */}
        <div
          style={{
            position: "absolute",
            left: 60,
            top: 40,
            display: "flex",
            gap: 20,
          }}
        >
          {EXAMPLES.map((e, i) => (
            <div
              key={e.type}
              style={{
                width: 120,
                height: 120,
                borderRadius: 30,
                background: i === index ? C.lime : C.surfaceBase,
                color: i === index ? C.black : C.textTertiary,
                fontFamily: DISPLAY,
                fontWeight: 700,
                fontSize: 78,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                scale: String(i === index ? 0.85 + 0.15 * pop(local, 0, 14) : 0.85),
              }}
            >
              {e.type}
            </div>
          ))}
        </div>
        {/* 예시 훅 대사 */}
        <div
          style={{
            position: "absolute",
            left: 40,
            top: 220,
            width: 840,
            minHeight: 640,
            boxSizing: "border-box",
            padding: "56px 56px 60px",
            borderRadius: 48,
            background: C.surfaceWeak,
            border: `3px solid ${C.border}`,
            opacity: ramp(local, 0, 8) * (1 - leaving),
            translate: `${(1 - ramp(local, 0, 16)) * 120 - leaving * 120}px 0px`,
          }}
        >
          <div
            style={{
              fontFamily: SANS,
              fontWeight: 700,
              fontSize: 38,
              color: C.lime,
              marginBottom: 30,
            }}
          >
            {ex.type}안 예시 · {ex.kind}
          </div>
          <div
            style={{
              fontFamily: DISPLAY,
              fontWeight: 700,
              fontSize: 64,
              lineHeight: 1.36,
              letterSpacing: "-0.02em",
              color: C.white,
              wordBreak: "keep-all",
            }}
          >
            “{ex.quote}”
          </div>
        </div>
      </Stage>
      <Caption
        at={4}
        lines={[
          <span key="a">같은 제품,</span>,
          <span key="b">
            <Hi>시작이 다른</Hi> 3가지
          </span>,
        ]}
      />
    </>
  );
};

export const HookExamplesScene = Interactive.create({
  Component: HookExamplesSceneInner,
  layout: "absolute-fill",
});
