import { useEffect, useRef, useState } from 'react';
import type { TtsVoice } from './voice';

/**
 * 목소리 예시 재생기. 한 번에 하나만 재생하고, 같은 목소리를 다시 부르면 멈춘다.
 * 화면이 숨겨지거나 컴포넌트가 사라지면 멈춘다.
 */
export function useVoicePreview() {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [failedId, setFailedId] = useState<string | null>(null);

  const stop = () => {
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    setPlayingId(null);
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
    audio.play().catch(() => {
      stop();
      setFailedId(voice.id);
    });
  };

  // 화면을 떠나거나 앱이 뒤로 가면 소리를 멈춘다
  useEffect(() => {
    const onHide = () => {
      if (document.hidden) stop();
    };
    document.addEventListener('visibilitychange', onHide);
    return () => {
      document.removeEventListener('visibilitychange', onHide);
      audioRef.current?.pause();
    };
    // stop은 ref와 setter만 쓴다
  }, []);

  return { playingId, failedId, toggle: togglePreview, stop };
}
