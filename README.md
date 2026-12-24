# Lunaru Vision 4 · Style Engine

[분석기 ZIP 다운로드](https://github.com/Aftty/lunaru-style-engine/releases/download/v4.0.0-alpha.1/Lunaru-Vision-4.zip) · [전체 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/v4.0.0-alpha.1) · [검증 보고서](reports/V4.md) · [모델 카드](MODEL_CARD.md) · [데이터와 권리](DATASET.md) · [변경 이력](CHANGELOG.md) · [로드맵](ROADMAP.md)

**v4.0.0-alpha.1**은 [Safebooru](https://safebooru.donmai.us/)의 작가 태그로 일러스트를 분류하는 기기 내 분석기입니다. 독자 모델을 처음부터 학습했습니다. 미술관 작품, v3 가중치, Kaloscope, 외부 추론 API를 사용하지 않습니다.

**자동 분류 범위는 두 작가** `kasuga_(kasuga39)`와 `tyson_tan`입니다. 학습용 15점, 검증용 5점, 테스트용 5점을 확보했습니다. 다른 작가의 그림에도 두 이름 중 하나가 잘못 표시될 수 있습니다. 검색 가능한 39,984개 태그는 검색과 개인 자료 등록, 프롬프트 작성에 쓸 수 있습니다.

## 그림 분석하기

1. ZIP을 풀고 최신 Chromium에서 **Lunaru-Vision-4.html**을 엽니다. 모델과 ONNX Runtime Web이 들어 있습니다. 브라우저에서 파일을 직접 열 수 없으면 PC에서 압축을 푼 폴더로 이동해 아래 명령을 실행하고 [로컬 스튜디오](http://127.0.0.1:8765/Lunaru-Vision-4.html)를 여세요.

   ```bash
   python -m http.server 8765 --bind 127.0.0.1
   ```

2. **이미지 열기**에서 JPEG·PNG·WebP 한 장을 선택합니다. 정지 이미지, 24 MiB, 2천만 화소까지 지원합니다. 색감과 선, 명도, 대비를 확인하고 네 영역 또는 3×3 격자의 한 칸을 비교하세요.
3. **작가 후보**에는 기준을 통과한 순위만 표시합니다. 보류된 그림에도 비슷한 참고 작품이 있을 수 있습니다. **이미지 비교**는 두 작품의 특징 유사도를 계산합니다. 순위 점수와 유사도는 작가나 저작권을 입증할 수 없습니다.
4. **내 작가 자료**에 권리가 있는 그림과 작가 태그를 등록하면 이후 그림을 작가별 평균 특징과 비교합니다. 같은 파일은 비교에서 제외합니다. 추가 학습 없이 개인 비교 목록만 바뀝니다. 파일 해시, 특징, 태그, 출처·허가 기록을 브라우저에 최대 120점까지 보관합니다. 원본은 보관하지 않습니다.
5. **프롬프트**에서 측정된 시각 태그와 직접 고른 작가 태그를 최대 6명까지 조합합니다. 가중치는 사용자가 정합니다. PixAI·NovelAI용 문구를 복사하거나 [Lunaru 개발판](integration/README.md)에 전달할 수 있습니다. 저장한 초안에는 파일명, 특징, 태그, 입력 문구가 포함될 수 있습니다. 개인 비교 자료와 초안은 별도로 삭제할 수 있습니다. **결과 저장**으로 JSON을 받습니다.

브라우저에는 WebAssembly SIMD, Web Crypto, gzip DecompressionStream이 필요합니다. 저장 공간과 브라우저 설정에 따라 기록 유지가 제한될 수 있습니다. 링크를 누르면 해당 사이트로 이동합니다.

## Python에서 실행하기

`v4.0-development` 브랜치의 저장소 루트에서 실행합니다. Linux x86-64 CPU 기준으로 확인했습니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m pip install -c requirements-tested.txt -e '.[test,export,transfer]'
python -m pytest -q
```

[vision4.json](https://github.com/Aftty/lunaru-style-engine/releases/download/v4.0.0-alpha.1/vision4.json)을 `data/`에 넣습니다. ONNX와 라벨, 출처, 판정 기준을 한 파일에 담았습니다. 배포 파일은 릴리스의 SHA256SUMS와 대조하세요. 입력 파일명은 실제 경로로 바꾸세요.

```bash
lse v4 data/vision4.json illustration.png
python scripts/local_api.py data/vision4.json --port 8765
# 다른 터미널에서 실행
curl --data-binary @illustration.png -H 'Content-Type: image/png' http://127.0.0.1:8765/v4/analyze
```

API는 127.0.0.1에서만 열립니다. 브라우저 Origin을 거절하며 이미지 본문을 받습니다. 스튜디오와 독립적으로 실행합니다. 같은 포트에서 두 서버를 동시에 실행할 수 없습니다.

## 학습과 오프라인 스튜디오 재현

[작품 원장](docs/v4data.json)에 기록한 공개 출처에서 원본을 받고 SHA-256을 확인합니다. 원본이 변경되거나 사라지면 중단합니다. 기존 원본을 사용할 때는 첫 명령에 `--cache 경로`를 붙이세요. 새 출력 경로를 사용합니다.

```bash
python scripts/v4data.py data/vision4
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
python scripts/v4.py train data/vision4/manifest.json runs/v4 --epochs 40
python scripts/check_v4.py runs/v4/vision4.json data/vision4/manifest.json > runs/v4/eval.json
python scripts/v4_folds.py data/vision4/manifest.json
```

릴리스의 [safebooru.json](https://github.com/Aftty/lunaru-style-engine/releases/download/v4.0.0-alpha.1/safebooru.json)을 `data/`에 넣고 Node.js와 Chromium을 설치한 환경에서 실행합니다. 웹 테스트의 기본 실행 경로는 `/usr/bin/chromium`입니다. 다른 경로는 환경변수 `CHROMIUM`으로 지정할 수 있습니다.

```bash
npm --prefix web ci --ignore-scripts
python scripts/studio_v4.py runs/v4/vision4.json data/safebooru.json runs/v4/Lunaru-Vision-4.html
node web/v4.test.mjs runs/v4/Lunaru-Vision-4.html data/vision4 runs/v4/eval.json
```

## 이용 조건

자체 소스는 [MIT](LICENSE), 가중치와 참조 벡터는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)입니다. 모델을 배포할 때 [작품별 저작자·변경·이용 조건](docs/V4-CREDITS.md)을 함께 전달하세요. 훈련 이미지는 포함하지 않습니다. 공개 라이선스와 작가 태그를 따로 확인했습니다. 작가의 프로젝트 지지나 개별 AI 학습 동의를 뜻하지 않습니다.

[이전 v3 사용법](https://github.com/Aftty/lunaru-style-engine/tree/v3.0.0-alpha.1) · [참고 프로젝트 및 라이선스 검토](docs/REFERENCES.md)
