import { useEffect } from 'react';

/**
 * 브라우저·휴대폰의 뒤로가기를 앱 안의 "이전"으로 잇는다.
 *
 * 앱은 화면 전환을 주소에 남기지 않아서, 그대로 두면 뒤로가기 한 번에 사이트 밖으로 나간다.
 * 그래서 기록에 자리 표시 한 칸을 얹어 두고, 뒤로가기가 그 칸을 걷어 낼 때
 * 지금 화면에 보이는 닫기·이전 버튼을 대신 누른다. 화면마다 이전으로 가는 곳이 달라
 * (가이드 → 시나리오, 올리기 → 가이드 또는 유형 선택 …) 그 규칙을 한 번 더 적지 않고 버튼을 그대로 쓴다.
 * 누를 버튼이 없는 화면(홈·탭 첫 화면·로그인 전)에서는 평소처럼 사이트를 떠난다.
 */

/** 열려 있으면 먼저 닫는 것: 시트 바깥 어두운 영역(누르면 닫힌다), 공유 창의 닫기 */
const CLOSE_SELECTOR = '.n-sheet-backdrop, [role="dialog"] button[aria-label="닫기"]';
/** 화면 머리의 이전 버튼 (FlowHeader·PageHeader "이전", 만드는 중 "홈으로", 영상 보기 "뒤로") */
const BACK_SELECTOR = 'button[aria-label="이전"], button[aria-label="홈으로"], button[aria-label="뒤로"]';
const TRAP_STATE = { napdaBackTrap: true };

function visibleTarget(selector: string): HTMLElement | null {
  const found = Array.from(document.querySelectorAll<HTMLElement>(selector)).filter(
    (el) => !(el instanceof HTMLButtonElement && el.disabled) && el.getClientRects().length > 0,
  );
  return found.length > 0 ? found[found.length - 1] : null;
}

function inAppBackButton(): HTMLElement | null {
  return visibleTarget(CLOSE_SELECTOR) ?? visibleTarget(BACK_SELECTOR);
}

function isTrapOnTop(): boolean {
  return Boolean((window.history.state as { napdaBackTrap?: boolean } | null)?.napdaBackTrap);
}

function armTrap(): void {
  if (!isTrapOnTop()) window.history.pushState(TRAP_STATE, '');
}

export function useBrowserBack(isEnabled: boolean): void {
  useEffect(() => {
    if (!isEnabled) return undefined;
    armTrap();

    const onPopState = () => {
      if (isTrapOnTop()) return; // 앞으로 가기로 자리 표시에 다시 올라온 경우
      const button = inAppBackButton();
      if (!button) {
        // 더 돌아갈 화면이 없다: 사용자가 누른 뒤로가기를 그대로 이어서 사이트를 떠난다
        window.history.back();
        return;
      }
      armTrap();
      button.click();
    };

    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, [isEnabled]);
}
