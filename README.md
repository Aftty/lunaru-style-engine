# Lunaru Style Engine · 2.0 개발판

**2.0.0.dev4**는 [Danbooru 작가 태그](https://danbooru.donmai.us/tags?search%5Bcategory%5D=1&search%5Border%5D=count)와 활성 별칭으로 작가 후보를 정리합니다. 태그를 검색·복사하고 원본 게시물을 대조하거나 연구용 [Kaloscope 2.0](https://huggingface.co/DraconicDragon/Kaloscope-onnx)으로 후보를 추정할 수 있습니다. 분석 과정에서 그림이나 파일 해시를 외부로 보내지 않습니다.

[실측 보고서](reports/DEV4.md) · [모델 카드](MODEL_CARD.md) · [데이터와 권리](DATASET.md) · [참고 프로젝트 분석](docs/REFERENCES.md) · [로드맵](ROADMAP.md) · [변경 이력](CHANGELOG.md)

## 일러스트 스튜디오 사용법

1. [Danbooru 개발판](https://github.com/Aftty/lunaru-style-engine/releases/tag/lse-danbooru-dev4)에서 `Lunaru-Danbooru-dev4.zip`을 내려받고 압축을 푸세요. 안의 HTML을 브라우저에서 열면 **작가 후보** 탭의 태그 검색과 원본 대조를 바로 쓸 수 있습니다. 파일 미리보기에서 작동하지 않으면 파일을 저장한 뒤 브라우저로 여세요. 검색 결과의 태그를 누르면 일반 등급(`rating:g`) 검색으로 이동합니다.
2. **이미지 열기**에서 JPEG·PNG·WebP를 선택합니다. 등록 원본 12점과 파일이 같으면 **원본 일치**와 게시물 링크가 표시됩니다. 색감과 선화, 두 이미지 비교에는 작가 분류 모델이 필요 없습니다.
3. 다른 그림은 [GitHub 모델 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)의 **Assets**에서 `kaloscope.onnx`를 내려받은 뒤 **모델 선택**에서 엽니다. 스튜디오는 이 파일 하나로 작동합니다. 734 MB 모델의 해시를 검증한 뒤 브라우저에서 로컬 WASM으로 실행합니다. 메모리 여유가 있는 PC를 권장합니다. 탭을 닫으면 모델을 다시 선택해야 합니다.
4. **AI 추정**에서는 후보 수와 최소 점수를 조절할 수 있습니다. 중앙부와 전체 그림을 분석해 별칭을 합산합니다. 1위가 미확인 태그이거나 학습한 판화 표본과 매우 유사하면 보류합니다. 중간 순위가 비면 그 순위의 태그가 필터에서 제외된 것입니다. **결과 저장**으로 JSON을 내려받습니다.

작가 태그 89,978개와 별칭 7,121개를 검색할 수 있습니다. Kaloscope의 39,261개 출력 중 39,061개를 서로 다른 작가 태그 39,027개로 연결했습니다. 등록 태그 수는 분류 정확도를 의미하지 않습니다. 후보 순위와 점수로 원작자를 확정할 수 없습니다. 외부 가중치는 별도로 제공되며 공개 모델 카드의 연구·교육용 안내와 [라이선스 검토](docs/REFERENCES.md)를 확인하세요.

## 설치와 재현

개발 브랜치는 `v2.0-development`입니다. Linux x86-64, Python 3.12, CPU 환경에서 확인했습니다. 아래 명령은 저장소 루트의 새 경로를 가정합니다. 기존 파일을 덮어쓰지 않습니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
python -m pytest -q
```

### Danbooru 모드

[개발판 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/lse-danbooru-dev4)의 `danbooru.json`을 `data/`에, [기존 모델 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)의 `kaloscope.onnx`와 `mapping.csv`를 `data/kaloscope/`에 둡니다. 이미 받은 기초 모델은 다시 받을 필요가 없습니다.

```bash
lse danbooru data/danbooru.json illustration.png --models data/kaloscope --limit 5 --min-score 0.05
npm --prefix web ci --ignore-scripts
python scripts/safe_studio.py --danbooru data/danbooru.json data/kaloscope/mapping.csv runs/dan.studio.html
python scripts/export_artist.py data/danbooru.json data/kaloscope/mapping.csv runs/artist-head.onnx
```

스튜디오에는 작가 태그와 판화 판별기가 들어 있습니다. 별도 `artist-head.onnx`는 모델 출력을 처리하는 개발자용 파일입니다. 스튜디오의 **모델 선택**에는 `kaloscope.onnx`를 넣으세요. 태그 갱신과 판화 판별기 학습은 [재현 절차](reports/DEV4.md)를 따릅니다.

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
