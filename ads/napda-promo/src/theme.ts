import { loadFont } from "@remotion/fonts";
import { Easing, interpolate, staticFile } from "remotion";

// 색·글꼴은 저장소 루트 DESIGN.md 기준
export const C = {
  black: "#1A1A1A",
  lime: "#D6FF3F",
  white: "#FFFFFF",
  gray: "#E5E5E5",
  surfaceWeak: "#262623",
  surfaceBase: "#30302B",
  surfaceStrong: "#3F3E38",
  border: "#494842",
  textTertiary: "#A8A69D",
  selectedBg: "#2A2E1B",
} as const;

export const DISPLAY =
  '"Paperlogy", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
export const SANS =
  '"Pretendard Variable", Pretendard, -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';

loadFont({
  family: "Paperlogy",
  url: staticFile("Paperlogy-7Bold.woff2"),
  weight: "700",
}).catch((err) => console.error("Paperlogy 글꼴을 불러오지 못했습니다", err));

const OUT = Easing.bezier(0.16, 1, 0.3, 1);

/** start 프레임부터 dur 프레임 동안 0→1 (부드럽게 감속) */
export const ramp = (frame: number, start: number, dur = 14) =>
  interpolate(frame, [start, start + dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: OUT,
  });

/** 살짝 튀어 오르는 0→1 */
export const pop = (frame: number, start: number, dur = 18) =>
  interpolate(frame, [start, start + dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.34, 1.56, 0.64, 1),
  });

/** 일정한 속도의 0→1 */
export const linear = (frame: number, start: number, dur: number) =>
  interpolate(frame, [start, start + dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
