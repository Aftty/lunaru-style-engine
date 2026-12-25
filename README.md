# Lunaru Vision 5 · Kaloscope

[모바일 모델 포함 ZIP](https://github.com/Aftty/lunaru-style-engine/releases/download/v5.0.0-beta.1/Lunaru-Vision-5-Mobile.zip) · [GitHub 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/v5.0.0-beta.1) · [검증 보고서](reports/V5.md) · [모델 카드](MODEL_CARD.md) · [데이터와 권리](DATASET.md) · [변경 이력](CHANGELOG.md) · [로드맵](ROADMAP.md)

**v5.0.0-beta.1**은 한 장의 일러스트를 기기에서 분석해 **Danbooru 작가 태그 39,027개**에서 후보를 찾습니다. Kaloscope 2.0 사전학습 모델에 단부루 태그·별칭 연결, 후보 표시 기준, 모바일 메모리 최적화를 적용했습니다. LSE에서 추가 학습한 가중치나 미술관 참조 자료를 사용하지 않습니다. 유료 API나 계정이 필요 없습니다.

## 처음 사용하기

1. **[Lunaru-Vision-5-Mobile.zip](https://github.com/Aftty/lunaru-style-engine/releases/download/v5.0.0-beta.1/Lunaru-Vision-5-Mobile.zip)** 한 파일(약 202 MB)을 받아 압축을 풉니다. PC에서도 같은 파일로 시작할 수 있습니다.
2. 최신 Chromium에서 **Lunaru-Vision-5.html**을 엽니다. 파일 미리보기 대신 브라우저에서 실행하세요. 직접 열기가 제한되면 아래 로컬 실행 방법을 참조하세요.
3. **모델 선택**에서 같은 폴더의 **mobile.lse5**를 선택합니다. 다음에도 쓸 경우 선택 전에 **모델 저장 및 자동 열기**를 체크하세요. 모델은 해시 검증과 초기화에 성공한 뒤 해당 브라우저에 저장됩니다. **모델 해제**는 메모리에서 내리고 **저장본 삭제**는 저장한 복사본을 지웁니다.
4. **이미지 열기**에서 24 MiB, 2천만 화소 이내의 JPEG·PNG·WebP 정지 이미지를 고르세요. 이미지부터 골라도 모델 로드가 끝나면 자동으로 분석합니다. 입력 이미지를 추론 서버로 보내지 않습니다. 링크를 직접 누르면 외부 사이트가 열립니다.
5. **작가 후보**에서 태그를 복사하거나 일반 등급 게시물을 확인하세요. **프롬프트**에서 원하는 후보를 최대 6개까지 선택하고 가중치를 편집해 PixAI·NovelAI 문구를 만들 수 있습니다. **결과 저장**은 JSON을 내보냅니다.

### 분석 옵션

| 방식 | 실행 | 선택 기준 |
| --- | --- | --- |
| 빠르게 · 기본 | 중앙부 1회 | 모바일에서 지연과 연산량을 줄일 때 |
| 균형 | 중앙부와 전체 2회 | 세로로 길거나 가장자리 정보가 중요한 그림 |
| 엄격하게 | 균형과 동일 | 두 영역 및 평균 1순위가 모두 같을 때만 표시 |

후보 수는 1~25개, 최소 점수는 0~1입니다. 기본값은 5개와 0입니다. 1순위가 0.05 미만이면 낮은 점수로 표시합니다. 최소 점수를 높이거나 엄격하게를 선택하면 더 자주 보류합니다. 등록되지 않은 작가도 높은 점수를 받을 수 있습니다. 이 순위로 원작자, 저작권, 그림체 혼합 비율을 확정할 수 없습니다.

**태그 연결 범위**는 모델 출력 39,261개 중 매핑 39,061개, 별칭 통합 후 고유 작가 태그 39,027개입니다. 200개 미연결 출력도 점수 계산에 남겨 둡니다. 이 중 하나가 1순위면 보류하며 중간 순위는 건너뜁니다. 전체 검색 목록 89,978개와 별칭 7,121개는 더 넓습니다. 검색 결과의 **분류 가능**과 **검색 전용** 표시로 구분할 수 있습니다.

**그림체 분석**에서 대표색과 선, 밝기, 명암을 보고 네 영역과 3×3 선택 칸을 비교합니다. **이미지 비교**와 **내 작가 자료**에는 300차원 시각 특징을 사용합니다. 개인 비교 자료는 권리를 확인한 그림 최대 120점의 해시·특징·태그·출처를 보관합니다. 프롬프트 기록은 파일명·특징·태그·입력 문구를 포함해 최대 30건을 저장합니다. 두 저장소 모두 원본 이미지를 보관하지 않으며 모델을 재학습하지 않습니다. 같은 기기에서 각 메뉴로 삭제할 수 있습니다. V4 개인 기록은 V5와 분리됩니다.

### 실행 환경

모델 로드에는 Web Crypto, Web Worker, WASM SIMD 및 gzip DecompressionStream을 지원하는 브라우저가 필요합니다. WebGPU 장치와 버퍼 한도를 검사하고 지원하지 않거나 실행에 실패하면 WASM으로 전환합니다. 기기에서 불안정하면 **WASM만 사용**을 켜고 모델을 다시 여세요. 저장 공간, 비공개 모드, 파일 경로와 브라우저 정책에 따라 자동 저장과 파일 열기가 제한됩니다. 실제 Android와 삼성 인터넷은 아직 검증하지 않았습니다.

PC에서 직접 열 수 없으면 압축을 푼 전용 폴더로 이동해 실행하고 같은 기기에서 [분석기](http://127.0.0.1:8765/Lunaru-Vision-5.html)를 엽니다.

```bash
python -m http.server 8765 --bind 127.0.0.1
```

[개발판 연결 방법](integration/README.md)은 별도 Lunaru 사본에서 작품 전달과 프롬프트 적용을 지원합니다. 공개 사이트는 변경하지 않았습니다.

## 모델과 개발 환경

[릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/v5.0.0-beta.1)에서 필요한 파일만 받으세요. 별도 모델을 가진 사용자는 작은 **Lunaru-Vision-5.zip**(10.2 MB)만 내려받을 수 있습니다. 압축 파일의 HTML에는 태그와 클래스 매핑, 실행 런타임이 들어 있습니다.

| 모델 | 크기 | 용도 |
| --- | ---: | --- |
| mobile.lse5 | 186.23 MB | V5 웹 전용, INT8 분류층을 블록 단위로 읽음 |
| int8.onnx | 186.23 MB | Python 또는 웹에서 사용하는 단일 ONNX 그래프 |
| fp16.onnx | 368.22 MB | 저장 시 양자화 오차를 줄인 PC용 대안 |

실행 중 메모리는 파일 크기를 초과합니다. 파일은 릴리스의 SHA256SUMS와 대조하세요. 개발 브랜치는 `v5.0-development`입니다. Linux x86-64에서 아래 환경을 확인했습니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
npm --prefix web ci --ignore-scripts
```

릴리스의 `int8.onnx`, `danbooru.json`, `mapping.csv`를 `data/`에 넣고 실제 이미지 경로를 지정하세요. 새 출력 경로를 사용합니다.

```bash
python scripts/v5.py data/int8.onnx data/danbooru.json data/mapping.csv illustration.png --mode balanced --limit 10 --min-score 0.01
mkdir -p runs/v5
python scripts/mobile_v5.py data/int8.onnx runs/v5/mobile.lse5
python scripts/safe_studio.py --danbooru --v5 data/danbooru.json data/mapping.csv runs/v5/Lunaru-Vision-5.html
```

Python의 모드는 `fast`, `balanced`, `strict`입니다. 모델·클래스 순서·태그 원장의 해시를 검증합니다. [실제 평가와 재현 명령](reports/V5.md)에서 사용한 검사 범위와 한계를 확인하세요.

자체 코드의 [MIT 라이선스](LICENSE), Kaloscope 2.0 및 ONNX 변환본의 Apache-2.0 표기와 연구·교육용 안내를 따릅니다. 모델 배포 시 ZIP에 포함한 두 원본 카드와 저작권 고지, Apache-2.0 전문, 변경 내용을 함께 전달하세요. [참고 프로젝트](docs/REFERENCES.md) · [V4 사용법](https://github.com/Aftty/lunaru-style-engine/tree/v4.0.0-alpha.1)
