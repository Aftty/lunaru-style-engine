# v3 선택형 이미지 자동 태깅

[wd_tags.py](../scripts/wd_tags.py)는 Python에서 이미지별 일반 태그 및 캐릭터 후보를 출력합니다. LSE의 작가 추정과 독립적으로 작동하며 추론은 로컬 CPU에서 수행합니다.

## 사용법

저장소 루트에서 LSE의 `export` 의존성을 설치한 뒤 실행합니다. 첫 명령은 고정된 외부 모델과 CSV가 없을 때만 해당 파일을 받습니다. 두 번째 명령은 네트워크 없이 파일을 검증하고 여러 그림을 순서대로 처리합니다.

```bash
python scripts/wd_tags.py data/wd drawing.png --fetch
python scripts/wd_tags.py data/wd drawing.png another.webp --general 0.35 --character 0.85 --limit 20
```

- 카테고리별로 검토한 일반 태그 131개와 캐릭터 19개만 허용합니다. 기본 하한은 일반 0.35, 캐릭터 0.85입니다. 각 목록에 최대 20개를 표시합니다. 목록에 없거나 하한을 넘지 못한 경우 결과가 비어 있을 수 있습니다.
- 등급 및 미검토 라벨은 출력하지 않습니다. 후보 점수는 정답을 보장하지 않습니다. 자동 게시나 원본 메타데이터 변경은 수행하지 않습니다.
- [공식 ONNX 추론 예시](https://huggingface.co/spaces/SmilingWolf/wd-tagger/blob/main/app.py)의 입력 규격을 따릅니다. EXIF 보정, 흰 바탕 합성, 정사각형 여백, bicubic 축소·확대 후 BGR 0–255, float32 [1,448,448,3]입니다. 메모리 절약을 위해 긴 변이 4,096px를 넘으면 여백 추가 전에 먼저 축소합니다. 극단적인 종횡비와 작은 입력은 제한합니다.

## 출처와 조건

[SmilingWolf/wd-vit-tagger-v3 원본](https://huggingface.co/SmilingWolf/wd-vit-tagger-v3/tree/7f6b584d0bd3f55c4531f14ba3d4761b2bccdc0f)의 모델 카드는 Apache-2.0을 명시합니다. Danbooru 기반의 외부 사전학습 모델이며 원 학습 이미지 각각에 대한 허가는 확인되지 않았습니다. 이 작업은 해당 모델을 추가 학습하지 않았으며 가중치와 CSV를 릴리스에 재배포하지 않습니다. 프로젝트 MIT 라이선스는 자체 코드에만 적용됩니다.

| 파일 | 바이트 | SHA-256 |
| --- | ---: | --- |
| model.onnx | 378,536,310 | `35f23693620b668f4d53fd3c62bf65e40af739bc52c7eb0fbc49258b58d065b6` |
| selected_tags.csv | 308,468 | `298633d94d0031d2081c0893f29c82eab7f0df00b08483ba8f29d1e979441217` |

## 로컬 실행 기록

Linux x86-64, Python 3.12, ONNX Runtime 1.32.0 CPU, 연산 스레드 2개. 파일 해시를 확인하고 추론 세션을 준비하는 데 1.99초, 프로세스 최대 RSS 873.5 MiB를 기록했습니다. 기존 원장과 원본 SHA-256을 대조한 평가 이미지 세 장을 한 세션에서 한 번씩 측정했습니다. 파일 읽기부터 점수 필터링까지 포함합니다.

| 시험 이미지 | 시간 | 일반 태그 수 | 상위 세 후보 |
| --- | ---: | ---: | --- |
| [Kasuga 9944351](../docs/danbooru-commons.json) · CC BY-SA 3.0 | 623 ms | 13 | 1girl, solo, flower |
| [Tyson Tan, Kiki Paints Over the Waves](../docs/tyson-eval.json) · CC BY-SA 4.0 | 775 ms | 19 | 1girl, water, outdoors |
| [Cleveland Museum of Art 1948.306](https://clevelandart.org/art/1948.306) · CC0 | 497 ms | 10 | rain, outdoors, multiple_boys |

세 장 모두 캐릭터 후보는 비어 있었습니다. 정답 태그 원장과 비교한 정확도, 캐릭터 인식 성능, 모바일 성능은 검증하지 않았습니다. [오프라인 테스트](../tests/test_wd_tags.py)에서 전처리, 허용 목록, 해시 검증, 단색 이미지 보류를 확인했습니다.
