# Kaloscope 2.0 가중치 경량화 실험

v3에서 선택적으로 사용하는 Danbooru 작가 분류기의 가중치 저장 형식을 비교했습니다. [기초 모델](https://huggingface.co/heathcliff01/Kaloscope2.0/tree/6b4a2e6edfacfe17df089df98d4f8298473ba64e) 및 [ONNX 변환본](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0)의 Apache-2.0 표기, 연구·교육용 안내와 [기존 고지](../docs/REFERENCES.md)를 따릅니다. LSE가 아래와 같이 가중치 표현과 그래프를 수정했습니다. 공개 클래스 순서와 매핑 CSV는 유지했습니다. LSE 자체 비전 모델 성능은 별도로 봐야 합니다.

## 방식

- FP32 원본에서 행렬과 고차원 가중치 중 4,096바이트 이상인 텐서만 변환합니다.
- FP16은 반정밀도 저장 후 Cast, INT8은 0번 축별 대칭 양자화 후 DequantizeLinear를 사용합니다. 입출력과 활성값은 FP32입니다. 추론 환경에 따라 초기화 중 가중치가 풀릴 수 있으므로 파일 용량과 추론 메모리는 따로 측정했습니다.
- SHA-256을 대조한 파일만 로드합니다. 다른 파일의 확장자나 이름을 바꾸면 해시 불일치로 중단됩니다.

## 실측

Linux x86-64 가상 머신의 AMD EPYC 9V45, ONNX Runtime 1.32.0 CPUExecutionProvider, 연산 스레드 2개로 형식별 별도 프로세스를 실행했습니다. 준비 시간에는 가중치·CSV 검증과 태그 처리기 생성이 포함됩니다. 첫 작품으로 한 번 예열한 다음 총 63점에 대해 각각 한 번씩 파일 읽기, 특징 계산, 중앙부와 전체 그림 추론, 태그 통합, 판화 보류 검사를 측정했습니다. 최대 RSS는 검증 프로세스 전체의 최고 상주 메모리입니다. 공유 환경에서의 단일 측정이며 GPU·모바일 실기 지연 시간은 확인하지 못했습니다.

| 가중치 | 바이트 | 용량 절감 | 준비 시간 | 중앙값 | p95 | 최대 RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [FP32](v3-fp32.json) | 733,886,867 | 기준 | 4.14초 | 512 ms | 641 ms | 1,552 MiB |
| [FP16](v3-fp16.json) | 368,215,760 | 49.8% | 2.22초 | 575 ms | 667 ms | 1,406 MiB |
| [INT8](v3-int8.json) | 186,225,747 | 74.6% | 0.64초 | 690 ms | 1,090 ms | 927 MiB |

같은 입력에서 FP16은 원본에 가깝고 INT8은 파일과 최대 RSS가 가장 작았습니다. 두 변환본 모두 이 CPU의 반복 추론은 느려졌습니다.

## 결과와 해석

[기존 검증 자료](DEV4.md)와 동일한 Kasuga 12점, Tyson Tan 17점, 각 작가가 분류기에 없는 CC0 판화 34점을 사용했습니다. 원본 파일 일치 기능을 거치지 않았습니다. 기초 모델의 학습 자료와 중복될 수 있으며, 작가 두 명의 정확도로 새 작가나 작품 전체를 대표할 수 없습니다.

- 세 형식 모두 작가 2명 29점에서 하한 적용 전 Top-1은 27/29, Top-5는 28/29입니다. 하한 0.05와 판화 판별기 적용 후 1순위 정답·오답·보류는 FP32와 FP16 각 26·1·2점, INT8 25·1·3점입니다. 34점의 판화 오추천은 세 형식 모두 1점입니다.
- 전체 63점에서 FP32 대비 1위가 바뀐 사례는 FP16 0점, INT8 9점입니다. Top-5의 태그 집합이 달라진 사례는 각 2점과 55점입니다. 실제 표시 결정(표시 태그 1위 또는 보류)이 바뀐 사례는 각 0점과 1점입니다. 점수 순위에 민감하면 FP32나 FP16을 권장합니다.
- 추가로 전체와 중앙부 각각의 1위 태그가 일치해야 표시하는 대안도 평가했습니다. 판화 오추천은 세 형식 모두 0/34였으나 정답 표시 수도 FP32·FP16 25/29, INT8 21/29로 떨어졌습니다. 이 비교는 탐색적 실험이며 테스트 작품에 맞춰 모델이나 하한을 조절하지 않았습니다.

## 재현 절차

Python 3.12.14, NumPy 2.3.5, ONNX 1.24.0, protobuf 7.37.1에서 두 변환본을 다시 생성해 각각 최초 산출물과 바이트가 같은지 확인했습니다. [자료 준비](DEV4.md) 후 아래 명령은 비어 있는 출력 경로를 사용합니다. 각 모델 폴더에 해당 파일을 `kaloscope.onnx`로 두고 같은 원본 `mapping.csv`를 사용합니다.

```bash
python scripts/check_dan.py data/danbooru.json data/kaloscope data/commons data/extended/manifest.json data/tyson > runs/fp32.json
for kind in fp16 int8; do
  mkdir -p "runs/$kind"
  cp data/kaloscope/mapping.csv "runs/$kind/"
  python scripts/compact.py data/kaloscope/kaloscope.onnx "runs/$kind/kaloscope.onnx" "$kind"
  python scripts/check_dan.py data/danbooru.json "runs/$kind" data/commons data/extended/manifest.json data/tyson --baseline runs/fp32.json > "runs/$kind.json"
done
```
