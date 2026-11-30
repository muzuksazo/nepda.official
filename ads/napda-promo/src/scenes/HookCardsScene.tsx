import type React from "react";
import { Interactive, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, DISPLAY, SANS, linear, pop, ramp } from "../theme";

// 예시 제품명은 README의 실측 테스트 제품을 그대로 쓴다
const PRODUCT = "초강력 방수 테이프";

const Field: React.FC<{
  readonly title: string;
  readonly children: React.ReactNode;
}> = ({ title, children }) => (
  <div>
    <div
      style={{
        fontFamily: SANS,
        fontWeight: 700,
        fontSize: 30,
        color: "#5E5C55",
        marginBottom: 14,
      }}
    >
      {title}
    </div>
    <div
      style={{
        height: 96,
        borderRadius: 22,
        border: "3px solid #D6D4CC",
        padding: "0 30px",
        display: "flex",
        alignItems: "center",
        fontFamily: SANS,
        fontWeight: 700,
        fontSize: 42,
        color: C.black,
      }}
    >
      {children}
    </div>
  </div>
);

// A·B·C 설명은 backend/app/projects_router.py HOOK_TYPE_CATALOG 요약
const HOOKS = [
  { type: "A", title: "뜻밖의 상황으로 시작", sub: "제품과 무관한 장면" },
  { type: "B", title: "원리·정보로 시작", sub: "보다 보면 제품과 연결" },
  { type: "C", title: "불편을 바로 짚기", sub: "첫 컷부터 제품 장점" },
] as const;

const HookCardsSceneInner = () => {
  const frame = useCurrentFrame();
  const typed = Math.round(linear(frame, 24, 60) * PRODUCT.length);
  const formOut = ramp(frame, 150, 14);
  const caret = Math.floor(frame / 8) % 2 === 0;

  return (
    <>
      <Stage>
        {/* 제품 정보 입력 */}
        <div
          style={{
            position: "absolute",
            left: 70,
            top: 150,
            width: 780,
            padding: 50,
            boxSizing: "border-box",
            borderRadius: 44,
            background: C.white,
            display: "flex",
            flexDirection: "column",
            gap: 38,
            opacity: ramp(frame, 0, 8) * (1 - formOut),
            translate: `0px ${(1 - ramp(frame, 0, 16)) * 60 - formOut * 120}px`,
            scale: String(1 - formOut * 0.12),
          }}
        >
          <div
            style={{
              fontFamily: DISPLAY,
              fontWeight: 700,
              fontSize: 50,
              color: C.black,
            }}
          >
            제품 정보
          </div>
          <Field title="제품명">
            {PRODUCT.slice(0, typed)}
            <span style={{ opacity: caret ? 1 : 0, marginLeft: 4 }}>|</span>
          </Field>
          <Field title="카테고리">
            <span
              style={{
                opacity: ramp(frame, 100, 8),
                padding: "10px 26px",
                borderRadius: 999,
                background: C.black,
                color: C.white,
                fontSize: 34,
              }}
            >
              자취·생활
            </span>
          </Field>
        </div>

        {/* A·B·C 훅 시안 */}
        {HOOKS.map((h, i) => {
          const at = 162 + i * 14;
          return (
            <div
              key={h.type}
              style={{
                position: "absolute",
                left: 50,
                top: 90 + i * 290,
                width: 820,
                height: 250,
                boxSizing: "border-box",
                padding: "0 44px",
                borderRadius: 40,
                background: C.surfaceWeak,
                border: `3px solid ${C.border}`,
                display: "flex",
                alignItems: "center",
                gap: 40,
                opacity: ramp(frame, at, 8),
                translate: `${(1 - ramp(frame, at, 18)) * 220}px 0px`,
                rotate: `${(1 - ramp(frame, at, 18)) * 5}deg`,
              }}
            >
              <div
                style={{
                  width: 136,
                  height: 136,
                  borderRadius: 34,
                  background: C.lime,
                  color: C.black,
                  fontFamily: DISPLAY,
                  fontWeight: 700,
                  fontSize: 96,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                  scale: String(pop(frame, at + 4, 16)),
                }}
              >
                {h.type}
              </div>
              <div>
                <div
                  style={{
                    fontFamily: DISPLAY,
                    fontWeight: 700,
                    fontSize: 58,
                    color: C.white,
                    letterSpacing: "-0.02em",
                  }}
                >
                  {h.title}
                </div>
                <div
                  style={{
                    marginTop: 10,
                    fontFamily: SANS,
                    fontWeight: 600,
                    fontSize: 38,
                    color: C.textTertiary,
                  }}
                >
                  {h.sub}
                </div>
              </div>
            </div>
          );
        })}
      </Stage>
      <Caption
        at={6}
        gap={150}
        lines={[
          <span key="a">제품 정보만 넣으면</span>,
          <span key="b">
            훅 시안 <Hi>3가지</Hi>
          </span>,
        ]}
      />
    </>
  );
};

export const HookCardsScene = Interactive.create({
  Component: HookCardsSceneInner,
  layout: "absolute-fill",
});
