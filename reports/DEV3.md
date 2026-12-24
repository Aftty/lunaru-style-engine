# LSE 2.0.0.dev3 · Safebooru 작가 태그 검증

2026-12-24 UTC에 Safebooru 태그 목록과 Kaloscope 2.0의 출력 순서를 대조했습니다. **작가 태그 검색, 파일 원본 일치, 모델의 추정은 서로 다른 기능**입니다. 추정 점수는 저작자일 확률로 해석할 수 없습니다.

## 작가 태그 범위

| 항목 | 확인 결과 |
| --- | ---: |
| [Safebooru 작가 태그](https://safebooru.donmai.us/tags?search%5Bcategory%5D=1&search%5Border%5D=count) | 39,984개 |
| [Kaloscope 2.0 출력 클래스](https://huggingface.co/DraconicDragon/Kaloscope-onnx/blob/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0/class_mapping.csv) | 39,261개 |
| 두 목록에서 철자가 일치한 태그 | 30,661개 |
| 원본 대조 등록 | Kasuga 12점 |

[HTML 빌드 기록](dev3-build.json)에 스냅샷 SHA-256과 포함 범위를 남겼습니다. 공식 태그 목록을 게시물 수 순으로 40페이지까지 읽고 `utagawa_hiroshige`를 개별 확인했습니다. 태그 ID가 양수이고 작가 카테고리(1), 사용 중, 게시물 수 양수인 항목에서 검색 연산자를 제외했습니다. 사진이나 게시물 일괄 수집은 수행하지 않았습니다. 전체 사이트를 망라하지 않으며 표시된 게시물 수는 일반 등급에서 열람 가능한 작품 수와 다를 수 있습니다.

[게시물 대조 기록](../lse/safebooru.json)은 기존 [허가 원장](../docs/danbooru-commons.json)의 12점과 원본 파일 식별자, Commons 출처 및 작가 표기를 대조한 결과입니다. `kasuga_(kasuga39)`의 **태그 ID는 1433142**, [작가 프로필](https://safebooru.donmai.us/artists/7400) ID는 7400, 모델 클래스 ID는 14315입니다. 태그 이름을 키로 연결하며 ID끼리 대입하지 않습니다. 동일 SHA-256 파일에는 게시물 링크와 작가 태그만 반환합니다.

## 검증 결과

**[CPU 실측](dev3-cpu.json)** · 원본 파일 비교가 작동하는지 먼저 확인하고 이를 거치지 않고 모델로 같은 그림을 다시 평가했습니다.

| 확인한 내용 | 결과 |
| --- | ---: |
| 등록된 파일의 원본 대조 | 12/12 일치 |
| 모델의 1위에 정답 태그가 있음 | 9/12 |
| 모델의 상위 5개에 정답 태그가 있음 | 10/12 |
| 기본 표시 조건 적용 후 1위 정답 / 오답 / 보류 | 8 / 3 / 1 |
| 별도 판화 34점의 표시 / 점수 부족 / 1위 태그 미확인 | 12 / 19 / 3 |

Kasuga 한 작가의 같은 캐릭터 그림 12점입니다. 외부 모델의 학습 자료와 중복될 가능성이 있으며 독립적인 현대 작가 분류 정확도는 확인되지 않았습니다. 작가 구성이 다른 dev2와 수치를 직접 비교할 수 없습니다. 원작자가 모델에 등록되지 않아도 일러스트 작가 후보가 나올 수 있습니다. 원본 표기는 보존하고 사용자 확인 없이 후보 태그를 작품에 붙이지 마세요.

- Linux x86-64, Python 3.12, ONNX Runtime CPU, 연산 스레드 2개. 모델 검사 및 준비 3.31초, 46점 각각 한 번씩 디코딩·전처리·추론·순위 계산에 중앙값 318 ms, p95 428 ms. 검증 프로세스 최고 RSS 1,539 MiB입니다.
- [Chromium 156 오프라인 검사](dev3-web.json)에서 원본 대조 12건, 작가 태그 검색·복사, 파일 크기 오류, 모델 미선택 보류, 컷오프 변경, JSON 저장, 모델 해제와 두 이미지 비교를 확인했습니다. 외부 HTTP 요청은 0건입니다. ONNX Runtime Web WASM 스레드 1개에서 모델 준비 2.95초, PNG 재인코딩을 포함한 단건 처리 2.86초를 관찰했습니다.
- 판화 `1948.306.jpg`와 원본 대조를 피하도록 재인코딩한 `9944351.png`에서 CPU와 브라우저의 최상위 클래스가 각각 같았습니다. 1위 점수 절대 차이는 최대 0.00000183 미만입니다. 두 번째 그림의 출력은 `kasuga_(kasuga39)`입니다. 사용자가 첨부한 앱 캡처는 원본 일러스트로 간주하지 않았습니다.
- 데스크톱에서 320·390·768·1024·1350픽셀 너비의 가로 넘침을 검사했습니다. 실제 Galaxy S26 Ultra, 삼성 인터넷, 모바일 메모리, GPU 성능은 미검증입니다. 관리형 브라우저의 로컬 파일 직접 이동 제한으로 테스트는 로컬 HTML을 Playwright 응답으로 제공했습니다.
- Python 테스트 83개, Node 런타임 테스트 7개와 Ruff 검사가 통과했습니다. 이전 PyTorch ONNX 내보내기의 폐기 예정 경고 6건이 남습니다. 기존 판화 스튜디오 회귀 검사에서는 34점의 보류·후보 순서·최근접 작가와 작품이 모두 이전 Python 결과와 같았습니다.

## 재현

[README](../README.md)에서 개발 환경과 Safebooru 스튜디오를 준비하고 아래 명령을 실행합니다. 출력 폴더와 로컬 모델 경로를 확인하세요. 검증 원본은 해시로 고정돼 있습니다. 웹 통합 검사는 기록된 CPU 기준 두 건을 사용합니다.

```bash
python scripts/danbooru.py data/commons
python scripts/cma.py data/prints
python scripts/check_safe.py data/safe.json data/kaloscope data/commons data/prints/manifest.json
node web/safe.test.mjs runs/safe.studio.html data/commons data/kaloscope/kaloscope.onnx
python -m pytest -q
node web/runtime.test.mjs
```

다음에는 서로 다른 소재를 그린 여러 현대 작가의 승인 표본으로 미등록 작가 오탐과 모델 점수 하한을 검증해야 합니다. 별칭은 출처에서 관계를 확인한 경우에만 추가하고 모바일의 모델 로딩 메모리도 따로 측정해야 합니다.
