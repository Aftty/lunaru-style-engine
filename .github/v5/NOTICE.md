# Lunaru Vision 5 · Kaloscope Beta 1

[사용법과 소스](https://github.com/Aftty/lunaru-style-engine/tree/v5.0.0-beta.1) · [검증 보고서](https://github.com/Aftty/lunaru-style-engine/blob/v5.0.0-beta.1/reports/V5.md) · [모델 카드](https://github.com/Aftty/lunaru-style-engine/blob/v5.0.0-beta.1/MODEL_CARD.md)

**모바일은 [Lunaru-Vision-5-Mobile.zip](https://github.com/Aftty/lunaru-style-engine/releases/download/v5.0.0-beta.1/Lunaru-Vision-5-Mobile.zip) 한 파일로 시작하세요.** Kaloscope 2.0의 출력 39,261개 중 39,061개를 별칭 기준으로 합쳐 고유 Danbooru 작가 태그 39,027개를 자동 분류합니다. 파일 해시로 작가를 결정하지 않습니다.

1. 압축을 풀고 최신 Chromium에서 **Lunaru-Vision-5.html**을 엽니다. 파일 미리보기 앱에서 실행되지 않으면 브라우저를 선택하세요. 파일 접근이나 Web Crypto가 제한된 환경에서는 HTTPS 또는 같은 기기의 로컬 서버가 필요할 수 있습니다.
2. 원하면 **모델 저장 및 자동 열기**를 체크하세요. **모델 선택**에서 같은 폴더의 **mobile.lse5**를 고릅니다. 권한이나 저장 공간에 따라 자동 저장이 제한될 수 있습니다.
3. **이미지 열기**로 JPEG·PNG·WebP 한 장을 선택하면 기기에서 분석합니다. 빠르게는 중앙부를 한 번, 균형은 중앙부와 전체를 두 번 분석합니다. 엄격하게는 두 영역과 평균의 1순위가 일치할 때만 표시합니다. 후보 수 1~25와 최소 점수 0~1을 조절할 수 있습니다.
4. PC에서 HTML을 직접 열 수 없다면 압축을 푼 전용 폴더에서 아래 명령을 실행한 뒤 [기기 내 스튜디오](http://127.0.0.1:8765/Lunaru-Vision-5.html)를 엽니다.

```bash
python -m http.server 8765 --bind 127.0.0.1
```

## 다른 파일

- **Lunaru-Vision-5.zip**은 모델을 따로 선택할 때 필요한 분석기와 라이선스입니다. PC용 **fp16.onnx**(368 MB), **int8.onnx**(186 MB) 또는 모바일용 **mobile.lse5**(186 MB)를 한 개만 선택하세요. 실행 메모리는 파일 크기보다 큽니다.
- Python은 ONNX 한 파일과 **danbooru.json**, **mapping.csv**를 사용합니다. 브라우저용 HTML에 두 매핑 자료가 들어 있습니다. 파일 무결성은 **SHA256SUMS**로 확인하세요.

## 측정과 한계

두 작가 29점의 균형 모드 CPU 검사에서 INT8과 FP16 모두 1순위 27점, 상위 5개 안에 28점이 들었습니다. 전체 작가군 정확도는 미검증이며 원본 모델 학습 자료와 겹칠 수 있습니다. 점수로 실제 원작자나 혼합 비율을 판단할 수 없습니다. 미등록 작가도 오인할 수 있습니다. 화면 크기별 Chromium 테스트를 했으며 실제 Android 기기와 GPU 성능은 미검증입니다.

## 출처와 이용 조건

자체 코드는 MIT입니다. [heathcliff01/Kaloscope2.0](https://huggingface.co/heathcliff01/Kaloscope2.0/tree/6b4a2e6edfacfe17df089df98d4f8298473ba64e)과 [DraconicDragon/Kaloscope-onnx](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0)의 Apache-2.0 표기 및 연구·교육용 안내를 따릅니다. LSE가 대형 ONNX 가중치의 저장 형식을 FP16·INT8로 변환했습니다. 모바일 파일은 INT8에서 분류층을 분리해 블록 단위로 계산합니다. 추가 학습은 없습니다. 클래스 CSV 파일명을 변경하고 [Danbooru](https://danbooru.donmai.us/tags) 작가 태그와 별칭을 연결했습니다. 모델 카드 두 개, 라이선스와 ONNX Runtime Web 고지는 ZIP에 들어 있습니다. 모델 공유 시 함께 전달하세요. 원본 학습 이미지별 이용 권한은 확인되지 않았습니다.

免责声明: 本模型仅供研究和教育用途。在商业应用中使用时，请确保遵守相关法律法规和伦理准则。
