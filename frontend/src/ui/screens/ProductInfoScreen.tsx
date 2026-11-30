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
          isDisabled={!name.trim()}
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
      <TextField
        label="한 줄 소개"
        placeholder="한 줄로 자랑해 주세요"
        value={intro}
        onChange={setIntro}
        isMultiline
        isOptional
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
