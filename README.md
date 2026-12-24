# Lunaru Vision 3 · Style Engine

**v3.0.0-alpha.1**은 이미지 분석, 작가 후보, 작품 유사도와 프롬프트 편집을 기기 안에서 실행합니다. 자체 모델의 학습 범위는 미술관 작가 50명입니다. 현대 일러스트에는 별도로 선택한 Kaloscope 2.0 모델과 Danbooru 태그를 사용합니다.

[릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/v3.0.0-alpha.1) · [검증 보고서](reports/V3.md) · [모델 카드](MODEL_CARD.md) · [데이터와 권리](DATASET.md) · [참고 프로젝트](docs/REFERENCES.md) · [로드맵](ROADMAP.md) · [변경 이력](CHANGELOG.md)

## 바로 사용하기

1. [Lunaru-Vision-3.zip](https://github.com/Aftty/lunaru-style-engine/releases/download/v3.0.0-alpha.1/Lunaru-Vision-3.zip)을 풀어 **Lunaru-Vision-3.html**을 최신 Chromium 브라우저에서 엽니다. **이미지 열기**에서 JPEG·PNG·WebP 한 장을 선택하세요. 애니메이션은 제외하며 파일은 24 MiB, 해상도는 2천만 화소까지 지원합니다. 첫 실행에 네트워크나 유료 API가 필요 없습니다.
2. **그림체 분석**에서 색감, 명도, 대비, 선과 채색 지표를 확인합니다. 네 영역을 한눈에 비교하거나 3×3 격자의 한 칸을 선택하세요. **이미지 비교**에는 기본 시각 특징과 자체 모델의 코사인 유사도를 함께 표시합니다.
3. **작가 후보**에서 내장 모델은 미술관 소장품과 비교합니다. **현대 일러스트**에는 [fp16.onnx](https://github.com/Aftty/lunaru-style-engine/releases/download/v3.0.0-alpha.1/fp16.onnx) 또는 [int8.onnx](https://github.com/Aftty/lunaru-style-engine/releases/download/v3.0.0-alpha.1/int8.onnx) 한 파일을 내려받아 **모델 선택**에서 여세요. 순위 보존에는 FP16(368 MB), 저장 공간과 메모리가 부족하면 INT8(186 MB)을 권장합니다. 실행에는 더 큰 메모리가 필요합니다. 두 파일 모두 외부 가중치의 저장 형식을 바꾼 연구·교육용 변환본입니다.
4. 설정에서 **모델을 저장해 자동으로 열기**를 체크한 다음 모델을 선택하면 검증에 성공한 파일을 브라우저에 저장합니다. 저장본 삭제는 기기 캐시를 지웁니다. 파일 위치, 브라우저, 시크릿 모드나 저장 공간에 따라 영구 저장이 제한될 수 있습니다. WebGPU를 지원하지 않거나 초기화·실행에 실패하면 WASM을 사용합니다. WebAssembly SIMD, Web Crypto와 gzip DecompressionStream을 지원하는 최신 브라우저가 필요합니다.
5. **프롬프트**에서 측정한 그림체 태그를 고르고 작가 태그를 최대 6개까지 직접 조합합니다. PixAI·NovelAI 형식과 가중치를 확인한 뒤 복사할 수 있습니다. 기기에 직접 저장한 조합은 최대 30건이며 파일명, 특징 벡터, 태그, 입력한 문구를 포함합니다. 원본 이미지는 저장하지 않습니다. **기록 삭제**로 지울 수 있습니다. **결과 저장**은 JSON을 내보냅니다.
6. [Lunaru 개발판 연결](integration/README.md)은 별도 로컬 사본에서 작품 이미지를 전달하고 확인을 거쳐 프롬프트 초안을 교체합니다. 공개 사이트는 변경하지 않았습니다.

작가 태그 검색 89,978개와 활성 별칭 7,121개 중 일부만 실제 모델 출력에 연결됩니다. Kaloscope의 출력 39,261개 중 39,061개가 서로 다른 공식 작가 태그 39,027개에 대응합니다. 원본 일치는 해시로 확인한 게시물 12점에 한정합니다. 미등록 작가를 잘못 추천할 수 있어 중앙과 전체 그림의 1순위가 일치할 때만 표시하는 설정도 제공합니다. 점수는 후보 순위용입니다. 원작자·저작권·혼합 비율을 확정하지 않습니다. 링크를 직접 누르면 해당 외부 사이트가 열립니다.

## 설치와 재현

개발 브랜치는 `v3.0-development`입니다. Linux x86-64, Python 3.12, CPU 환경에서 확인했습니다. 아래 명령은 저장소 루트의 새 경로를 가정합니다. 기존 파일을 덮어쓰지 않습니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
python -m pytest -q
```

### 자체 모델과 로컬 API

릴리스의 `vision.json` 하나를 `data/`에 저장합니다. ONNX, 작가 라벨, 참조 작품 정보와 미등록 비교 자료를 포함합니다. 별도 `vision.onnx`는 추론 그래프만 필요한 경우에 사용하세요. 공개 배포물은 `SHA256SUMS`와 대조하세요.

```bash
python scripts/vision.py infer data/vision.json illustration.png
python scripts/local_api.py data/vision.json --port 8765
# 다른 터미널에서 실행
curl --data-binary @illustration.png -H 'Content-Type: image/png' http://127.0.0.1:8765/v3/analyze
```

API는 단일 사용자용으로 127.0.0.1에서만 실행합니다. 파일 경로나 URL 대신 이미지 본문을 보내세요. 브라우저 Origin이 있는 요청은 거절합니다. 포트를 외부에 노출하지 마세요. 브라우저 스튜디오에는 이 서버가 필요 없습니다.

### 자체 학습 및 후보 검색

서로 다른 승인 원장을 사용합니다. 처음 두 명령은 미술관 자료를 다운로드합니다. 개인 자료의 출처와 권리는 [데이터 규약](DATASET.md)을 따릅니다. 보류용 비교 자료를 붙이지 않아도 학습 결과를 사용할 수 있습니다.

```bash
python scripts/v3data.py data/v3
python scripts/cma.py data/extended --extended
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 python scripts/vision.py train data/v3/manifest.json runs/core --epochs 32
python scripts/guard.py runs/core/vision.json data/v3/manifest.json data/extended/manifest.json runs/vision.json
python scripts/vision.py enrol runs/vision.json data/v3/manifest.json runs/profiles.json
python scripts/vision.py search runs/vision.json runs/profiles.json illustration.png
```

등록은 검증된 원장의 학습 분할만 사용합니다. 검색은 작가별 평균 특징과의 유사도를 출력합니다. 분류기 라벨이나 보류 정책은 변경하지 않습니다. [검증 명령과 결과](reports/V3.md)를 참조하세요.

### Danbooru와 웹 빌드

릴리스의 `danbooru.json`, `vision.json`을 `data/`에 둡니다. `mapping.csv`와 FP16 또는 INT8 중 선택한 한 파일을 `data/kaloscope/`에 두고 모델 파일명을 `kaloscope.onnx`로 바꿉니다. [기존 FP32](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)도 지원합니다.

```bash
lse danbooru data/danbooru.json illustration.png --models data/kaloscope --limit 5 --min-score 0.05 --agreement-only
npm --prefix web ci --ignore-scripts
python scripts/safe_studio.py --danbooru data/danbooru.json data/kaloscope/mapping.csv runs/v3/Lunaru-Vision-3.html --vision data/vision.json
```

태그와 판화 판별기 갱신은 [dev4 절차](reports/DEV4.md), 가중치 변환은 [경량화 기록](reports/COMPACT.md)을 따릅니다. 일반 태그와 캐릭터 후보를 원하는 경우에 한해 [WD 자동 태깅 CLI](reports/TAGGER.md)를 사용할 수 있습니다. 이 외부 모델은 별도 다운로드입니다.

### 이전 Safebooru 스튜디오 만들기

아래 명령은 Safebooru 태그 메타데이터, 공개 모델 파일과 브라우저 런타임을 받습니다. 개발 브랜치에 모델, 전체 태그 목록, 분석 이미지가 저장되지 않도록 `data/`와 `runs/`를 사용합니다. 40페이지 갱신에는 시간이 걸리고 실행일에 따라 태그 수가 달라집니다. `--pin`으로 필요한 작가 태그를 개별 확인할 수 있습니다.

```bash
python scripts/safe_tags.py data/safe.json --pages 40 --pin utagawa_hiroshige
python scripts/fetch_kaloscope.py data/kaloscope --with-model
npm --prefix web ci --ignore-scripts
python scripts/safe_studio.py data/safe.json data/kaloscope/mapping.csv runs/safe.studio.html
lse safebooru data/safe.json illustration.png --models data/kaloscope --limit 5 --min-score 0.05
```

이미 [GitHub 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)에서 `kaloscope.onnx`와 `mapping.csv`를 받았다면 두 파일을 `data/kaloscope/`에 넣고 위의 `fetch_kaloscope.py` 단계를 건너뛰세요. 비공개 저장소에 접근할 수 있는 계정으로 로그인해야 합니다. 릴리스에는 SHA256SUMS, Apache-2.0 전문과 원본 모델 카드가 함께 있습니다.

`fetch_kaloscope.py`는 [Hugging Face 원본](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0)을 사용하며 `--with-model`을 생략하면 매핑표만 받습니다. CLI에서 `--models`를 생략하면 원본 일치가 없을 때 `model_required`로 보류합니다. HTML은 매핑표만 있어도 빌드할 수 있습니다. 학습용 작가 라벨 검증은 [데이터 규약](DATASET.md)을 따릅니다.

### 기존 판화 갤러리와 스튜디오 만들기

기존 6인 판화와 7인 혼합 실험은 별도 명령으로 유지합니다. 이 분류기의 결과는 위 Safebooru 후보에 합치지 않습니다. [dev2 검증 보고서](reports/DEV2.md)에서 이전 실험과 한계를 확인할 수 있습니다.

첫 명령만 미술관 서버에서 [기본 원장](docs/cma-cc0.json)과 [학습 전용 원장](docs/cma-extra.json)의 JPEG 187장을 받아 해시를 확인합니다. 이미 받은 파일이 있다면 `python scripts/cma.py data/prints data/cache --extended`처럼 캐시 디렉터리를 지정할 수 있습니다. 예제 HTML과 가중치, 원본은 Git에 넣지 않습니다.

```bash
python scripts/cma.py data/prints --extended
lse fit data/prints/manifest.json runs/prints.gallery.json
lse score data/prints/manifest.json runs/prints.gallery.json
lse studio data/prints/manifest.json runs/prints.gallery.json runs/lunaru.studio.html \
  --thumbnails --sample data/prints/1948.307.jpg --sample data/prints/1943.5.jpg \
  --sample data/prints/1985.317.jpg --sample data/prints/1948.306.jpg
```

`--thumbnails`를 쓰면 학습 이미지 미리보기가, `--sample`을 쓰면 선택한 사진의 파일명과 축소본이 포함됩니다. 두 옵션을 생략해도 학습된 분류기, 라벨, 특징 벡터와 식별자가 포함됩니다. 개인 자료로 만든 HTML과 갤러리는 해당 정보의 배포 권한도 확인하세요.

### 단부루와 대조한 자료로 로컬 학습

위의 확장 판화를 준비한 후 실행합니다. [작품별 검토 기록](docs/danbooru-commons.json)과 일치하는 Wikimedia Commons PNG만 받습니다. 각 역할에 사용한 작품과 이용 조건은 [데이터 안내](docs/DANBOORU.md)에서 확인하세요.

```bash
python scripts/danbooru.py data/pilot --base data/prints/manifest.json
lse fit data/pilot/manifest.json runs/pilot.gallery.json
lse score data/pilot/manifest.json runs/pilot.gallery.json
```

### JSON 분석

```bash
lse describe data/prints/1948.306.jpg
lse match runs/prints.gallery.json data/prints/1948.306.jpg --compare data/prints/1948.307.jpg --limit 6
```

`describe`는 모델 없이 픽셀을 측정합니다. `match`는 학습 결과가 있어야 작동합니다. 표준 출력은 JSON 한 건입니다. 잘못된 이미지나 파일 누락 시 표준 오류로 오류 정보를 내보내고 종료 코드 2를 반환합니다.

| 필드 | 의미 |
| --- | --- |
| `visual` | 팔레트, 밝기 히스토그램, 색·선·채색 지표와 분위기 단서 |
| `status`, `reason` | 후보를 표시하면 ranked, 보류하면 unknown과 사유 |
| `candidates` | 분류기 점수순 최대 5개. 보류 시 빈 배열 |
| `similar_artists`, `similar_works` | 작가 평균 벡터 및 참고작 벡터와의 코사인 유사도 |
| `style_cosine` | CLI의 두 이미지 비교값. 브라우저에서는 `comparison.style_cosine` |

### ONNX와 브라우저 검사

```bash
lse export-gallery runs/prints.gallery.json runs/prints.onnx
python scripts/validate_gallery.py data/prints/manifest.json runs/prints.gallery.json runs/prints.onnx runs/prints.parity.json
python scripts/gallery_reference.py runs/prints.gallery.json data/prints/1948.306.jpg > runs/web-input.json
npm --prefix web ci --ignore-scripts
node web/runtime.test.mjs
node web/studio.test.mjs runs/lunaru.studio.html
node web/parity.mjs runs/lunaru.studio.html runs/prints.parity.json
node web/smoke.mjs runs/prints.onnx runs/web-input.json
```

Node 24와 Chromium에서 확인했습니다. 브라우저 실행 경로는 `CHROMIUM`으로 바꿀 수 있습니다. 검사 파일에는 로컬 이미지 경로가 들어가므로 `runs/`에 보관하세요. 단일 HTML은 자체 JavaScript로 실행됩니다. 별도 `web/runtime.mjs`에서 ONNX Runtime Web의 WebGPU 우선 선택과 WASM 대체 실행을 검사합니다.

## v0.1 CNN 호환

`train`, `evaluate`, `infer`, `export`와 기존 체크포인트를 지원합니다. `bash scripts/verify.sh`는 합성 데이터로 CNN을 학습하고 FP32·FP16·INT8로 내보냅니다. 이 경로의 64차원 임베딩과 2.0 갤러리의 300차원 특징은 서로 비교할 수 없습니다. [이전 검증 보고서](reports/VERIFICATION.md)를 참고하세요.

[MIT](LICENSE)는 프로젝트 자체 코드에 적용됩니다. 외부 데이터와 가중치에는 각 자료의 이용 조건이 적용됩니다. 독립 엔진에서 진행한 작업이며 기존 Lunaru 사이트와 연결되지 않습니다.
