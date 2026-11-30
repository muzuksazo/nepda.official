import { useEffect, useState } from 'react';

function preload(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => {
      // 화면에 붙기 전에 디코드까지 끝내 두면 교체 순간 빈 칸이 생기지 않는다
      if (typeof img.decode === 'function') {
        img.decode().then(resolve, resolve);
      } else {
        resolve();
      }
    };
    img.onerror = () => reject(new Error(`image failed: ${src}`));
    img.src = src;
  });
}

/**
 * `wanted` 이미지가 전부 받아지고 디코드될 때까지는 `fallback`을 돌려주고,
 * 다 준비되면 한 번에 `wanted`로 바꾼다. 하나라도 실패하면 `fallback`을 유지한다.
 */
export function usePreloadedImages(
  wanted: readonly string[],
  fallback: readonly string[],
): readonly string[] {
  const key = wanted.join('\n');
  const [ready, setReady] = useState<{ key: string; urls: readonly string[] } | null>(null);

  useEffect(() => {
    if (wanted.length === 0) return;
    let cancelled = false;
    Promise.all(wanted.map(preload)).then(
      () => {
        if (!cancelled) setReady({ key, urls: wanted });
      },
      () => {
        /* 실패하면 fallback 유지 */
      },
    );
    return () => {
      cancelled = true;
    };
    // key 가 같으면 같은 목록이다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  if (ready && ready.key === key) return ready.urls;
  // 직전에 준비된 목록이 있으면 새 목록이 준비될 때까지 그것을 보여 준다
  return ready?.urls ?? fallback;
}
