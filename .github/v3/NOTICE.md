# Lunaru Vision 3 · Alpha 1

[검증 보고서](https://github.com/Aftty/lunaru-style-engine/blob/v3.0.0-alpha.1/reports/V3.md) · [사용법](https://github.com/Aftty/lunaru-style-engine/blob/v3.0.0-alpha.1/README.md) · [모델 카드](https://github.com/Aftty/lunaru-style-engine/blob/v3.0.0-alpha.1/MODEL_CARD.md)

## 브라우저에서 시작하기

1. **Lunaru-Vision-3.zip**을 풀고 최신 Chromium에서 **Lunaru-Vision-3.html**을 엽니다. 이미지 열기에서 JPEG·PNG·WebP 파일을 고릅니다. 별도 서버나 API 키 없이 기기 안에서 실행합니다.
2. 내장 모델은 미술관 작가 50명의 특징을 비교합니다. **현대 일러스트 작가 태그**를 추정하려면 이 릴리스의 **fp16.onnx**(368 MB)를 받고 **작가 후보 → 모델 선택**에서 여세요. 저장 공간이 부족하면 **int8.onnx**(186 MB)를 사용할 수 있습니다. 둘 중 하나면 됩니다. PC를 권장하며 모바일 실기 성능은 확인하지 못했습니다.
3. 오탐을 더 줄이려면 중앙부와 전체 그림의 1순위가 일치할 때만 표시하도록 설정하세요. 자동 로드는 모델을 선택하기 전에 체크합니다. 브라우저의 저장소 정책에 따라 영구 저장이 제한될 수 있습니다.
4. 영역을 비교하고 작가 태그와 가중치를 직접 골라 PixAI·NovelAI 초안을 만드세요. 점수는 순위용이며 원작자나 실제 작가 혼합 비율을 증명하지 않습니다.

## 모델과 결과

- 자체 ONNX는 1,998,758바이트입니다. 등록 작가 테스트 181점의 Top-1은 89점, Top-5는 132점입니다. 엄격한 보류 기준을 통과한 41점 중 37점이 정답이었습니다. 미등록 작가 테스트 85점에서는 전부 보류했고, 추가 판화 34점에서는 1점을 잘못 표시했습니다.
- 선택형 Kaloscope 기반 모듈은 일러스트 작가 두 명 29점에서 Top-1 27점, Top-5 28점이었습니다. 표본이 작고 원 모델 학습 자료와 겹칠 수 있습니다. 태그 검색 범위와 분류 정확도는 별개입니다.
- 개발자는 Python용 **vision.json**(자체 가중치·라벨·참조 특징 포함) 또는 **vision.onnx**(연산 그래프)를 사용할 수 있습니다. **danbooru.json**과 **mapping.csv**는 일러스트용 매핑 자료입니다. **SHA256SUMS**로 첨부 파일을 검증하세요.

## 출처와 권리

- LSE 자체 코드와 자체 제작 Vision 3 가중치에는 동봉한 MIT 라이선스를 적용합니다. The Cleveland Museum of Art의 [CC0 Open Access](https://www.clevelandart.org/open-access) 작품을 사용했습니다. 학습 이미지나 사용자의 분석 이미지를 배포하지 않습니다.
- [heathcliff01/Kaloscope2.0](https://huggingface.co/heathcliff01/Kaloscope2.0/tree/6b4a2e6edfacfe17df089df98d4f8298473ba64e)과 [DraconicDragon/Kaloscope-onnx](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0)의 모델과 원본 매핑은 Apache-2.0 표기를 따릅니다. LSE가 2.0 ONNX의 대형 가중치를 FP16·INT8로 각각 변환하고 Cast 또는 DequantizeLinear 노드를 추가했습니다. 원본 매핑의 파일명만 바꿨습니다. 두 모델 카드와 Apache-2.0 전문을 ZIP에 동봉했습니다.
- 연구·교육용 안내를 따릅니다. 免责声明: 本模型仅供研究和教育用途。在商业应用中使用时，请确保遵守相关法律法规和伦理准则。
- [Danbooru](https://danbooru.donmai.us/tags)의 작가 태그·활성 별칭과 모델 출력을 연결했습니다. 개별 게시물 및 외부 사전학습 자료의 학습 권한까지 부여하지 않습니다. ONNX Runtime Web 1.23.2와 제3자 고지는 HTML과 ZIP에 포함했습니다.
