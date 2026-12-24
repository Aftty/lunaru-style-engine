# Danbooru 작가 태그 적용 결과

2026-12-24 UTC · LSE 2.0.0.dev4 · CPU 및 Chromium 개발 환경

## 작가 태그 범위

[Danbooru 공식 API](../docs/danbooru-sources.json)에서 작가 카테고리 1, 게시물 수 양수, 폐기되지 않은 태그만 골랐습니다. 활성 별칭은 대상이 확인된 경우만 사용합니다. 확인되지 않은 이름을 비슷한 철자로 바꾸지 않습니다. [스냅샷](dev4-tags.json)은 검색용 태그 89,978개, 별칭 7,121개입니다. 전체 Danbooru를 포괄하지 않습니다.

| Kaloscope 출력 39,261개 기준 | 개수 |
| --- | ---: |
| 이전 Safebooru 목록에 직접 연결 | 30,661 |
| Danbooru 직접 연결 | 38,128 |
| 검증된 별칭을 통한 추가 연결 | 933 |
| 총 연결 | 39,061 (99.49%) |
| 서로 다른 공식 작가 태그 | 39,027 |
| 미확인 출력 | 200 |

예를 들어 `cocaduel`, `citronplanet`, `shycocoa`의 점수는 `shycocoa`에 합칩니다. 출력 2개가 합쳐진 작가 30명과 3개가 합쳐진 작가 2명이 있습니다. 8,400개 출력이 추가로 연결됐습니다. 새 작가 8,400명을 학습했다는 의미는 아닙니다.

## 동일 이미지 비교

[CPU 결과](dev4-cpu.json)에서 파일 일치 기능을 거치지 않고 Kaloscope를 실행했습니다. 중앙부 기준선은 원 모델의 전체 라벨을 그대로 비교합니다. 태그 연결 단계부터 Danbooru 공식 이름과 별칭을 적용합니다. Top-1/5는 점수 하한과 판화 보류 전 순위입니다. 오른쪽 열은 하한 0.05와 각 단계의 표시 조건을 적용했습니다.

| 방식 | 29점 Top-1 | Top-5 | 1위 표시 정답 / 오답 / 보류 | 판화 34점 오추천 |
| --- | ---: | ---: | ---: | ---: |
| 중앙부 원 모델 | 26 (89.7%) | 27 (93.1%) | 23 / 3 / 3 | 15 |
| 중앙부와 Danbooru 태그 | 26 | 27 | 23 / 3 / 3 | 15 |
| 전체 그림과 중앙부의 점수 평균 후 태그 통합 | 27 | 28 | 26 / 1 / 2 | 12 |
| 판화 판별기까지 적용 | 27 (93.1%) | 28 (96.6%) | 26 / 1 / 2 | 1 |

- Kasuga 12점에서 Top-1은 9→10, Top-5는 10→11입니다. 이 중 기존 학습·검증 분할 10점에서 화면 구성 방식을 살펴본 뒤 전체를 재평가했습니다. 같은 캐릭터를 그린 소규모 회귀 표본입니다.
- Tyson Tan 17점에서는 Top-1과 Top-5가 모두 17→17입니다. 기본 하한을 통과한 정답은 15→16입니다. 이 작가의 작품은 추가 평가에만 사용했습니다. 11점의 캐릭터가 같습니다.
- 태그만 바꾼 단계에서는 두 작가의 순위 개선이 없었습니다. Top-1 개선은 전경과 배경을 포함한 전체 그림을 함께 분석했을 때 나타났습니다. 두 작가 모두 기초 모델의 학습 데이터와 겹칠 가능성이 있습니다. 이 실험으로 다른 작가에 대한 일반화나 미등록 현대 작가의 오탐률을 추정할 수 없습니다.
- 판화 34점은 판별기 학습에서 분리된 테스트 작품입니다. 일부 작가가 학습 표본과 겹칩니다. [dev3](DEV3.md)에서 Safebooru 태그 필터까지 적용한 판화 오추천은 12점이었습니다. 이번 원 모델 기준선 15점은 그 필터를 적용하기 전의 값입니다.

## 구현 및 검증

[학습 자료](../DATASET.md) · [모델 구조](../MODEL_CARD.md) · [브라우저 빌드](dev4-build.json)

- CPU에서 모델과 태그 준비 3.85초, 63점 각각의 디코딩·특징 추출·두 번의 추론·정렬 및 보류 검사 중앙값 564 ms, p95 720 ms, 검증 프로세스 최대 RSS 1,551 MiB입니다. ONNX Runtime CPUExecutionProvider에서 연산 스레드 2개를 사용했습니다. 처리 시간이 늘어나는 대신 이미지 가장자리도 반영합니다.
- [오프라인 Chromium 156](dev4-web.json)에서 원본 12점과 별칭 검색·복사·JSON 저장·모델 해제를 검사했습니다. 외부 HTTP 요청 0건, 모델 준비 2.48초, PNG 재인코딩 포함 한 건 3.21초입니다. 판화와 재인코딩한 일러스트의 1위 클래스는 CPU와 같고 최대 점수 차이는 0.00000241 미만입니다. 320–1350px 화면 너비를 확인했습니다. 스마트폰 실기, GPU, 모바일 메모리는 미검증입니다.
- [ONNX 출력 모델](dev4-onnx.json) 1,496,904바이트에 태그와 판별기를 내보냈습니다. 합성 로짓 4건에서 Python과 최대 점수 차이 0.000000572 미만입니다. 별도 실제 입력 3건(Kasuga, Tyson Tan, 판화 각 1점)의 최고점 그룹과 판화 보류 여부도 일치했습니다.
- Python 94개, Node 11개 테스트와 Ruff가 통과했습니다. 기존 PyTorch ONNX 내보내기의 폐기 예정 경고 6건은 남습니다.

## 재현

[README](../README.md)에서 설치를 마치고 개발판 릴리스의 `danbooru.json`과 Kaloscope 2.0 파일 두 개를 안내된 위치에 둡니다. 아래의 작품 재구성은 각 출처에 접근하며 원장과 파일 해시가 다르면 멈춥니다. 판화 학습에는 확장 원장, 브라우저 검사에는 기본 원장의 테스트 파일 경로를 사용합니다.

```bash
python scripts/cma.py data/extended --extended
python scripts/cma.py data/prints data/extended
python scripts/danbooru.py data/commons
python scripts/check_dan.py data/danbooru.json data/kaloscope data/commons data/extended/manifest.json data/tyson --fetch
python -m pytest -q
node web/runtime.test.mjs
node web/artist.test.mjs
node web/safe.test.mjs runs/dan.studio.html data/commons data/kaloscope/kaloscope.onnx
```

새 버전을 학습하려면 다음 명령으로 공개 메타데이터를 갱신하고 CC0 판화 학습 분할에서 판별기를 맞춥니다. 새 캐시에서 109개 URL을 순차 조회합니다. 순위 페이지와 개별 조회 대상은 이번 검증 원장의 범위에 한정되므로 날짜에 따라 태그 수가 달라집니다. 캐시를 재사용할 때는 `--refresh`를 빼고 `--ledger data/dan-cache/ledger.json`을 지정하세요.

```bash
python scripts/dan_tags.py data/dan-cache data/kaloscope/mapping.csv runs/new.json --refresh --prints data/extended/manifest.json
```
