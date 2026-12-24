# Lunaru Style Engine 2.0.0.dev4 · Danbooru 작가 태그

## 브라우저에서 사용하기

1. **Lunaru-Danbooru-dev4.zip**을 풀고 HTML을 브라우저에서 여세요.
2. **이미지 열기**에서 그림을 고른 뒤 **작가 후보 → 모델 선택**에서 기존 `kaloscope.onnx`를 여세요. 기초 모델이 없으면 [Kaloscope 2.0 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)에서 받으세요. 약 734 MB이며 PC를 권장합니다.
3. 태그 검색과 원본 대조는 기초 모델 없이도 됩니다. 점수는 순위 비교에만 사용하세요. 실제 작가나 저작권을 증명하지 않습니다.

브라우저용 HTML에 새 태그와 판화 판별기가 포함되어 있습니다. 개발자용 `danbooru.json`은 CLI 및 HTML 생성용입니다. `artist-head.onnx`는 Kaloscope 결과와 시각 특징을 입력받는 별도 모델입니다. 스튜디오에서는 이 파일을 선택할 필요가 없습니다.

[실험과 한계](https://github.com/Aftty/lunaru-style-engine/blob/lse-danbooru-dev4/reports/DEV4.md) · [모델 사용법](https://github.com/Aftty/lunaru-style-engine/blob/lse-danbooru-dev4/MODEL_CARD.md)

## 출처 및 라이선스

- 기초 모델 [heathcliff01/Kaloscope2.0](https://huggingface.co/heathcliff01/Kaloscope2.0/tree/6b4a2e6edfacfe17df089df98d4f8298473ba64e) 및 변환·라벨 [DraconicDragon/Kaloscope-onnx](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0). Apache-2.0 표기 및 원본 연구·교육용 안내를 따릅니다. 免责声明: 本模型仅供研究和教育用途。在商业应用中使用时，请确保遵守相关法律法规和伦理准则。
- LSE가 [Danbooru](https://danbooru.donmai.us/tags) 작가 태그와 활성 별칭에 따라 외부 클래스 매핑을 변경하고 점수 합산 및 판화 보류 기능을 추가했습니다. [클리블랜드 미술관](https://www.clevelandart.org/open-access)의 CC0 학습 분할 123점에서 판화 특징을 추출했습니다. 그림 파일은 포함하지 않았습니다. 게시물 이미지의 개별 학습 권한을 부여하지 않습니다.
- 로컬 연구 및 교육용입니다. MIT는 LSE 자체 코드에 적용됩니다. ONNX Runtime Web과 제3자 고지는 ZIP 및 HTML에 포함돼 있습니다.
