import {
  CanvasImage,
  Interactive,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, pop, ramp } from "../theme";

const LogoSceneInner = () => {
  const frame = useCurrentFrame();

  return (
    <>
      <Stage>
        {/* 로고 밑 라임 붓자국 */}
        <div
          style={{
            position: "absolute",
            left: 130,
            top: 700,
            width: 660 * ramp(frame, 14, 16),
            height: 26,
            borderRadius: 13,
            background: C.lime,
            rotate: "-3deg",
          }}
        />
        <CanvasImage
          src={staticFile("logo.png")}
          style={{
            position: "absolute",
            left: 110,
            top: 250,
            width: 700,
            filter: "invert(1)",
            scale: String(0.6 + 0.4 * pop(frame, 4, 18)),
            rotate: `${(1 - ramp(frame, 4, 18)) * -8}deg`,
            opacity: ramp(frame, 4, 6),
          }}
        />
      </Stage>
      <Caption
        at={18}
        lines={[
          <span key="a">
            <Hi>훅</Hi>부터
          </span>,
          <span key="b">만들어 드려요</span>,
        ]}
      />
      {/* 화면 전체 라임 번쩍 */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: C.lime,
          opacity: interpolate(frame, [0, 3, 12], [1, 1, 0], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }),
        }}
      />
    </>
  );
};

export const LogoScene = Interactive.create({
  Component: LogoSceneInner,
  layout: "absolute-fill",
});
