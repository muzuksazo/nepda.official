import type React from "react";
import { Interactive, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, DISPLAY, linear, pop, ramp } from "../theme";

const Step: React.FC<{
  readonly index: number;
  readonly title: string;
  readonly at: number;
  readonly doneAt: number;
  readonly children: React.ReactNode;
}> = ({ index, title, at, doneAt, children }) => {
  const frame = useCurrentFrame();
  const active = frame >= at;
  const done = pop(frame, doneAt, 14);
  return (
    <div
      style={{
        position: "absolute",
        left: 50,
        top: 20 + index * 245,
        width: 820,
        height: 225,
        boxSizing: "border-box",
        padding: "26px 40px",
        borderRadius: 40,
        background: active ? C.selectedBg : C.surfaceWeak,
        border: `3px solid ${active ? C.lime : C.border}`,
        opacity: 0.35 + 0.65 * ramp(frame, at, 10),
        translate: `0px ${(1 - ramp(frame, 0 + index * 5, 16)) * 50}px`,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <div
          style={{
            width: 68,
            height: 68,
            borderRadius: 34,
            background: C.lime,
            color: C.black,
            fontFamily: DISPLAY,
            fontWeight: 700,
            fontSize: 42,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {index + 1}
        </div>
        <div
          style={{
            fontFamily: DISPLAY,
            fontWeight: 700,
            fontSize: 56,
            color: C.white,
            flex: 1,
          }}
        >
          {title}
        </div>
        <div
          style={{
            fontFamily: DISPLAY,
            fontWeight: 700,
            fontSize: 40,
            color: C.lime,
            scale: String(done),
          }}
        >
          확인 ✓
        </div>
      </div>
      <div style={{ marginTop: 22 }}>{children}</div>
    </div>
  );
};

const StepsSceneInner = () => {
  const frame = useCurrentFrame();

  return (
    <>
      <Stage>
        <Step index={0} title="글 시나리오" at={8} doneAt={56}>
          {[0.92, 0.7].map((w, i) => (
            <div
              key={i}
              style={{
                height: 22,
                borderRadius: 11,
                marginBottom: 16,
                background: C.surfaceStrong,
                width: `${w * 100 * ramp(frame, 14 + i * 10, 22)}%`,
              }}
            />
          ))}
        </Step>
        <Step index={1} title="이미지 콘티" at={76} doneAt={128}>
          <div style={{ display: "flex", gap: 18 }}>
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                style={{
                  flex: 1,
                  height: 80,
                  borderRadius: 16,
                  background: `linear-gradient(160deg, ${C.surfaceStrong}, ${C.surfaceBase})`,
                  border: `2px solid ${C.border}`,
                  scale: String(pop(frame, 82 + i * 8, 14)),
                }}
              />
            ))}
          </div>
        </Step>
        <Step index={2} title="촬영 가이드" at={168} doneAt={220}>
          <div style={{ display: "flex", gap: 18 }}>
            {["컷 1", "컷 2", "컷 3"].map((t, i) => (
              <div
                key={t}
                style={{
                  flex: 1,
                  height: 80,
                  borderRadius: 16,
                  background: C.surfaceBase,
                  color: C.gray,
                  fontFamily: DISPLAY,
                  fontWeight: 700,
                  fontSize: 36,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  opacity: ramp(frame, 174 + i * 10, 10),
                }}
              >
                {t}
              </div>
            ))}
          </div>
        </Step>
        <Step index={3} title="촬영본 업로드" at={244} doneAt={300}>
          <div
            style={{
              height: 30,
              borderRadius: 15,
              background: C.surfaceStrong,
              marginTop: 22,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                borderRadius: 15,
                background: C.lime,
                width: `${linear(frame, 250, 46) * 100}%`,
              }}
            />
          </div>
        </Step>
      </Stage>
      <Caption
        at={6}
        out={158}
        lines={[
          <span key="a">영상 만들기 전에</span>,
          <span key="b">
            <Hi>글과 콘티</Hi>로 먼저 확인
          </span>,
        ]}
      />
      <Caption
        at={170}
        lines={[
          <span key="a">
            <Hi>촬영 가이드</Hi>대로 찍어
          </span>,
          <span key="b">영상만 올리세요</span>,
        ]}
      />
    </>
  );
};

export const StepsScene = Interactive.create({
  Component: StepsSceneInner,
  layout: "absolute-fill",
});
