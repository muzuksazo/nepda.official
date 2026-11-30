import { Video } from "@remotion/media";
import {
  Interactive,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Caption, Hi, Stage } from "../Frame";
import { C, SANS, ramp } from "../theme";

const phone = {
  position: "absolute",
  borderRadius: 40,
  overflow: "hidden",
  outline: `8px solid ${C.surfaceStrong}`,
  background: C.black,
} as const;

const ResultsSceneInner = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <>
      <Stage>
        <div
          style={{
            position: "absolute",
            left: 0,
            width: 920,
            top: 30,
            textAlign: "center",
            fontFamily: SANS,
            fontWeight: 700,
            fontSize: 40,
            color: C.textTertiary,
            opacity: ramp(frame, 10, 12),
          }}
        >
          냅다로 만든 실제 영상
        </div>
        <div
          style={{
            ...phone,
            left: 10,
            top: 230,
            width: 300,
            height: 533,
            rotate: "-5deg",
            opacity: ramp(frame, 6, 8),
            translate: `0px ${(1 - ramp(frame, 6, 20)) * 300}px`,
          }}
        >
          <Video
            name="결과 영상 왼쪽"
            src={staticFile("result-a.mp4")}
            trimBefore={2 * fps}
            muted
            objectFit="cover"
            style={{ width: "100%", height: "100%" }}
          />
        </div>
        <div
          style={{
            ...phone,
            left: 610,
            top: 230,
            width: 300,
            height: 533,
            rotate: "5deg",
            opacity: ramp(frame, 12, 8),
            translate: `0px ${(1 - ramp(frame, 12, 20)) * 300}px`,
          }}
        >
          <Video
            name="결과 영상 오른쪽"
            src={staticFile("result-c.mp4")}
            trimBefore={2 * fps}
            muted
            objectFit="cover"
            style={{ width: "100%", height: "100%" }}
          />
        </div>
        <div
          style={{
            ...phone,
            left: 270,
            top: 130,
            width: 380,
            height: 676,
            opacity: ramp(frame, 0, 8),
            translate: `0px ${(1 - ramp(frame, 0, 20)) * 300}px`,
            boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
          }}
        >
          <Video
            name="결과 영상 가운데"
            src={staticFile("result-b.mp4")}
            trimBefore={3 * fps}
            muted
            objectFit="cover"
            style={{ width: "100%", height: "100%" }}
          />
        </div>
        {/* 구성 표시 */}
        <div
          style={{
            position: "absolute",
            left: 0,
            width: 920,
            top: 868,
            display: "flex",
            justifyContent: "center",
            gap: 18,
          }}
        >
          {["훅", "본편", "엔드카드", "썸네일"].map((t, i) => (
            <div
              key={t}
              style={{
                padding: "14px 34px",
                borderRadius: 999,
                background: C.lime,
                color: C.black,
                fontFamily: SANS,
                fontWeight: 800,
                fontSize: 38,
                opacity: ramp(frame, 30 + i * 12, 8),
                translate: `0px ${(1 - ramp(frame, 30 + i * 12, 14)) * 30}px`,
              }}
            >
              {t}
            </div>
          ))}
        </div>
      </Stage>
      <Caption
        at={20}
        lines={[
          <span key="a">훅 + 본편 + 엔드카드</span>,
          <span key="b">
            <Hi>썸네일</Hi>까지
          </span>,
        ]}
      />
    </>
  );
};

export const ResultsScene = Interactive.create({
  Component: ResultsSceneInner,
  layout: "absolute-fill",
});
