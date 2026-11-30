import type { TtsVoice } from './ui/components';

/**
 * 영상 올리기 화면에서 고르는 나레이션 목소리 (Inworld TTS voice id + 예시 음성 주소).
 * 비어 있으면 목소리 줄을 숨기고 voice_id 없이 보내 서버 기본 목소리로 만든다.
 * id 는 서버의 Inworld 워크스페이스(crafty-mocha-3599)에 있는 목소리여야 한다 (INWORLD_VOICE_IDS 와 같은 목록).
 * 화면에는 실명 대신 가명을 보인다. 추천 = 서버 기본 목소리(INWORLD_VOICE_ID)인 에디.
 * TODO: 이 목소리로 만든 예시 음성(sampleUrl)이 생기면 채운다 (지금 예시 파일은 이 목소리가 아니라 붙이지 않는다).
 */
export const NARRATION_VOICES: readonly TtsVoice[] = [
  { id: 'crafty-mocha-3599__gangsangyun', name: '에디', description: '편안하게 말하는 남성 목소리', isRecommended: true },
  { id: 'crafty-mocha-3599__heohyejeong', name: '유나', description: '밝고 또렷한 여성 목소리' },
  { id: 'crafty-mocha-3599__isiu', name: '리드', description: '낮고 믿음직한 남성 목소리' },
  { id: 'crafty-mocha-3599__yunyeowon', name: '레오', description: '또렷하게 말하는 남성 목소리' },
];
