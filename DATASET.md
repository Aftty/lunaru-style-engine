# 데이터 준비와 권리 확인

## 클리블랜드 미술관 목판화 119장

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

JSON 최상위 객체는 `domain`과 `images` 배열로 구성합니다. 배열 원소는 CSV와 같은 키를 갖습니다. 스크립트는 필수 필드와 명시적 승인, 파일 일치 여부를 검사합니다. 승인자의 법적 권한, 증빙의 진위, 계약이 허용하는 배포 범위는 사람이 확인해야 합니다.

## 분할과 누수 방지

- SHA-256이 같은 파일은 한 번만 사용합니다. 서로 다른 라벨이 한 그룹에 연결되면 검수를 중단합니다.
- 256비트 수평 차분 해시와 12×12 RGB 축소본을 원본 및 좌우 반전 방향으로 비교합니다. 평균 절대 색차가 3 이하이거나, 해밍 거리가 12 이하이면서 색차가 18 이하이면 한 그룹으로 합칩니다. 유사본은 같은 분할에 남깁니다. 수동 그룹과 중복 관계를 전이적으로 병합합니다.
- 등록 작가가 두 명 이상이어야 합니다. 각 작가에 독립 그룹이 최소 세 개 필요합니다. 시드 101로 그룹을 섞고 약 20%씩 검증·테스트에 할당합니다. 나머지를 학습에 사용합니다. 그룹 크기에 따라 이미지 수 비율이 달라집니다. 역빈도 가중치는 학습 행만으로 계산합니다.
- 미등록 검증·테스트 라벨은 각각 최소 하나 필요합니다. 검증용 라벨로 임계값을 정하고 테스트용은 최종 평가에만 사용합니다. INT8 보정에는 학습 분할만 사용합니다.
- 학습 시 원장과 분할의 해시를 체크포인트에 기록합니다. 평가·변환 시 다시 대조하고 각 이미지 디코딩 전 파일 해시도 검사합니다.
- 현재 유사도 검수는 전체 쌍을 비교하므로 O(N²)입니다. 크롭, 워터마크, 회전, 큰 색상 변화는 자동 검사에서 누락될 수 있습니다. 실제 대규모 자료는 그룹 수동 검토, 작가 별칭 검수, 근접 탐색 인덱스와 별도 누수 감사를 거쳐야 합니다.
