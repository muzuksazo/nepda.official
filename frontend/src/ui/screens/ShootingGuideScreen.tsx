import {
  Button,
  FlowHeader,
  MobileScreen,
  Note,
  ScreenTitle,
  SkeletonText,
  Stack,
  StepNumber,
} from '../components';

export interface GuideScene {
  instruction?: string;
  duration?: string;
}

export interface ShootingGuideScreenProps {
  scenes?: GuideScene[];
  onBack?: () => void;
  /** 만들기를 멈추고 홈으로 (지금까지 한 단계는 저장돼 있어 홈에서 이어 할 수 있다) */
  onExit?: () => void;
  onUpload?: () => void;
}

/** 안1-6 촬영 가이드 (5/8) */
export function ShootingGuideScreen({ scenes = [{}, {}, {}, {}], onBack, onExit, onUpload }: ShootingGuideScreenProps) {
  return (
    <MobileScreen
      header={<FlowHeader title="촬영 가이드" step={5} onBack={onBack} onExit={onExit} />}
      footer={<Button label="찍은 영상 올리기" isBlock onClick={onUpload} />}
    >
      <ScreenTitle title="이대로만 찍어요" description="훅까지 합쳐 30초 안팎이에요." />

      {/* 온보딩과 같은 번호 원 + 연결선: 순서대로 찍는다는 흐름(유사성·연속성) */}
      <ol aria-label="촬영 순서">
        {scenes.map((scene, i) => (
          <li key={i} className="n-steps__item">
            <StepNumber n={i + 1} />
            <Stack gap={8} style={{ paddingTop: 4 }}>
              <span className="n-bold">장면 {i + 1}</span>
              {scene.instruction ? (
                <span className="n-small n-muted">{scene.instruction}</span>
              ) : (
                <SkeletonText widths={[100, 62]} />
              )}
            </Stack>
            <div style={{ paddingTop: 4 }}>
              {scene.duration ? (
                <span className="n-small n-bold">{scene.duration}</span>
              ) : (
                <span
                  className="n-shimmer"
                  style={{ display: 'inline-block', width: 28, height: 14, borderRadius: 4 }}
                  aria-hidden="true"
                />
              )}
            </div>
          </li>
        ))}
      </ol>

      <Note title="찍고 오면 여기서 이어져요.">
        <span className="n-small n-muted">홈의 내 영상에서 언제든 다시 들어와 영상을 올릴 수 있어요.</span>
      </Note>
    </MobileScreen>
  );
}
