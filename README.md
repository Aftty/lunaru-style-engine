# Lunaru Style Engine · 2.0 개발판

이미지의 대표 색상과 선화, 밝기 분포를 측정하고 등록한 자료에서 유사한 작품과 작가를 찾습니다. **스튜디오 HTML 한 파일**에 분석 코드와 학습 결과가 들어갑니다. 파일을 브라우저에서 열면 인터넷이나 외부 API 없이 사용할 수 있습니다.

클리블랜드 미술관 CC0 목판화로 학습한 연구용 예제입니다. 등록 작가 6명의 테스트 작품 26장 중 거절 전 1순위 정답은 13장입니다. 기준을 적용하면 20장을 보류했습니다. 현대 일러스트에서 정확도는 확인하지 않았습니다. 후보 점수나 유사도로 작가와 권리자를 확정할 수 없습니다.

[검증 보고서](reports/V2.md) · [모델 카드](MODEL_CARD.md) · [데이터와 권리](DATASET.md) · [참고 프로젝트 분석](docs/REFERENCES.md) · [로드맵](ROADMAP.md) · [변경 이력](CHANGELOG.md)

## 스튜디오 사용법

1. 제공받거나 아래에서 생성한 HTML을 JavaScript가 허용된 브라우저에서 엽니다. 문서 미리보기에서 실행이 제한되면 파일을 저장한 뒤 브라우저로 여세요.
2. **이미지 열기**를 선택하거나 정적 JPEG, PNG, WebP를 끌어 놓습니다. 24 MiB, 2천만 픽셀까지 처리합니다. 예시는 작은 그림을 눌러 바꿀 수 있습니다.
3. **그림체 분석**에서 색상 코드를 복사하고, 채도·명도·대비와 윤곽 밀도를 확인합니다. **이미지 비교**에서 두 번째 그림을 열거나 하단의 유사 작품을 누르면 코사인 유사도와 항목별 차이를 볼 수 있습니다.
4. **작가 후보**는 모델이 보류할 수 있습니다. **유사 작가**는 작가별 평균 특징과 가까운 순서로 표시합니다. **결과 저장**은 현재 분석을 JSON으로 내려받습니다. 사용자가 연 이미지 파일은 JSON에 포함하지 않습니다.

## 설치와 재현

개발 브랜치는 `v2.0-development`입니다. Linux x86-64, Python 3.12, CPU 환경에서 확인했습니다. 아래 명령은 저장소 루트의 새 경로를 가정합니다. 기존 파일을 덮어쓰지 않습니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
python -m pytest -q
```

### 판화 갤러리와 스튜디오 만들기

첫 명령만 미술관 서버에서 [승인 원장](docs/cma-cc0.json)의 JPEG 119장을 받아 해시를 확인합니다. 이미 받은 파일이 있다면 마지막에 캐시 디렉터리를 추가할 수 있습니다. 예제 HTML과 가중치, 원본은 Git에 넣지 않습니다.

```bash
python scripts/cma.py data/prints
lse fit data/prints/manifest.json runs/prints.gallery.json
lse score data/prints/manifest.json runs/prints.gallery.json
lse studio data/prints/manifest.json runs/prints.gallery.json runs/lunaru.studio.html \
  --thumbnails --sample data/prints/1948.307.jpg --sample data/prints/1943.5.jpg \
  --sample data/prints/1985.317.jpg --sample data/prints/1948.306.jpg
```

`--thumbnails`를 쓰면 학습 이미지 미리보기가, `--sample`을 쓰면 선택한 사진의 파일명과 축소본이 포함됩니다. 두 옵션을 생략해도 학습된 분류기, 라벨, 특징 벡터와 식별자가 포함됩니다. 개인 자료로 만든 HTML과 갤러리는 해당 정보의 배포 권한도 확인하세요.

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
