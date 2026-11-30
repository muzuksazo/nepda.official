import { CanvasImage, Interactive, staticFile, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, SANS, pop, ramp } from "../theme";

const CtaSceneInner = () => {
  const frame = useCurrentFrame();
  const bob = Math.sin((frame / 30) * Math.PI * 2) * 8;

  return (
    <>
      <Stage>
        <CanvasImage
          src={staticFile("logo.png")}
          style={{
            position: "absolute",
            left: 290,
            top: 20,
            width: 340,
            filter: "invert(1)",
            opacity: ramp(frame, 0, 10),
          }}
        />
        <CanvasImage
          src={staticFile("bear-happy.png")}
          style={{
            position: "absolute",
            left: 110,
            top: 250 + (1 - pop(frame, 4, 22)) * 420 + bob,
            width: 700,
            opacity: ramp(frame, 4, 6),
          }}
        />
        <div
          style={{
            position: "absolute",
            left: 0,
            width: 920,
            top: 860,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <div
            style={{
              padding: "24px 60px",
              borderRadius: 999,
              background: C.white,
              color: C.black,
              fontFamily: SANS,
              fontWeight: 800,
              fontSize: 54,
              letterSpacing: "-0.01em",
              scale: String(pop(frame, 30, 18)),
            }}
          >
            napda.vercel.app
          </div>
        </div>
      </Stage>
      <Caption
        at={14}
        lines={[
          <span key="a">첫 영상</span>,
          <span key="b">
            <Hi>1편 무료</Hi>
          </span>,
        ]}
      />
    </>
  );
};

export const CtaScene = Interactive.create({
  Component: CtaSceneInner,
  layout: "absolute-fill",
});
