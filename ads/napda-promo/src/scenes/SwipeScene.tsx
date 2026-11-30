import type React from "react";
import { Interactive, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, DISPLAY, SANS, linear, ramp } from "../theme";

const PHONE_W = 440;
const PHONE_H = 900;

const AdCard: React.FC<{
  readonly headline: string;
  readonly button: string;
  readonly tone: string;
}> = ({ headline, button, tone }) => (
  <div
    style={{
      width: PHONE_W,
      height: PHONE_H,
      background: tone,
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      gap: 34,
      position: "relative",
    }}
  >
    <div
      style={{
        position: "absolute",
        top: 54,
        left: 30,
        padding: "8px 18px",
        borderRadius: 10,
        background: "rgba(255,255,255,0.18)",
        color: C.white,
        fontFamily: SANS,
        fontWeight: 700,
        fontSize: 26,
      }}
    >
      광고
    </div>
    <div
      style={{
        width: 210,
        height: 210,
        borderRadius: 36,
        background: C.gray,
        opacity: 0.9,
      }}
    />
    <div
      style={{
        fontFamily: DISPLAY,
        fontWeight: 700,
        fontSize: 44,
        color: C.white,
        textAlign: "center",
        whiteSpace: "pre-line",
        lineHeight: 1.25,
      }}
    >
      {headline}
    </div>
    <div
      style={{
        padding: "16px 44px",
        borderRadius: 999,
        background: C.white,
        color: C.black,
        fontFamily: SANS,
        fontWeight: 700,
        fontSize: 28,
      }}
    >
      {button}
    </div>
  </div>
);

const SwipeSceneInner = () => {
  const frame = useCurrentFrame();
  // 3초를 재는 막대가 차기도 전에 넘겨진다
  const swipe1 = ramp(frame, 40, 9);
  const swipe2 = ramp(frame, 68, 9);
  const offset = swipe1 + swipe2;
  const thumb = (start: number) => linear(frame, start - 6, 16);
  const thumbT = frame < 60 ? thumb(40) : thumb(68);

  return (
    <>
      <Stage>
        <div
          style={{
            position: "absolute",
            left: 240,
            top: 50,
            width: PHONE_W,
            height: PHONE_H,
            borderRadius: 60,
            overflow: "hidden",
            outline: `12px solid ${C.surfaceStrong}`,
            background: C.black,
            scale: String(0.92 + 0.08 * ramp(frame, 0, 16)),
            opacity: ramp(frame, 0, 8),
          }}
        >
          <div style={{ translate: `0px ${-offset * PHONE_H}px` }}>
            <AdCard
              headline={"신제품 출시!\n지금 확인하세요"}
              button="구매하기"
              tone="linear-gradient(160deg, #4b4a44, #262623)"
            />
            <AdCard
              headline="이 제품, 써 보셨나요?"
              button="자세히 보기"
              tone="linear-gradient(160deg, #3b4252, #20242e)"
            />
            <AdCard
              headline="또 광고입니다"
              button="더 알아보기"
              tone="linear-gradient(160deg, #52403b, #2a211f)"
            />
          </div>
          {/* 3초 막대 */}
          <div
            style={{
              position: "absolute",
              top: 24,
              left: 30,
              right: 30,
              height: 8,
              borderRadius: 4,
              background: "rgba(255,255,255,0.25)",
            }}
          >
            <div
              style={{
                width: `${
                  (frame < 44
                    ? linear(frame, 4, 90)
                    : frame < 72
                      ? linear(frame, 48, 90)
                      : linear(frame, 76, 90)) * 100
                }%`,
                height: "100%",
                borderRadius: 4,
                background: C.lime,
              }}
            />
          </div>
          {/* 넘기는 엄지 */}
          <div
            style={{
              position: "absolute",
              left: 290,
              top: 640 - thumbT * 380,
              width: 96,
              height: 96,
              borderRadius: 48,
              background: "rgba(255,255,255,0.55)",
              border: "4px solid rgba(255,255,255,0.9)",
              opacity: Math.sin(Math.PI * thumbT),
            }}
          />
        </div>
      </Stage>
      <Caption
        at={2}
        lines={[
          <Hi key="a">3초.</Hi>,
          <span key="b">내 광고가 넘겨지는 시간</span>,
        ]}
      />
    </>
  );
};

export const SwipeScene = Interactive.create({
  Component: SwipeSceneInner,
  layout: "absolute-fill",
});
