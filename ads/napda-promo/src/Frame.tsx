import type React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { C, DISPLAY, ramp } from "./theme";

/** 장면 그림을 그리는 기준 상자 크기. 세로·가로 판 모두 이 상자를 맞춰 넣는다. */
export const STAGE_W = 920;
export const STAGE_H = 1000;

export const useIsWide = () => {
  const { width, height } = useVideoConfig();
  return width > height;
};

/** 장면 그림 자리: 세로 판은 위쪽 가운데, 가로 판은 오른쪽 */
export const Stage: React.FC<{ readonly children: React.ReactNode }> = ({
  children,
}) => {
  const wide = useIsWide();
  return (
    <div
      style={{
        position: "absolute",
        width: STAGE_W,
        height: STAGE_H,
        left: wide ? 940 : 80,
        top: wide ? 40 : 200,
        scale: wide ? "0.9" : "1",
        transformOrigin: wide ? "center center" : "top left",
      }}
    >
      {children}
    </div>
  );
};

/** 강조 단어 (라임) */
export const Hi: React.FC<{
  readonly children: React.ReactNode;
  readonly color?: string;
}> = ({ children, color = C.lime }) => <span style={{ color }}>{children}</span>;

/**
 * 자막: 한 줄씩 아래에서 올라온다.
 * 세로 판은 릴스 하단 버튼 영역(아래 320px)을 피해 그 위에 놓는다.
 */
export const Caption: React.FC<{
  readonly lines: readonly React.ReactNode[];
  readonly at?: number;
  readonly color?: string;
  /** 줄 사이 등장 간격(프레임) */
  readonly gap?: number;
  /** 이 프레임부터 사라진다 */
  readonly out?: number;
}> = ({ lines, at = 4, color = C.white, gap = 9, out }) => {
  const frame = useCurrentFrame();
  const wide = useIsWide();
  return (
    <div
      style={{
        position: "absolute",
        left: wide ? 110 : 80,
        width: wide ? 800 : 920,
        top: wide ? 0 : 1250,
        height: wide ? "100%" : 330,
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        fontFamily: DISPLAY,
        fontWeight: 700,
        fontSize: wide ? 88 : 86,
        lineHeight: 1.24,
        letterSpacing: "-0.02em",
        wordBreak: "keep-all",
        color,
        opacity: out === undefined ? 1 : 1 - ramp(frame, out, 8),
      }}
    >
      {lines.map((line, i) => (
        <div
          key={i}
          style={{
            opacity: ramp(frame, at + i * gap, 12),
            translate: `0px ${(1 - ramp(frame, at + i * gap, 16)) * 46}px`,
          }}
        >
          {line}
        </div>
      ))}
    </div>
  );
};
