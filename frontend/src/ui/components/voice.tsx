import { useId } from 'react';
import { Pause, Play } from '../icons';
import { useVoicePreview } from './useVoicePreview';

/** 나레이션 목소리 하나 */
export interface TtsVoice {
  id: string;
  /** 부를 이름. 예: "유나" */
  name: string;
  /** 어떤 느낌인지 한 줄. 예: "밝고 또렷한 여성 목소리" */
  description: string;
  /** 예시 음성 파일 주소. 없으면 재생 버튼을 숨긴다 */
  sampleUrl?: string;
  /** 추천 목소리. 처음에 미리 골라 둔다 */
  isRecommended?: boolean;
}

export interface NarrationVoiceCardProps {
  voices: readonly TtsVoice[];
  value: string;
  onChange: (id: string) => void;
}

/**
 * 영상 올리기 화면의 나레이션 카드. "얼마나 걸려요?" 카드와 같은 머리 모양(아이콘 칸 · 작은 이름표 · 큰 값)이다.
 * - 아이콘 칸이 곧 재생 버튼: 지금 고른 목소리의 예시를 듣고 멈춘다.
 * - 아래 칩에서 바로 바꾼다(시트 없이). 다른 목소리를 고르면 그 목소리 예시가 바로 나온다.
 */
export function NarrationVoiceCard({ voices, value, onChange }: NarrationVoiceCardProps) {
  const titleId = useId();
  const name = useId();
  const { playingId, failedId, toggle, stop } = useVoicePreview();
  const voice = voices.find((v) => v.id === value) ?? voices[0];
  if (!voice) return null;
  const isPlaying = playingId === voice.id;

  const pick = (next: TtsVoice) => {
    if (next.id === value) return;
    onChange(next.id);
    // 고르자마자 들려준다: 고른 것이 무엇인지 귀로 바로 확인
    if (next.sampleUrl) toggle(next);
    else stop();
  };

  return (
    <section className={`n-card n-narration${isPlaying ? ' is-playing' : ''}`} aria-labelledby={titleId}>
      <div className="n-narration__head">
        {/* 예시가 없으면(읽을 대사가 없는 등) 눌러도 아무 일 없는 버튼을 두지 않는다 */}
        {voice.sampleUrl ? (
          <button
            type="button"
            className="n-narration__play"
            aria-label={isPlaying ? `${voice.name} 예시 멈추기` : `${voice.name} 예시 듣기`}
            aria-pressed={isPlaying}
            onClick={() => toggle(voice)}
          >
            {isPlaying ? (
              <Pause size={20} strokeWidth={2.5} aria-hidden="true" />
            ) : (
              <Play size={20} strokeWidth={2.5} fill="currentColor" aria-hidden="true" />
            )}
          </button>
        ) : null}
        <div className="n-narration__text">
          <h2 id={titleId} className="n-small n-muted">
            나레이션 목소리
          </h2>
          <p className="n-narration__name">
            {voice.name}
            {isPlaying ? (
              <span className="n-voice__eq" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            ) : null}
          </p>
          <p className="n-narration__desc">{voice.description}</p>
        </div>
      </div>

      <div className="n-narration__options" role="radiogroup" aria-labelledby={titleId}>
        {voices.map((v) => (
          <label key={v.id} className="n-narration__option">
            <input type="radio" name={name} value={v.id} checked={v.id === value} onChange={() => pick(v)} />
            <span>{v.name}</span>
          </label>
        ))}
      </div>

      {failedId ? (
        <p className="n-field__msg n-field__msg--error" role="status">
          예시를 재생하지 못했어요. 잠시 뒤 다시 눌러 주세요.
        </p>
      ) : (
        <p className="napda-visually-hidden" role="status">
          {isPlaying ? `${voice.name} 예시 재생 중` : ''}
        </p>
      )}
    </section>
  );
}
