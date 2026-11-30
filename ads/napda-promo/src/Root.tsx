import { Composition, Folder } from "remotion";
import { Promo } from "./Promo";
import { CtaScene } from "./scenes/CtaScene";
import { EmptyHookScene } from "./scenes/EmptyHookScene";
import { HookCardsScene } from "./scenes/HookCardsScene";
import { HookExamplesScene } from "./scenes/HookExamplesScene";
import { LogoScene } from "./scenes/LogoScene";
import { ResultsScene } from "./scenes/ResultsScene";
import { StepsScene } from "./scenes/StepsScene";
import { SwipeScene } from "./scenes/SwipeScene";
import { ThumbnailScene } from "./scenes/ThumbnailScene";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="PromoVertical"
        component={Promo}
        width={1080}
        height={1920}
        fps={30}
        durationInFrames={1800}
      />
      <Composition
        id="PromoWide"
        component={Promo}
        width={1920}
        height={1080}
        fps={30}
        durationInFrames={1800}
      />
      <Folder name="Scenes">
        <Composition
          id="SwipeScene"
          component={SwipeScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={120}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="EmptyHookScene"
          component={EmptyHookScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={150}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="LogoScene"
          component={LogoScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={90}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="HookCardsScene"
          component={HookCardsScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={330}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="StepsScene"
          component={StepsScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={330}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="ResultsScene"
          component={ResultsScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={240}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="CtaScene"
          component={CtaScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={150}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="HookExamplesScene"
          component={HookExamplesScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={270}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
        <Composition
          id="ThumbnailScene"
          component={ThumbnailScene}
          width={1080}
          height={1920}
          fps={30}
          durationInFrames={120}
          defaultProps={{ style: { backgroundColor: "#1A1A1A" } }}
        />
      </Folder>
    </>
  );
};
