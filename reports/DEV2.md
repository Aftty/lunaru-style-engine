# LSE 2.0.0.dev2 검증 보고서

등록된 판화 작가 6명의 거절 전 Top-1은 **13/26에서 19/26**으로 개선됐습니다. 단부루 연결 자료를 추가한 7명 실험에서도 판화를 늘리기 전과 후를 비교했습니다. 여기서는 **16/28에서 19/28**로 늘었습니다. 두 비교에서 개선된 항목은 판화입니다. 단부루 연결 자료만으로 여러 현대 작가를 분류할 수 있는지는 아직 확인하지 못했습니다.

## 동일한 평가 작품에서의 결과

각 열 쌍은 검증·테스트 파일의 SHA-256, 라벨, 역할, 중복 그룹과 순서가 같습니다. 비교 스크립트가 동일성을 확인한 후 같은 특징을 두 모델에 적용했습니다. Top-1과 Top-5는 보류를 적용하기 전의 순위입니다.

| 지표 | 판화 6명 기존 | 판화 6명 확장 | 혼합 7명 기존 분량 | 혼합 7명 확장 |
| --- | ---: | ---: | ---: | ---: |
| 학습 수 | 55 | 123 | 63 | 131 |
| 등록 Top-1 | 13/26 (50.0%) | 19/26 (73.1%) | 16/28 (57.1%) | 19/28 (67.9%) |
| 작가별 Top-1 평균 | 45.0% | 73.8% | 58.8% | 69.6% |
| 등록 Top-5 | 25/26 | 26/26 | 25/28 | 28/28 |
| 등록 판정 중 정답 / 오답 / 보류 | 6 / 0 / 20 | 11 / 6 / 9 | 11 / 3 / 14 | 14 / 5 / 9 |
| 미등록 보류 | 6/8 | 4/8 | 5/8 | 3/8 |
| 최근접 작품 작가 일치 | 15/26 | 16/26 | 20/28 | 20/28 |

- [판화 비교](dev2-paired.json)에서 이전 오답 중 7점이 정답으로, 이전 정답 중 1점이 오답으로 바뀌었습니다. [혼합 비교](dev2-pilot-paired.json)는 각각 4점과 1점입니다.
- **미등록 오수락이 늘었습니다.** 판화 모델이 후보를 제시한 등록 작품 17점 중 6점이 오답이고 미등록 8점 중 4점에도 후보를 표시했습니다. 혼합 모델은 미등록 8점 중 5점에 후보를 표시했습니다. 자동 저작자 표기나 권리 판단에 사용하면 안 됩니다.
- 등록 작가 수가 적어 Top-5가 높게 나옵니다. 미등록 테스트는 작가 한 명뿐입니다. 같은 연작의 작품도 있어 관측치를 독립 표본으로 간주하기 어렵습니다. 과거 개발판에서 이미 보고한 테스트 세트를 재사용한 비교입니다.

## 훈련과 출처

- [기존 119점](../docs/cma-cc0.json)에 [학습 전용 CC0 목판화 68점](../docs/cma-extra.json)을 추가했습니다. 학습·검증·테스트를 새로 섞지 않았습니다. 기존 검증은 등록 22점과 미등록 8점, 테스트는 등록 26점과 미등록 8점입니다.
- [단부루 일반 등급과 대조한 Kasuga 작품 12점](../docs/DANBOORU.md)은 Commons에서 받아 혼합 실험 두 조건에 동일하게 사용했습니다. [게시물별 분할](dev2-sources.json)은 학습 8점, 검증 2점, 테스트 2점입니다. 두 조건 모두 6723545와 2669757을 맞혔습니다. 동일 캐릭터와 스캔·디지털 원본 차이만으로도 구별할 수 있어 작가 고유 화풍에 대한 증거가 약합니다.
- 기존 300차원 특징과 클래스 역빈도 가중 릿지 회귀를 유지했습니다. 밝기 조정, 좌우 반전과 크롭, 그룹 가중치 및 특성별 재조정을 검증 자료에서 비교했습니다. 판화의 작가별 검증 Top-1 평균에서 기존 방식이 79.2%로 가장 높아 그대로 채택했습니다. 선택한 질감 가중치와 정규화 강도는 판화 0.5와 0.1, 혼합 0.8과 0.1입니다. 보류 기준은 검증에서만 결정했습니다. 외부 가중치와 유료 API는 사용하지 않았습니다.

## 실행 확인

Linux x86-64 CPU, Python 3.12, Chromium 156.0.8078.79에서 측정했습니다. 각 테스트 이미지에 대해 갤러리를 메모리에 올린 뒤 디코딩부터 검색까지 한 번씩 실행했습니다. RSS는 검증 프로세스의 ONNX 실행 전 최고치이며 모델만의 메모리 사용량은 따로 측정하지 않았습니다.

| 측정값 | [판화](dev2-prints.json) | [혼합](dev2-pilot.json) |
| --- | ---: | ---: |
| 갤러리 / ONNX 크기 (바이트) | 725,988 / 191,390 | 819,280 / 204,930 |
| Python p50 / p95 | 22.7 / 29.0 ms | 22.5 / 57.3 ms |
| 최고 RSS | 51.5 MiB | 106.4 MiB |
| FP32 ONNX Top-1 변경 | 0/34 | 0/36 |
| Chromium과 Python 후보 순서·보류 일치 | [34/34](dev2-browser.json) | [36/36](dev2-pilot-browser.json) |

- Python 46개, Node 7개 테스트와 Ruff 검사를 통과했습니다. PyTorch의 기존 TorchScript ONNX 내보내기 경로에 대한 폐기 예정 경고 6건이 남습니다.
- 단일 HTML에서 320·390·768·1024·1350픽셀 너비의 화면, 비교, 잘못된 JPEG와 결과 저장을 검사했습니다. 브라우저 대조 중 외부 요청은 없었습니다.
- [ONNX Runtime Web](dev2-wasm.json)에서는 판화 1948.306과 혼합 모델의 6723545로 강제 WASM과 자동 선택을 검사했습니다. WebGPU 어댑터가 없어 두 경우 모두 WASM으로 실행됐고 최대 절대 오차는 3.1×10⁻⁷ 미만이었습니다. GPU·모바일 실기기와 갤러리 양자화 성능을 측정하지 않았습니다.

## 비교 재현

[설치](../README.md) 후 새 디렉터리에서 실행합니다. 이미 받은 PNG 폴더는 `--cache`에 지정할 수 있습니다. 기존 판화 기준 모델은 dev1 학습 산출물을 사용했고 같은 알고리즘으로 다시 만들 수 있습니다.

```bash
python scripts/cma.py data/base
python scripts/cma.py data/extended --extended
python scripts/danbooru.py data/commons
python scripts/danbooru.py data/pilot-base --cache data/commons --base data/base/manifest.json
python scripts/danbooru.py data/pilot --cache data/commons --base data/extended/manifest.json
for name in base extended pilot-base pilot
do
  lse fit data/$name/manifest.json runs/$name.gallery.json
done
python scripts/compare.py data/base/manifest.json runs/base.gallery.json data/extended/manifest.json runs/extended.gallery.json
python scripts/compare.py data/pilot-base/manifest.json runs/pilot-base.gallery.json data/pilot/manifest.json runs/pilot.gallery.json
```

다음 검증에는 서로 비슷한 주제를 그리는 복수의 현대 작가, 캐릭터가 겹치지 않는 별도 평가 세트, 더 많은 미등록 작가가 필요합니다. 미등록 오수락 상한을 정하고 별도 검증 자료에서 보류 기준을 다시 평가할 예정입니다.
