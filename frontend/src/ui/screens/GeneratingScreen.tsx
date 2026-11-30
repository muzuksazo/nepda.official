import { useEffect, useState, type ReactNode } from 'react';
import { brand } from '../brand';
import { Button, CreditIcon, FlowHeader, Mascot, MobileScreen, Note, Stack } from '../components';
import { Check, X } from '../icons';

/** 만드는 단계 (영상 올리기 화면의 예상 시간과 같은 이름) */
const GENERATING_STAGES = ['훅 영상 뽑기', '본편에 이어 붙이기', '자막·마무리'] as const;

/**
 * 실패 이유 — 누구 탓이냐에 따라 할 일이 다르다.
 * temporary: 냅다 쪽 문제(서버·AI 오류) → 같은 영상으로 다시 만들기
 * video: 올린 영상 문제(너무 짧거나 길다, 읽을 수 없다 등) → 다른 영상 올리기
 */
export interface GeneratingFailure {
  kind: 'temporary' | 'video';
  /** 영상 문제일 때 무엇이 문제인지 한 줄 (예: "영상이 5초보다 짧아요.") */
  detail?: string;
}

export interface GeneratingScreenProps {
  /** queued: 차례를 기다리는 중 · running: 만드는 중 · done: 다 됨 · failed: 못 만듦 · canceled: 사용자가 정지 */
  status: 'queued' | 'running' | 'done' | 'failed' | 'canceled';
  /** 앞에 기다리는 영상 수 (queued일 때). 서버가 실제 순번을 줄 때만 넘긴다 */
  queuePosition?: number;
  /** 0~100. 서버가 실제 진행률을 줄 때만 넘긴다. 없으면 퍼센트·막대 없이 단계와 지난 시간만 보여 준다 */
  progress?: number;
  /** 지금 하는 단계 (GENERATING_STAGES 순서, 0부터). failed면 멈춘 단계 */
  stageIndex?: number;
  /** 보통 걸리는 시간 문구(서버 실측). 없으면 기본 문구를 쓴다 */
  typicalLabel?: string;
  /** 이 시간을 넘기면 "평소보다 오래 걸린다"고 알린다(초). 서버 실측의 10건 중 9건이 끝나는 시간 */
  typicalMaxSec?: number;
  /** 만들기를 시작한 시각(ms). 남은 시간을 지어내지 않고 지난 시간을 보여 준다 */
  startedAt?: number;
  productName?: string;
  /** failed일 때 이유 */
  failure?: GeneratingFailure;
  /** failed/canceled일 때 돌려준 크레딧 */
  refundedCredits?: number;
  /** 돌려받은 뒤 잔액 */
  credits?: number;
  /** "다시 만들기"에 드는 크레딧 (temporary 실패) */
  retryCost?: number;
  /** 위 뒤로 버튼 — 만들기는 멈추지 않고 홈으로 간다 */
  onBack?: () => void;
  /** "홈에서 기다릴게요" · 실패/중단 시 "홈으로" */
  onWaitAtHome?: () => void;
  /** 다 됐을 때 "영상 보러 가기" */
  onViewVideo?: () => void;
  /** 진행 중 즉시 정지 */
  onCancel?: () => void;
  /** 정지 요청 중 표시 */
  isCanceling?: boolean;
  /** temporary 실패/중단: 같은 영상으로 다시 만들기 */
  onRetry?: () => void;
  /** video 실패/중단: 영상 올리기로 돌아가 다른 영상 고르기 */
  onReupload?: () => void;
  /** video 실패: 촬영 가이드 다시 보기 */
  onReviewGuide?: () => void;
  /** "계속 안 되면 문의하기" */
  onContact?: () => void;
  /** 내부 테스트 계정 여부 (크레딧·한도 면제) */
  isInternalAccount?: boolean;
}

/**
 * 보통 걸리는 시간의 기본 문구. 서버 실측(GET /v1/render-time-estimate)이 부족하거나 못 받았을 때만 쓴다.
 * 근거: staging B안 렌더 9분 10초(2026-11-29), A안 풀 사이클 평균 494초. 서버 기본값(render_wait.DEFAULT_ESTIMATE_LABEL)과 같아야 한다.
 */
export const TYPICAL_RENDER_LABEL = '보통 5~10분';
const TYPICAL_RENDER_MAX_SEC = 10 * 60;

/** "40초" · "3분 20초" */
function elapsedText(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const min = Math.floor(whole / 60);
  const sec = whole % 60;
  return min > 0 ? `${min}분 ${sec}초` : `${sec}초`;
}

/** 시작 시각부터 지금까지 지난 초. 1초마다 갱신한다. 시작 시각이 없으면 undefined. */
function useElapsedSeconds(startedAt: number | undefined, isTicking: boolean): number | undefined {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!isTicking || startedAt === undefined) return undefined;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [isTicking, startedAt]);
  return startedAt === undefined ? undefined : Math.max(0, (now - startedAt) / 1000);
}

/**
 * 영상 만드는 중 (7/8 앞) — 영상 올리기에서 "훅 붙여서 만들기"를 누르면 온다.
 * 보통 5~10분 걸리므로 붙잡아 두지 않는다: 단계와 지난 시간을 보여 주고, 다른 화면에 가도 되며 다 되면 알려 준다.
 * 남은 시간과 퍼센트는 서버가 주지 않으므로 지어내지 않는다.
 * 실패하면 같은 화면에서 이유 → 돌려받은 크레딧 → 할 일 순서로 보여 준다.
 */
export function GeneratingScreen({
  status,
  queuePosition,
  progress,
  stageIndex = 0,
  typicalLabel = TYPICAL_RENDER_LABEL,
  typicalMaxSec = TYPICAL_RENDER_MAX_SEC,
  startedAt,
  productName,
  failure = { kind: 'temporary' },
  refundedCredits,
  credits,
  retryCost,
  onBack,
  onWaitAtHome,
  onViewVideo,
  onCancel,
  isCanceling = false,
  onRetry,
  onReupload,
  onReviewGuide,
  onContact,
  isInternalAccount = false,
}: GeneratingScreenProps) {
  const isDone = status === 'done';
  const isQueued = status === 'queued';
  const isFailed = status === 'failed';
  const isCanceled = status === 'canceled';
  const isStopped = isFailed || isCanceled;
  const isVideoProblem = isFailed && failure.kind === 'video';
  const percent = isDone ? 100 : Math.max(0, Math.min(100, Math.round(progress ?? 0)));
  const currentStage = isDone ? GENERATING_STAGES.length : isQueued ? -1 : stageIndex;
  const elapsed = useElapsedSeconds(startedAt, status === 'running' || status === 'queued');

  let title: string;
  let description: string;
  if (isCanceled) {
    title = '영상 생성을 정지했어요';
    description = '진행 중이던 작업을 멈췄어요. 원하실 때 바로 다시 만들 수 있어요.';
  } else if (isFailed) {
    title = isVideoProblem ? '이 영상으론 못 굽겠어요' : '앗, 영상이 안 구워졌어요';
    description = isVideoProblem
      ? (failure.detail ?? '올린 영상을 읽지 못했어요.')
      : '냅다 쪽 문제예요. 다시 누르면 처음부터 만들어요.';
  } else if (isDone) {
    title = '다 됐어요!';
    description = productName ? `${productName} 영상이 나왔어요.` : '영상이 나왔어요.';
  } else if (isQueued) {
    title = queuePosition ? '곧 시작해요' : '영상 올리는 중';
    description = queuePosition
      ? `앞에 ${queuePosition}개가 먼저 만들어지는 중이에요.`
      : '올린 영상을 확인하고 있어요.';
  } else {
    title = '냅다곰이 영상 굽는 중';
    if (elapsed === undefined) {
      description = `${typicalLabel} 걸려요.`;
    } else if (elapsed > typicalMaxSec) {
      description = `평소보다 오래 걸리고 있어요. ${elapsedText(elapsed)} 지났고, 계속 만들고 있어요.`;
    } else {
      description = `${typicalLabel} 걸려요. ${elapsedText(elapsed)} 지났어요.`;
    }
  }

  let footer: ReactNode;
  let footerSummary: ReactNode;
  if (isFailed && isVideoProblem) {
    footer = (
      <>
        <Button label="다른 영상 올리기" isBlock onClick={onReupload} />
        {onReviewGuide ? (
          <Button label="촬영 가이드 다시 보기" variant="secondary" isBlock onClick={onReviewGuide} />
        ) : null}
      </>
    );
  } else if (isStopped) {
    footer = (
      <>
        <Button label="다시 만들기" isBlock onClick={onRetry} />
        {isCanceled && onReupload ? (
          <Button label="다른 영상 올리기" variant="secondary" isBlock onClick={onReupload} />
        ) : null}
        <Button
          label="홈으로"
          variant={isCanceled && onReupload ? 'ghost' : 'secondary'}
          isBlock
          onClick={onWaitAtHome}
        />
      </>
    );
    // 다시 누르면 무엇이 빠지는지 미리 (영상 올리기와 같은 한 줄)
    footerSummary = isInternalAccount ? (
      <span className="n-cost">
        <CreditIcon />
        <b>내부 테스트 계정</b>
        <span className="n-cost__have">· 크레딧 차감 없음</span>
      </span>
    ) : retryCost !== undefined ? (
      <span className="n-cost">
        <CreditIcon />
        <b className="n-num">{retryCost.toLocaleString('ko-KR')}</b> 크레딧 써요
        {credits !== undefined ? <span className="n-cost__have n-num">· 보유 {credits.toLocaleString('ko-KR')}</span> : null}
      </span>
    ) : undefined;
  } else if (isDone) {
    footer = <Button label="영상 보러 가기" isBlock onClick={onViewVideo} />;
  } else {
    footer = (
      <>
        {onCancel ? (
          <Button
            label={isCanceling ? '정지하는 중...' : '생성 정지'}
            variant="secondary"
            isBlock
            isDisabled={isCanceling}
            onClick={onCancel}
          />
        ) : null}
        <Button
          label="홈에서 기다릴게요"
          variant={onCancel ? 'ghost' : 'secondary'}
          isBlock
          onClick={onWaitAtHome}
        />
      </>
    );
    if (isInternalAccount) {
      footerSummary = (
        <span className="n-cost">
          <CreditIcon />
          <b>내부 테스트 계정</b>
          <span className="n-cost__have">· 크레딧 차감 없음</span>
        </span>
      );
    }
  }

  let mascot = brand.mascot.lying;
  if (isDone) mascot = brand.mascot.happy;
  if (isFailed) mascot = brand.mascot.surprised;

  return (
    <MobileScreen
      header={
        <FlowHeader
          title={isStopped ? '영상 만들기' : isDone ? '영상 완성' : '영상 만드는 중'}
          step={7}
          onBack={onBack}
          backLabel="홈으로"
        />
      }
      footerSummary={footerSummary}
      footer={footer}
    >
      <Stack gap={20} align="center" style={{ textAlign: 'center', paddingTop: 8 }}>
        {/* 완성되는 순간 냅다곰이 한 번 톡 튀어나온다 (드문 성공 순간) */}
        <div className={`n-gen__mascot${isDone ? ' n-pop-in' : isStopped ? '' : ' is-working'}`}>
          <Mascot src={mascot} />
        </div>
        <Stack gap={6} align="center">
          <h2 className="n-display">{title}</h2>
          <p className="n-muted">{description}</p>
        </Stack>
      </Stack>

      {/* 돈 얘기는 먼저: 실패/중단 시 쓴 크레딧을 돌려줬다는 것부터 */}
      {isStopped && refundedCredits ? (
        <div className="n-gen__refund">
          <CreditIcon size="lg" />
          <p className="n-gen__refund-text">
            <b>쓴 크레딧 돌려드렸어요</b>
            {credits !== undefined ? <span className="n-num">지금 {credits.toLocaleString('ko-KR')}</span> : null}
          </p>
          <span className="n-gen__refund-amount n-num" aria-label={`${refundedCredits.toLocaleString('ko-KR')} 크레딧 돌려받음`}>
            +{refundedCredits.toLocaleString('ko-KR')}
          </span>
        </div>
      ) : null}

      {/* 퍼센트 + 막대: 서버가 진행률을 줄 때만 (실패/중단하면 숨긴다) */}
      {!isQueued && !isStopped && (progress !== undefined || isDone) ? (
        <div className="n-gen__meter">
          <div className="n-gen__meter-head">
            <span className="n-small n-muted">{isDone ? '완료' : (GENERATING_STAGES[currentStage] ?? '')}</span>
            <b className="n-gen__percent n-num">{percent}%</b>
          </div>
          <div
            className="n-gen__bar"
            role="progressbar"
            aria-label="영상 만드는 진행률"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
          >
            <span className={`n-gen__fill${isDone ? '' : ' is-moving'}`} style={{ width: `${percent}%` }} />
          </div>
        </div>
      ) : null}

      {/* 단계: 끝난 단계는 라임 체크, 지금 단계는 도는 원, 멈춘 단계는 X, 남은 단계는 빈 원 */}
      <ol className="n-gen__steps" aria-label="만드는 단계">
        {GENERATING_STAGES.map((label, i) => {
          let state: 'done' | 'running' | 'stopped' | 'waiting' = 'waiting';
          if (i < currentStage) state = 'done';
          else if (i === currentStage) state = isStopped ? 'stopped' : 'running';
          const readout = { done: ' 끝남', running: ' 하는 중', stopped: ' 여기서 멈춤', waiting: ' 기다리는 중' }[state];
          return (
            <li key={label} className={`n-gen__step is-${state}`}>
              <span className="n-gen__dot" aria-hidden="true">
                {state === 'done' ? <Check size={16} strokeWidth={3} /> : null}
                {state === 'stopped' ? <X size={14} strokeWidth={3} /> : null}
              </span>
              <span className="n-gen__label">{label}</span>
              {state === 'stopped' ? (
                <span className="n-gen__stopped" aria-hidden="true">
                  {isCanceled ? '여기서 정지했어요' : '여기서 멈췄어요'}
                </span>
              ) : null}
              <span className="napda-visually-hidden">{readout}</span>
            </li>
          );
        })}
      </ol>

      {/* 단계가 바뀌거나 끝나면 스크린 리더가 한 번 읽는다 (퍼센트는 읽지 않는다) */}
      <p className="napda-visually-hidden" role="status">
        {isCanceled
          ? `영상 생성을 정지했어요. ${refundedCredits ? '쓴 크레딧은 돌려드렸어요.' : ''}`
          : isFailed
            ? `영상을 못 만들었어요. ${refundedCredits ? '쓴 크레딧은 돌려드렸어요.' : ''}`
            : isDone
              ? '영상이 다 만들어졌어요'
              : isQueued
                ? '올린 영상을 확인하고 있어요'
                : `${GENERATING_STAGES[currentStage] ?? ''} 하는 중`}
      </p>

      {isStopped ? (
        isVideoProblem ? (
          <Note title="이런 영상이면 잘 만들어져요">
            <span className="n-small n-muted">5~90초, 100MB 이하, 세로(9:16)로 찍은 영상이요.</span>
          </Note>
        ) : null
      ) : isDone ? null : (
        <Note title="다른 화면 봐도 괜찮아요">
          <span className="n-small n-muted">다 되면 알림으로 알려 드려요. 홈의 내 영상에서도 볼 수 있어요.</span>
        </Note>
      )}

      {isFailed ? (
        <div className="n-gen__help">
          <button type="button" className="n-link-btn" onClick={onContact}>
            계속 안 되면 문의하기
          </button>
        </div>
      ) : null}
    </MobileScreen>
  );
}
