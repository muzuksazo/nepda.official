import { useState } from 'react';
import {
  Button,
  FilePicker,
  FlowHeader,
  MobileScreen,
  ScreenTitle,
  TextField,
} from '../components';

export interface ProductInfo {
  name: string;
  intro: string;
  photo: File | null;
}

export interface ProductInfoScreenProps {
  initialValue?: Partial<ProductInfo>;
  /** 제품 사진 업로드 칸 표시 여부 (백엔드 연동 전 라이브 화면에서는 숨긴다) */
  showPhotoUpload?: boolean;
  /** 저장에 실패했을 때 제품 이름 아래에 보여 줄 문구 */
  errorMessage?: string;
  onBack?: () => void;
  onNext?: (value: ProductInfo) => void;
}

/** 서버가 받는 제품 이름 길이 한도 (backend/app/project_schemas.py ProductInput.name) */
const PRODUCT_NAME_MAX = 120;

/** 안1-2 제품 정보 (1/8) */
export function ProductInfoScreen({
  initialValue,
  showPhotoUpload = true,
  errorMessage,
  onBack,
  onNext,
}: ProductInfoScreenProps) {
  const [name, setName] = useState(initialValue?.name ?? '');
  const [intro, setIntro] = useState(initialValue?.intro ?? '');
  const [photo, setPhoto] = useState<File | null>(initialValue?.photo ?? null);

  return (
    <MobileScreen
      header={<FlowHeader title="제품 정보" step={1} onBack={onBack} />}
      footer={
        <Button
          label="다음"
          isBlock
          isDisabled={!name.trim() || !intro.trim()}
          onClick={() => onNext?.({ name, intro, photo })}
        />
      }
    >
      <ScreenTitle title="무엇을 팔까요?" />

      <TextField
        label="제품 이름"
        placeholder="예: 무선 미니 가습기"
        value={name}
        onChange={setName}
        isRequired
        maxLength={PRODUCT_NAME_MAX}
        message={errorMessage}
        messageTone={errorMessage ? 'error' : 'neutral'}
      />
      {/* 소구 포인트 칸. 쉼표·마침표로 나뉘어 광고에 쓸 사실 목록(verified_facts)이 되고, 광고 문구는 이 안에서만 만든다.
          물음표 설명 글은 UX 라이팅 담당이 다듬는다 */}
      <TextField
        label="한 줄 소개"
        placeholder="한 줄로 자랑해 주세요"
        value={intro}
        onChange={setIntro}
        isMultiline
        isRequired
        help={
          <>
            <p>다른 제품에는 없고 이 제품만 가진 차별점을 적어 주세요.</p>
            <p>쉼표로 나눠 적으면 하나하나가 광고 문구의 근거가 돼요. 여기 적은 내용만 광고에 쓰고, 적지 않은 수치나 효과는 만들지 않아요.</p>
            <p className="n-muted">예: 선 없이 어디서나 써요, 종이컵에 꽂아 쓰는 크기예요</p>
          </>
        }
      />
      {showPhotoUpload ? (
        <FilePicker
          label="제품 사진"
          isOptional
          variant="compact"
          accept="image/*"
          value={photo}
          onChange={setPhoto}
          placeholder="사진 고르기"
          description="있으면 시안이 더 찰떡이에요"
        />
      ) : null}
    </MobileScreen>
  );
}
