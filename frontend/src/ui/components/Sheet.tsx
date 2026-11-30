import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Button } from './primitives';

export interface ConfirmSheetProps {
  isOpen: boolean;
  title: string;
  description?: string;
  /** 실행 버튼 문구 (예: "로그아웃", "탈퇴하기") */
  confirmLabel: string;
  /** 그만두는 버튼 문구 */
  cancelLabel?: string;
  /** 되돌릴 수 없는 행동이면 true: 그만두는 쪽을 눈에 띄는 1차 버튼으로 두고, 실행은 조용한 버튼으로 둔다 */
  isDestructive?: boolean;
  onConfirm: () => void;
  /** 그만두기 · 바깥 누르기 · Esc */
  onClose: () => void;
  /** 설명과 버튼 사이에 넣을 내용 (예: 필요한 크레딧 숫자) */
  children?: ReactNode;
}

/**
 * 아래에서 올라오는 확인 시트. 로그아웃·탈퇴처럼 한 번 더 물어봐야 하는 행동에 쓴다.
 * 뒤 화면은 MobileScreen의 isInert로 함께 잠근다.
 */
/** 시트가 내려가며 사라지는 시간(ms). components.css의 n-sheet-down과 같은 값 */
const SHEET_EXIT_MS = 200;

/**
 * 시트를 닫을 때 바로 지우지 않고, 내려가는 동안(200ms) 마지막 모습을 그대로 붙잡아 둔다.
 * 열릴 때 올라온 길로 다시 내려가게 하는 부분이다. 닫히는 중에는 누를 수 없다.
 */
export function SheetPresence({ isOpen, children }: { isOpen: boolean; children: ReactNode }) {
  const [shown, setShown] = useState<ReactNode>(isOpen ? children : null);
  const [isClosing, setIsClosing] = useState(false);
  const [wasOpen, setWasOpen] = useState(isOpen);

  // 열려 있는 동안은 최신 내용을 기억하고, 닫히는 순간 '닫히는 중'으로 넘어간다 (렌더 중 상태 맞추기)
  if (isOpen && shown !== children) setShown(children);
  if (isOpen !== wasOpen) {
    setWasOpen(isOpen);
    setIsClosing(!isOpen);
  }

  useEffect(() => {
    if (!isClosing) return;
    const timer = window.setTimeout(() => {
      setIsClosing(false);
      setShown(null);
    }, SHEET_EXIT_MS);
    return () => window.clearTimeout(timer);
  }, [isClosing]);

  if (!isOpen && !isClosing) return null;
  return <div className={`n-sheet-presence${isClosing ? ' is-closing' : ''}`}>{isOpen ? children : shown}</div>;
}

export function ConfirmSheet({ isOpen, ...rest }: ConfirmSheetProps) {
  return <SheetPresence isOpen={isOpen}>{isOpen ? <ConfirmSheetDialog {...rest} /> : null}</SheetPresence>;
}

function ConfirmSheetDialog({
  title,
  description,
  confirmLabel,
  cancelLabel = '취소',
  isDestructive,
  onConfirm,
  onClose,
  children,
}: Omit<ConfirmSheetProps, 'isOpen'>) {
  const titleId = useId();
  const descId = useId();
  const sheetRef = useRef<HTMLDivElement>(null);
  // 시트를 연 버튼을 기억해 두었다가(뒤 화면이 잠기기 전에 읽는다) 닫힐 때 포커스를 돌려준다
  const [opener] = useState(() => (document.activeElement instanceof HTMLElement ? document.activeElement : null));

  useEffect(() => {
    sheetRef.current?.focus();
    return () => opener?.focus();
  }, [opener]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== 'Tab') return;
    // Tab이 시트 밖으로 나가지 않게 처음·끝 버튼에서 되돌린다
    const buttons = sheetRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled)');
    if (!buttons || buttons.length === 0) return;
    const first = buttons[0];
    const last = buttons[buttons.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === sheetRef.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return (
    <div className="n-sheet-layer">
      <div className="n-sheet-backdrop" onClick={onClose} />
      <div
        ref={sheetRef}
        className="n-sheet"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descId : undefined}
        tabIndex={-1}
        onKeyDown={onKeyDown}
      >
        <h2 id={titleId} className="n-sheet__title">
          {title}
        </h2>
        {description ? (
          <p id={descId} className="n-sheet__desc">
            {description}
          </p>
        ) : null}
        {children}
        <div className="n-sheet__actions">
          {isDestructive ? (
            <>
              <Button label={cancelLabel} isBlock onClick={onClose} />
              <Button label={confirmLabel} variant="ghost" isBlock onClick={onConfirm} />
            </>
          ) : (
            <>
              <Button label={confirmLabel} isBlock onClick={onConfirm} />
              <Button label={cancelLabel} variant="ghost" isBlock onClick={onClose} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export interface InfoSheetProps {
  isOpen: boolean;
  title: string;
  description?: string;
  closeLabel?: string;
  actionLabel?: string;
  onAction?: () => void;
  onClose: () => void;
  children?: ReactNode;
}

/**
 * 아래에서 올라오는 안내 시트. 약관·환불 정책·문의·오류 안내에 쓴다.
 */
export function InfoSheet({ isOpen, ...rest }: InfoSheetProps) {
  return <SheetPresence isOpen={isOpen}>{isOpen ? <InfoSheetDialog {...rest} /> : null}</SheetPresence>;
}

function InfoSheetDialog({
  title,
  description,
  closeLabel = '닫기',
  actionLabel,
  onAction,
  onClose,
  children,
}: Omit<InfoSheetProps, 'isOpen'>) {
  const titleId = useId();
  const descId = useId();
  const sheetRef = useRef<HTMLDivElement>(null);
  const [opener] = useState(() => (document.activeElement instanceof HTMLElement ? document.activeElement : null));

  useEffect(() => {
    sheetRef.current?.focus();
    return () => opener?.focus();
  }, [opener]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== 'Tab') return;
    const buttons = sheetRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href]');
    if (!buttons || buttons.length === 0) return;
    const first = buttons[0];
    const last = buttons[buttons.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === sheetRef.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return (
    <div className="n-sheet-layer">
      <div className="n-sheet-backdrop" onClick={onClose} />
      <div
        ref={sheetRef}
        className="n-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descId : undefined}
        tabIndex={-1}
        onKeyDown={onKeyDown}
      >
        <h2 id={titleId} className="n-sheet__title">
          {title}
        </h2>
        {description ? (
          <p id={descId} className="n-sheet__desc" style={{ whiteSpace: 'pre-line' }}>
            {description}
          </p>
        ) : null}
        {children}
        <div className="n-sheet__actions">
          {actionLabel && onAction ? (
            <Button label={actionLabel} variant="secondary" isBlock onClick={onAction} />
          ) : null}
          <Button label={closeLabel} isBlock onClick={onClose} />
        </div>
      </div>
    </div>
  );
}
