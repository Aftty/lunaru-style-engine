# Lunaru Style Engine · v0.1.0

이미지를 64차원 벡터로 변환하고 같은 모델로 분석한 두 이미지의 그림체 유사도와 등록 라벨별 후보 순위를 계산하는 독립 Python 엔진입니다. 설치 후 학습과 추론은 로컬에서 실행합니다. 외부 추론 API, 계정, 이미지 업로드가 필요 없습니다.

**연구용 초기 버전입니다.** 클리블랜드 미술관 CC0 목판화 119장 실험에서 등록 작가 6명의 테스트 작품 26장 중 1순위가 맞은 작품은 8장입니다. 현대 일러스트에는 검증되지 않았습니다. 별도 합성 모델은 기하학 패턴만 분류합니다. 후보 점수는 저작자나 권리자를 증명하지 않습니다.

[검증 보고서](reports/VERIFICATION.md) · [판화 결과](reports/prints.json) · [합성 결과](reports/results.json) · [모델 카드](MODEL_CARD.md) · [데이터 준비](DATASET.md) · [참고 프로젝트와 저작권](docs/REFERENCES.md) · [로드맵](ROADMAP.md)

## 재현하기

검증 환경은 Linux x86-64, Python 3.12, CPU입니다. 저장소 루트에서 실행합니다. 설치 시 PyTorch CPU 인덱스와 PyPI에 접근합니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
bash scripts/verify.sh
python -m pytest -q
```

`scripts/verify.sh`는 합성 이미지 생성, 검수, 20 에포크 학습, 테스트, 비교 추론, ONNX 변환, CPU 측정을 차례로 실행합니다. 결과는 `runs/verify/`에 남습니다. 기존 결과를 덮어쓰지 않으므로 재실행할 때는 `bash scripts/verify.sh runs/second`처럼 새 경로를 지정하세요. 최소 설치는 `pip install -e .`이며 기본 모델의 학습과 추론만 가능합니다.

## CC0 목판화 실험

저장소에는 승인한 공개 메타데이터와 해시만 있습니다. 첫 명령은 [미술관](https://www.clevelandart.org/open-access)에서 웹 크기 JPEG 119장을 다운로드하고 해시를 검사합니다. 이미 받은 파일이 있으면 마지막에 캐시 디렉터리를 인수로 추가할 수 있습니다. 검증된 체크포인트를 따로 받았다면 `lse infer`만으로도 실행할 수 있습니다.

```bash
python scripts/cma.py data/prints
lse train data/prints/manifest.json runs/prints.pt
lse evaluate data/prints/manifest.json runs/prints.pt
lse infer runs/prints.pt data/prints/1948.306.jpg --compare data/prints/1948.307.jpg
lse export data/prints/manifest.json runs/prints.pt runs/prints-onnx
```

위 두 판화의 검증 실행에서는 코사인 유사도 0.9652가 나왔고 첫 판화의 작가 후보는 보류했습니다. 거절된 경우에도 유사도는 계산됩니다. 모델을 다시 학습하면 환경에 따라 수치가 달라질 수 있습니다.

## 합성 데이터 개별 명령

```bash
python scripts/fixture.py data/demo
lse audit data/demo/manifest.json
lse train data/demo/manifest.json runs/demo.pt --epochs 20
lse evaluate data/demo/manifest.json runs/demo.pt
lse infer runs/demo.pt data/demo/dots-000.png --compare data/demo/rings-000.png --embedding
lse export data/demo/manifest.json runs/demo.pt runs/onnx
```

`lse`와 `python -m lse`는 같은 명령입니다. `infer`의 표준 출력은 JSON 한 건입니다. 모델 누락, 호환되지 않는 체크포인트, 잘못된 이미지 등의 실행 오류는 표준 오류로 JSON을 쓰고 종료 코드 2를 반환합니다. 명령 문법 오류에는 argparse 사용법을 표시합니다. 신뢰할 수 있는 로컬 체크포인트만 사용하세요.

| 필드 | 해석 |
| --- | --- |
| `domain` | `synthetic`은 패턴 실험, `artist`는 검수한 작가 데이터로 학습한 경우 |
| `model_sha256` | 비교에 사용한 체크포인트의 식별값 |
| `status`, `candidates` | `ranked`는 최대 5개 후보, `unknown`은 빈 배열 |
| `max_score`, `threshold` | 코사인 최고점과 검증 세트에서 보정한 거절 기준 |
| `style_cosine` | `--compare` 사용 시 두 임베딩 간 코사인 값, 범위 −1~1 |
| `embedding` | `--embedding` 사용 시 첫 이미지의 64개 실수 |

`export`는 FP32, FP16, INT8 그래프와 `metadata.json`을 생성합니다. 메타데이터에는 입력 크기, 라벨 순서, 임계값, 검증 수치가 포함됩니다. 웹에서는 현재 FP32 경로만 검증했습니다.

## 브라우저 점검

먼저 `bash scripts/verify.sh`를 실행하세요. Node 24와 Chromium을 사용합니다. 다른 경로의 Chromium은 `CHROMIUM` 환경 변수로 지정합니다.

```bash
npm --prefix web ci --ignore-scripts
node web/runtime.test.mjs
node web/smoke.mjs runs/verify/onnx/fp32.onnx runs/verify/reference.json
```

테스트는 일시적인 루프백 서버와 헤드리스 Chromium으로 실제 추론을 실행합니다. `web/runtime.mjs`는 전처리가 끝난 NCHW 텐서를 받습니다. WebGPU 어댑터가 없거나 세션 생성·실행이 실패하면 WASM을 시도합니다. WASM도 실패하면 오류를 전달합니다. 현재는 검증용 단일 실행 코드입니다. 모바일 이미지 디코딩과 세션 재사용은 v0.3에서 다룹니다.

## 공개 범위

[MIT](LICENSE)를 프로젝트 자체 코드에 적용했습니다. 외부 모델과 작가별 원본 데이터의 이용 조건은 독립적입니다. 비공개 권리 증빙, 비공개 승인 목록, 가중치와 출력은 Git에서 제외한 `private/`, `data/`, `runs/`에 보관하세요. 배포 전에 추적 파일과 메타데이터를 직접 검토하세요. 기존 Lunaru와 별개로 관리하며 공개 사이트를 변경하지 않습니다.
