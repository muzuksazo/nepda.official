import { Track, useVideoConfig } from "remotion";
import { CtaScene } from "./scenes/CtaScene";
import { EmptyHookScene } from "./scenes/EmptyHookScene";
import { HookCardsScene } from "./scenes/HookCardsScene";
import { HookExamplesScene } from "./scenes/HookExamplesScene";
import { LogoScene } from "./scenes/LogoScene";
import { ResultsScene } from "./scenes/ResultsScene";
import { StepsScene } from "./scenes/StepsScene";
import { SwipeScene } from "./scenes/SwipeScene";
import { ThumbnailScene } from "./scenes/ThumbnailScene";
import { C } from "./theme";

/** 60초 광고. 세로(9:16)·가로(16:9) 판이 같은 장면을 쓴다. */
export const Promo = () => {
  const { fps } = useVideoConfig();

  return (
    <Track name="장면">
      <SwipeScene
        name="1 넘겨지는 광고"
        durationInFrames={4 * fps}
        style={{ backgroundColor: C.black }}
      />
      <EmptyHookScene
        name="2 비어 있는 앞부분"
        from={4 * fps}
        durationInFrames={5 * fps}
        style={{ backgroundColor: C.black }}
      />
      <LogoScene
        name="3 냅다 등장"
        from={9 * fps}
        durationInFrames={3 * fps}
        style={{ backgroundColor: C.black }}
      />
      <HookCardsScene
        name="4 제품 정보 → 훅 시안 3가지"
        from={12 * fps}
        durationInFrames={11 * fps}
        style={{ backgroundColor: C.black }}
      />
      <HookExamplesScene
        name="5 A·B·C 예시"
        from={23 * fps}
        durationInFrames={9 * fps}
        style={{ backgroundColor: C.black }}
      />
      <StepsScene
        name="6 먼저 확인하고 업로드"
        from={32 * fps}
        durationInFrames={11 * fps}
        style={{ backgroundColor: C.black }}
      />
      <ResultsScene
        name="7 실제 결과 영상"
        from={43 * fps}
        durationInFrames={8 * fps}
        style={{ backgroundColor: C.black }}
      />
      <ThumbnailScene
        name="8 썸네일"
        from={51 * fps}
        durationInFrames={4 * fps}
        style={{ backgroundColor: C.black }}
      />
      <CtaScene
        name="9 무료로 시작"
        from={55 * fps}
        durationInFrames={5 * fps}
        style={{ backgroundColor: C.black }}
      />
    </Track>
  );
};
