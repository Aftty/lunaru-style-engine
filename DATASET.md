# 데이터 준비와 권리 확인

## 3.0.0-alpha.1

[CC0 원장](docs/v3data.json)과 [분할·중복·권리 검토](docs/v3data.md)에 신규 작가 58명과 1,130점을 기록했습니다. 50명의 581점만 CNN과 분류기에 학습합니다. 미등록 검증과 테스트 작가는 각각 다른 4명입니다. 기존 CC0 판화 187점 중 학습용 123점의 특징만 별도 보류 자료로 붙였습니다. 두 원장의 작가·그룹·해시 중복과 학습 비교 자료의 근접 중복을 검사합니다. 판화 187점의 최초 오탐 분석을 거친 설계로, 이후 같은 원장으로 평가한 수치는 탐색적입니다.

이번 자체 모델 학습에 Danbooru 게시물과 외부 모델 출력은 사용하지 않았습니다. 현대 작가 2명의 일러스트 29점은 아래 명시한 조건에 따라 평가에만 사용했습니다. 브라우저에 넣은 작가 태그, 별칭, 작품 ID 및 해시는 개별 일러스트의 학습 허락을 의미하지 않습니다.

## 2.0.0.dev4 Danbooru

[공식 API 요청 목록과 SHA-256](docs/danbooru-sources.json)은 작가 태그와 별칭 메타데이터만 수집합니다. 작품별 사용 권리는 별도로 확인합니다. 아래 명령은 허가 원장에 적힌 라벨이 활성 별칭이면 공식 태그로 바꾼 다음, 동일 작가의 분할과 권한을 검증합니다. 원본 CSV는 보존됩니다.

```bash
python scripts/prepare.py private/batch/approved.csv --danbooru-tags data/danbooru.json
```

판화 판별기에는 미술관의 CC0 학습 분할 123점만 사용했습니다. [Kasuga 12점](docs/DANBOORU.md) 중 기존 학습·검증 분할 10점으로 화면 구성 방식을 탐색했고 12점 전체를 회귀 평가했습니다. [Tyson Tan의 작품 17점](docs/tyson-eval.json)은 추가 평가에만 사용했습니다. Copyright © Tyson Tan (钛山). [Krita 마스코트](https://krita.org/en/about/mascot/#kikis-licenses) 11점과 원장에 기록한 [작가 홈페이지](https://tysontan.com/)의 다른 디자인 6점에 적용된 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)을 확인했습니다. 로컬 평가 과정에서 RGB 변환과 크기 조절·여백 추가를 수행했습니다. 별도 AI 학습 동의를 받은 것으로 간주하지 않습니다. 그림 원본이나 변환본을 배포하지 않습니다.

## 2.0.0.dev3 작가 태그 기준

신규 일러스트 원장은 [Safebooru](https://safebooru.donmai.us/tags?search%5Bcategory%5D=1&search%5Border%5D=count) 작가 태그의 철자·괄호·밑줄을 그대로 `label`에 기록합니다. 아래 명령은 검토된 CSV의 모든 라벨을 작가 태그 목록과 대조합니다. 일치하지 않으면 원장을 생성하지 않습니다. 통과하면 각 행에 `tag_id`, 최상위 `artist_tags`에 출처와 확인일을 기록합니다.

```bash
python scripts/prepare.py private/batch/approved.csv --safebooru-tags data/safe.json
```

등록된 작가 태그나 일반 등급 표시만으로 이미지의 학습 권리를 인정하지 않습니다. `training_allowed`, 라이선스 증빙 및 이미지 해시 검사는 그대로 수행합니다. 이번 작업은 새 이미지 학습 없이 [검토한 12점](docs/DANBOORU.md)을 Safebooru에서 다시 대조하고, 외부 사전학습 모델의 별도 추론을 검사했습니다. 이전 판화 원장의 작가 표기와 권리 기록은 유지합니다. 태그 ID·작가 프로필 ID·모델 클래스 ID의 차이는 [검증 보고서](reports/DEV3.md)에 정리했습니다.

## 2.0.0.dev2 추가 자료

- [판화 68점](docs/cma-extra.json)은 아래 미술관 기준을 통과한 학습 전용 보충 자료입니다. 히로시게 15점, 하루노부 2점, 슌쇼 4점, 호쿠사이 12점, 우타마로 35점입니다. 연작명과 기존 검증·테스트 목록을 대조해 도카이도 53차, 에도 명소 백경, 주신구라 등 해당 평가 연작의 후보를 제외했습니다. 기존 자료와 함께 중복 검사를 수행했습니다.
- [Kasuga 작품 12점](docs/DANBOORU.md)은 CC BY-SA 3.0으로 공개한 Commons 원본입니다. 단부루 게시물과 파일 단위로 대조한 [권리 기록](docs/danbooru-commons.json)을 참조하세요. 판화 전용 HTML과 별도로 실험했습니다.

## 클리블랜드 미술관 기본 목판화 119장

[The Cleveland Museum of Art Open Access](https://www.clevelandart.org/open-access)는 CC0로 지정한 이미지와 데이터의 허가 없는 재사용 및 응용을 허용합니다. [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)의 권리 포기 및 보충적 허가 범위에서 학습과 평가에 사용했습니다. 상표 사용 권리와 미술관의 보증을 의미하지 않습니다.

[공개 원장](docs/cma-cc0.json)은 작품별 소장 번호, 객체·작가 ID, 출처 URL, 라이선스 근거, 이미지 SHA-256 및 분할 그룹을 기록합니다. [미술관 API](https://openaccess-api.clevelandart.org/api/artworks/)에서 `share_license_status=CC0`, 별도 copyright 필드 비어 있음, 제작자 한 명, 역할 artist, 한정 수식 없음, 작가 사망연도 1900년 이전, 목판 기법 Print를 확인했습니다. 부분 도판 번호를 제외하고 같은 도안으로 확인한 1985.318을 제외했습니다. 주요 연작은 같은 그룹으로 묶었습니다. 완전한 도상학적 중복 검수를 보장하지 않습니다.

| 구분 | 작가와 작품 수 |
| --- | --- |
| 등록 | Katsushika Hokusai 18, Katsukawa Shunshō 18, Kitagawa Utamaro 18, Suzuki Harunobu 18, Torii Kiyonaga 14, Utagawa Hiroshige 17 |
| 미등록 검증 | Utagawa Kunisada 8 |
| 미등록 테스트 | Utagawa Kuniyoshi 8 |

재구성은 [README](README.md)의 `scripts/cma.py`를 사용합니다. 이미지가 변경되면 자동 승인을 중지합니다. 원장에 고정한 파일을 내려받을 수 없으면 권리와 버전을 다시 검토합니다. 작품 원본은 Git에 포함하지 않습니다. 작가별 주제, 서명, 스캔과 종이색, 화면비, 시대 편향이 남습니다.

## 합성 자료

`scripts/fixture.py`에서 외부 자산 없이 Pillow의 기하 도형과 시드 83으로 생성합니다. 도형 생성 코드와 그 출력에 대해 프로젝트가 보유하는 권리는 [MIT](LICENSE) 조건으로 제공합니다. 원저작물, 작가명, 사진, 폰트, Danbooru 이미지, 참고 모델의 클래스 목록을 사용하지 않았습니다.

| 역할 | 종류 | 수 |
| --- | --- | ---: |
| 등록 | bars, checks, dots, rings, slashes, tiles | 종류별 30장 |
| 미등록 검증 | triangles | 15장 |
| 미등록 테스트 | waves | 15장 |

이 자료는 학습 경로와 분류·거절 동작을 시험합니다. 일러스트나 작가별 화풍을 대표하지 않습니다. 생성기는 `domain=synthetic`을 기록합니다.

## 실데이터 반입

1. 저작자 또는 허락 권한자, 원본 URL과 취득일, 라이선스 버전, 학습·평가 및 결과 모델 배포 가능 범위를 확인합니다. 증빙 문서는 로컬로 보관합니다. 웹 공개만으로 승인하지 않습니다. 동의 철회와 삭제 요청을 추적할 수 있게 원본 식별자를 유지합니다.
2. 파일별 SHA-256과 검토 기록을 `private/batch/approved.csv`에 UTF-8로 기록합니다. `sha256sum`으로 파일의 해시를 확인합니다. 열은 아래 순서를 권장합니다.
3. `python scripts/prepare.py private/batch/approved.csv`를 실행합니다. 같은 디렉터리에 `manifest.json` 및 중복 제거 후 분할별 SHA-256 목록인 `splits.json`을 생성합니다. 원본 파일은 이동하지 않습니다. 새 배치마다 빈 출력 위치를 사용합니다.
4. `lse audit private/batch/manifest.json`으로 수량을 점검합니다. 갤러리는 `lse fit private/batch/manifest.json runs/art.gallery.json`, CNN은 `lse train private/batch/manifest.json runs/art.pt`로 학습합니다. 학습 허가와 별개로 미리보기와 예시 배포 권한을 확인하세요. 전이학습은 [모델 카드](MODEL_CARD.md)를 참고하세요.

```csv
file,label,group,source,license,evidence,sha256,role,training_allowed
```

| 열 | 필수 내용 |
| --- | --- |
| file | CSV 아래에 있는 상대 경로. 외부를 가리키는 심볼릭 링크 금지 |
| label | 정규화한 고유 작가 ID. 별칭은 사전에 통합 |
| group | 원작별 전역 고유 ID. 잘라낸 버전, 변형, 시리즈의 유사 컷은 한 그룹으로 지정 |
| source, license | 출처와 구체적 이용 조건 또는 계약 식별자 |
| evidence | 보관된 승인 증빙 참조값. 개인정보와 계약 원문은 저장소 밖에 보관 |
| sha256 | 승인 당시 파일의 소문자 SHA-256 |
| role | `known`, `unknown_val`, `unknown_test` 중 하나. 한 작가에 한 역할만 허용 |
| training_allowed | 검토자가 승인한 경우에만 CSV에서 `true`, JSON에서 불리언 true |

선택 열 `train_only`는 등록 작가의 추가 학습 작품에만 `true`를 지정할 수 있습니다. 기존 분할을 먼저 만들고 학습 데이터 끝에 추가합니다. 검증·테스트 그룹과 겹치거나 기존 두 그룹을 잇는 자료는 거부합니다. 신규 작가를 추가할 때는 JSON 최상위의 선택 배열 `split_order`에 기존 작가 순서와 새 작가를 이어 적으면 기존 작가의 시드 순서를 유지할 수 있습니다. 각 등록 라벨을 한 번씩 포함해야 합니다.

JSON 최상위 객체는 `domain`과 `images` 배열로 구성합니다. 배열 원소는 CSV와 같은 키를 갖습니다. 스크립트는 필수 필드와 명시적 승인, 파일 일치 여부를 검사합니다. 승인자의 법적 권한, 증빙의 진위, 계약이 허용하는 배포 범위는 사람이 확인해야 합니다.

## 분할과 누수 방지

- SHA-256이 같은 파일은 한 번만 사용합니다. 서로 다른 라벨이 한 그룹에 연결되면 검수를 중단합니다.
- 256비트 수평 차분 해시와 12×12 RGB 축소본을 원본 및 좌우 반전 방향으로 비교합니다. 평균 절대 색차가 3 이하이거나, 해밍 거리가 12 이하이면서 색차가 18 이하이면 한 그룹으로 합칩니다. 유사본은 같은 분할에 남깁니다. 수동 그룹과 중복 관계를 전이적으로 병합합니다.
- 등록 작가가 두 명 이상이어야 합니다. 각 작가에 독립 그룹이 최소 세 개 필요합니다. 시드 101로 그룹을 섞고 약 20%씩 검증·테스트에 할당합니다. 나머지를 학습에 사용합니다. 그룹 크기에 따라 이미지 수 비율이 달라집니다. 역빈도 가중치는 학습 행만으로 계산합니다.
- 미등록 검증·테스트 라벨은 각각 최소 하나 필요합니다. 검증용 라벨로 임계값을 정하고 테스트용은 최종 평가에만 사용합니다. INT8 보정에는 학습 분할만 사용합니다.
- 학습 시 원장과 분할의 해시를 체크포인트에 기록합니다. 평가·변환 시 다시 대조하고 각 이미지 디코딩 전 파일 해시도 검사합니다.
- 현재 유사도 검수는 전체 쌍을 비교하므로 O(N²)입니다. 크롭, 워터마크, 회전, 큰 색상 변화는 자동 검사에서 누락될 수 있습니다. 실제 대규모 자료는 그룹 수동 검토, 작가 별칭 검수, 근접 탐색 인덱스와 별도 누수 감사를 거쳐야 합니다.
