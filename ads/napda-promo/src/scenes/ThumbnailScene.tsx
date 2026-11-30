import { CanvasImage, Interactive, staticFile, useCurrentFrame } from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, ramp } from "../theme";

// asset/thumbnail 의 실제 썸네일 시안 3장
const THUMBS = [
  { src: "thumb-1.png", left: 20, rotate: -6, top: 190 },
  { src: "thumb-2.png", left: 310, rotate: 0, top: 120 },
  { src: "thumb-3.png", left: 600, rotate: 6, top: 190 },
] as const;

const ThumbnailSceneInner = () => {
  const frame = useCurrentFrame();

  return (
    <>
      <Stage>
        {THUMBS.map((t, i) => (
          <div
            key={t.src}
            style={{
              position: "absolute",
              left: t.left,
              top: t.top,
              width: 300,
              height: 533,
              borderRadius: 32,
              overflow: "hidden",
              outline: `6px solid ${i === 1 ? C.lime : C.surfaceStrong}`,
              rotate: `${t.rotate * ramp(frame, i * 6, 18)}deg`,
              opacity: ramp(frame, i * 6, 8),
              translate: `0px ${(1 - ramp(frame, i * 6, 20)) * 260}px`,
              scale: i === 1 ? "1.12" : "1",
              zIndex: i === 1 ? 2 : 1,
              boxShadow: "0 24px 60px rgba(0,0,0,0.55)",
            }}
          >
            <CanvasImage
              src={staticFile(t.src)}
              style={{ width: "100%", height: "100%" }}
            />
          </div>
        ))}
      </Stage>
      <Caption
        at={12}
        lines={[
          <span key="a">
            <Hi>썸네일</Hi>도
          </span>,
          <span key="b">스타일 골라 완성</span>,
        ]}
      />
    </>
  );
};

export const ThumbnailScene = Interactive.create({
  Component: ThumbnailSceneInner,
  layout: "absolute-fill",
});
