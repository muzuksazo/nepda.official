import { CanvasImage, Interactive, staticFile, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, DISPLAY, SANS, pop, ramp } from "../theme";

const label = {
  fontFamily: SANS,
  fontWeight: 700,
  fontSize: 34,
  color: C.textTertiary,
  marginBottom: 18,
} as const;

const EmptyHookSceneInner = () => {
  const frame = useCurrentFrame();
  const pulse = 0.55 + 0.45 * Math.sin((frame / 30) * Math.PI * 2.2);

  return (
    <>
      <Stage>
        <div
          style={{
            position: "absolute",
            left: 30,
            top: 70,
            width: 860,
            display: "flex",
            gap: 24,
            opacity: ramp(frame, 0, 10),
            translate: `0px ${(1 - ramp(frame, 0, 16)) * 40}px`,
          }}
        >
          {/* 비어 있는 앞부분 */}
          <div style={{ width: 300 }}>
            <div style={{ ...label, color: C.lime }}>앞부분 (훅)</div>
            <div
              style={{
                height: 440,
                borderRadius: 32,
                border: `6px dashed ${C.lime}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontFamily: DISPLAY,
                fontWeight: 700,
                fontSize: 230,
                color: C.lime,
                opacity: pulse,
              }}
            >
              ?
            </div>
          </div>
          {/* 이미 찍어 둔 본편 */}
          <div style={{ flex: 1 }}>
            <div style={label}>본편 · 내 촬영본</div>
            <div
              style={{
                height: 440,
                borderRadius: 32,
                background: C.surfaceWeak,
                border: `3px solid ${C.border}`,
                padding: 22,
                display: "flex",
                gap: 16,
                boxSizing: "border-box",
              }}
            >
              {[0, 1, 2].map((i) => (
                <div
                  key={i}
                  style={{
                    flex: 1,
                    borderRadius: 20,
                    background: `linear-gradient(170deg, ${C.surfaceStrong}, ${C.surfaceBase})`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    scale: String(pop(frame, 8 + i * 5, 16)),
                  }}
                >
                  <div
                    style={{
                      width: 0,
                      height: 0,
                      borderLeft: `34px solid ${C.gray}`,
                      borderTop: "22px solid transparent",
                      borderBottom: "22px solid transparent",
                      marginLeft: 8,
                    }}
                  />
                </div>
              ))}
            </div>
          </div>
        </div>
        <CanvasImage
          src={staticFile("bear-lying.png")}
          style={{
            position: "absolute",
            left: 190,
            top: 560 + (1 - ramp(frame, 22, 20)) * 120,
            width: 560,
            opacity: ramp(frame, 22, 10),
          }}
        />
      </Stage>
      <Caption
        at={8}
        lines={[
          <span key="a">제품은 찍었는데,</span>,
          <span key="b">
            <Hi>시작</Hi>을 뭘로 하지?
          </span>,
        ]}
      />
    </>
  );
};

export const EmptyHookScene = Interactive.create({
  Component: EmptyHookSceneInner,
  layout: "absolute-fill",
});
