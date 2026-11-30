import { ImageIcon } from '../icons';
import { Badge, Button, FlowHeader, MediaPlaceholder, MobileScreen, Note, ScreenTitle, SkeletonText, Stack } from '../components';
import type { HookType } from './flowData';

export interface StoryboardScene {
  imageUrl?: string;
  caption?: string;
}

export interface StoryboardScreenProps {
  hookType: HookType;
  scenes?: StoryboardScene[];
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  onBack?: () => void;
  /** 만들기를 멈추고 홈으로 (지금까지 한 단계는 저장돼 있어 홈에서 이어 할 수 있다) */
  onExit?: () => void;
  onShootingGuide?: () => void;
}

/** 안1-5 시안 확인 (4/8) — 그림 콘티 */
export function StoryboardScreen({
  hookType,
  scenes = [{}, {}, {}, {}],
  isLoading = false,
  error = null,
  onRetry,
  onBack,
  onExit,
  onShootingGuide,
}: StoryboardScreenProps) {
  // 컷 수는 실제로 받은 그림 수를 따른다. 아직 그리는 중이면 수를 말하지 않는다.
  const drawnCount = scenes.filter((scene) => scene.imageUrl).length;
  const description =
    drawnCount > 0 ? `${hookType} 유형, ${drawnCount}컷이면 끝나요.` : `${hookType} 유형, 시안을 그리고 있어요.`;

  return (
    <MobileScreen
      header={<FlowHeader title="시안 확인" step={4} onBack={onBack} onExit={onExit} />}
      footer={<Button label="촬영 가이드 받기" isBlock onClick={onShootingGuide} />}
    >
      <ScreenTitle title="먼저, 확인해 보세요" description={description} />

      {error ? (
        <div role="alert">
          <Note title="시안을 불러오지 못했어요">
            <Stack gap={10} style={{ alignItems: 'flex-start' }}>
              <span className="n-small n-muted">{error}</span>
              {onRetry ? (
                <Button label="다시 시도하기" variant="secondary" size="sm" isDisabled={isLoading} onClick={onRetry} />
              ) : null}
            </Stack>
          </Note>
        </div>
      ) : (
        /* 장면 번호를 그림 위에 얹어 그림·번호·설명을 한 칸으로 묶는다(공통 영역) */
        <ol
          style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px 12px' }}
          aria-busy={isLoading || undefined}
        >
          {scenes.map((scene, i) => (
            <li key={i}>
              <Stack gap={8}>
                <div style={{ position: 'relative' }}>
                  {scene.imageUrl ? (
                    <img
                      src={scene.imageUrl}
                      alt={`장면 ${i + 1}`}
                      style={{ width: '100%', aspectRatio: '4 / 5', objectFit: 'cover', borderRadius: 'var(--radius-md)' }}
                    />
                  ) : (
                    <MediaPlaceholder ratio="4 / 5" variant="sketch">
                      <ImageIcon size={26} aria-hidden="true" />
                    </MediaPlaceholder>
                  )}
                  <span style={{ position: 'absolute', top: 8, left: 8 }}>
                    <Badge>장면 {i + 1}</Badge>
                  </span>
                </div>
                {scene.caption ? <p className="n-small">{scene.caption}</p> : <SkeletonText widths={[92, 64]} />}
              </Stack>
            </li>
          ))}
        </ol>
      )}
    </MobileScreen>
  );
}
