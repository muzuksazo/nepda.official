import { useEffect, useId, useRef, useState } from 'react';
import { Check, Pause, Play } from '../icons';
import { Badge } from './primitives';

/** 나레이션 목소리 하나 */
export interface TtsVoice {
  id: string;
  /** 부를 이름. 예: "유나" */
  name: string;
  /** 어떤 느낌인지 한 줄. 예: "밝고 또렷한 여성 목소리" */
  description: string;
  /** 예시 음성 파일 주소. 없으면 재생 버튼을 숨긴다 */
  sampleUrl?: string;
  /** "추천" 배지 */
  isRecommended?: boolean;
}

export interface VoicePickerProps {
  label: string;
  voices: readonly TtsVoice[];
  value: string | null;
  onChange: (id: string) => void;
  /** 라벨 아래 도움말. 예: "오른쪽 재생 버튼으로 먼저 들어 보고 골라 주세요" */
  description?: string;
}

/**
 * 나레이션 목소리 고르기. 카드 하나에 "고르기"(카드 전체)와 "예시 듣기"(오른쪽 ▶)가 따로 있다.
 * - 듣기만 해서는 고른 것이 바뀌지 않는다. 여러 목소리를 비교해 들은 뒤 고를 수 있게.
 * - 한 번에 하나만 재생된다. 다른 ▶를 누르면 앞의 소리는 멈춘다. 같은 버튼을 다시 누르면 멈춘다.
 * - 재생 중에는 카드 아래에 진행 막대가 차오르고, 이름 옆에 소리 막대가 움직인다.
 */
export function VoicePicker({ label, voices, value, onChange, description }: VoicePickerProps) {
  const name = useId();
  const descId = useId();
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const progressRef = useRef<HTMLSpanElement | null>(null);
  const frameRef = useRef(0);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [failedId, setFailedId] = useState<string | null>(null);

  const stop = () => {
    cancelAnimationFrame(frameRef.current);
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    setPlayingId(null);
  };

  // 진행 막대는 리렌더 없이 transform만 직접 바꾼다
  const tick = () => {
    const audio = audioRef.current;
    const bar = progressRef.current;
    if (audio && bar && audio.duration > 0) {
      bar.style.transform = `scaleX(${Math.min(1, audio.currentTime / audio.duration)})`;
    }
    frameRef.current = requestAnimationFrame(tick);
  };

  const togglePreview = (voice: TtsVoice) => {
    if (playingId === voice.id) {
      stop();
      return;
    }
    if (!voice.sampleUrl) return;
    stop();
    setFailedId(null);
    const audio = audioRef.current ?? new Audio();
    audioRef.current = audio;
    audio.onended = () => stop();
    audio.onerror = () => {
      stop();
      setFailedId(voice.id);
    };
    audio.src = voice.sampleUrl;
    setPlayingId(voice.id);
    audio.play().then(
      () => {
        frameRef.current = requestAnimationFrame(tick);
      },
      () => {
        stop();
        setFailedId(voice.id);
      },
    );
  };

  // 화면을 떠나거나 앱이 뒤로 가면 소리를 멈춘다
  useEffect(() => {
    const onHide = () => {
      if (document.hidden) stop();
    };
    document.addEventListener('visibilitychange', onHide);
    return () => {
      document.removeEventListener('visibilitychange', onHide);
      cancelAnimationFrame(frameRef.current);
      audioRef.current?.pause();
    };
    // stop은 ref와 setter만 쓴다
  }, []);

  const playing = voices.find((v) => v.id === playingId);
  const failed = voices.find((v) => v.id === failedId);

  return (
    <fieldset className="n-field" style={{ border: 0, padding: 0, margin: 0 }} aria-describedby={description ? descId : undefined}>
      <legend className="n-field__label" style={{ marginBottom: description ? 2 : 8, padding: 0 }}>
        {label}
      </legend>
      {description ? (
        <p id={descId} className="n-field__desc" style={{ marginBottom: 8 }}>
          {description}
        </p>
      ) : null}
      <div className="n-voices">
        {voices.map((voice) => {
          const isPlaying = playingId === voice.id;
          return (
            <div key={voice.id} className={`n-voice${isPlaying ? ' is-playing' : ''}`}>
              <label className="n-voice__choice">
                <input
                  type="radio"
                  name={name}
                  value={voice.id}
                  checked={value === voice.id}
                  onChange={() => onChange(voice.id)}
                />
                <span className="n-voice__check" aria-hidden="true">
                  <Check size={18} strokeWidth={3} />
                </span>
                <span className="n-voice__main">
                  <span className="n-voice__name">
                    {voice.name}
                    {voice.isRecommended ? <Badge tone="brand">추천</Badge> : null}
                    {isPlaying ? (
                      <span className="n-voice__eq" aria-hidden="true">
                        <i />
                        <i />
                        <i />
                      </span>
                    ) : null}
                  </span>
                  <span className="n-voice__desc">{voice.description}</span>
                </span>
              </label>
              {voice.sampleUrl ? (
                <button
                  type="button"
                  className="n-voice__play"
                  aria-label={isPlaying ? `${voice.name} 예시 멈추기` : `${voice.name} 예시 듣기`}
                  aria-pressed={isPlaying}
                  onClick={() => togglePreview(voice)}
                >
                  {isPlaying ? (
                    <Pause size={20} strokeWidth={2.5} fill="currentColor" aria-hidden="true" />
                  ) : (
                    <Play size={20} strokeWidth={2.5} fill="currentColor" aria-hidden="true" />
                  )}
                </button>
              ) : null}
              {isPlaying ? <span ref={progressRef} className="n-voice__progress" aria-hidden="true" /> : null}
            </div>
          );
        })}
      </div>
      <p className="napda-visually-hidden" role="status">
        {playing ? `${playing.name} 예시 재생 중` : failed ? `${failed.name} 예시를 재생하지 못했어요` : ''}
      </p>
      {failed ? (
        <p className="n-field__msg n-field__msg--error" style={{ marginTop: 8 }}>
          {failed.name} 예시를 재생하지 못했어요. 잠시 뒤 다시 눌러 주세요.
        </p>
      ) : null}
    </fieldset>
  );
}
