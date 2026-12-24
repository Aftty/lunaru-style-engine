# 단부루 연결 자료의 저작권 검토

2026-12-24 UTC에 단부루의 일반 등급 게시물 중 [작품별 원장](danbooru-commons.json)에 있는 Kasuga의 PNG 12점을 검토했습니다. 원본 파일은 Wikimedia Commons에서 받았습니다. [수집 및 분할 기록](../reports/dev2-sources.json)에 게시물 ID를 남겼습니다.

## 허가의 근거와 한계

- [Danbooru 이용약관](https://danbooru.donmai.us/terms_of_service)의 User-Generated Content 조항에서 업로더가 이용권을 주는 대상은 Danbooru입니다. 제삼자의 학습 권한은 이 조항이나 게시물의 등급·태그만으로 판단할 수 없습니다.
- 작품마다 게시물의 `source`와 Wikimedia Commons 파일 설명의 제목, Own work, Kasuga 저작자 표시와 라이선스 선택지를 확인했습니다. 여러 라이선스 중 공통으로 명시된 [CC BY-SA 3.0 Unported](https://creativecommons.org/licenses/by-sa/3.0/legalcode.en)의 복제·변형 허락에 근거해 로컬 비생성 분류 및 평가에 사용했습니다. 저작자가 이 프로젝트에 AI 학습을 별도 허락했다는 기록은 없습니다.
- [Creative Commons의 AI 학습 해설](https://creativecommons.org/2023/08/18/understanding-cc-licenses-and-generative-ai/)에 따라 라이선스에 의존하면 조건을 준수해야 합니다. 저작권 외의 상표·인격권·개인정보 권리, 모든 국가에서의 적법성 및 학습 가중치의 2차적 저작물 해당 여부까지 보장할 수 없습니다.
- PNG를 공유할 때는 저작자, 제목, 원출처, 파일 변경 이력과 라이선스 링크 및 기존 고지를 유지합니다. 개작물을 배포한다면 변경 내용을 표시하고 동일조건변경허락 요건을 따릅니다. 프로젝트 MIT는 코드에 적용됩니다. 혼합 모델과 미리보기는 Git에 올리지 않습니다. 모델 외부 배포 전에는 귀속 표시 및 동일조건 적용 범위를 다시 검토하세요.
- [Pepper&Carrot 라이선스 페이지](https://www.peppercarrot.com/en/license/index.html)에 [AI 파생 이용 금지](https://www.davidrevoy.com/article1178/license-update-ai-derivation-prohibited-on-all-my-art-lore-stories-and-comics)가 표시된 자료를 제외했습니다. 제출자와 원작자가 불명확한 파일, 출처가 없는 파일, 별도 조건인 게시물 175687도 제외했습니다.

## 파일 검증

1. 원장에 게시물 번호, 일반 등급 `g`, 원작자, 제목, Commons 파일 설명 페이지와 검토한 문서 판본(`oldid`), 파일 URL, 저작권 근거를 기록했습니다.
2. 단부루 원본 경로의 파일 식별자(MD5)와 받은 파일의 식별자가 일치하는지 확인했습니다. 204634와 8103738은 원작자가 업로드한 과거 판본을 사용합니다. 다른 판본을 임의로 대입하지 않습니다.
3. 이후 재구성은 고정한 원장과 파일별 SHA-256을 확인합니다. MD5는 게시물 대조에만 사용합니다. 원장이나 파일이 달라지면 중단합니다. 도구는 새 작품의 권리를 자동 승인하지 않습니다. 원출처의 권리·삭제 상태 재확인은 별도 검토가 필요합니다.
4. 로컬 학습에서 흰 배경 합성, 축소와 특징 추출을 수행합니다. 원본 PNG는 보존합니다. 중복 및 좌우 반전 검사에 걸린 파일은 없었습니다. 전부 Wikipe-tan을 그린 작품이라 주제·캐릭터가 작가와 겹칩니다. 캐릭터를 바꾼 일반화 성능과 유사한 현대 작가를 구별하는 능력은 미검증입니다.

## 재현

저장소 루트에서 [설치](../README.md) 후 실행합니다. 첫 명령은 확인된 Commons 원본과 저작자 기록만 받습니다. 단부루 계정이나 외부 추론 API를 사용하지 않습니다.

```bash
python scripts/danbooru.py data/commons
python scripts/cma.py data/extended --extended
python scripts/danbooru.py data/pilot --cache data/commons --base data/extended/manifest.json
lse fit data/pilot/manifest.json runs/pilot.gallery.json
lse score data/pilot/manifest.json runs/pilot.gallery.json
lse match runs/pilot.gallery.json data/pilot/6723545.png
```

캐시에는 게시물 ID로 파일명을 붙인 PNG가 필요합니다. 이미 받은 파일을 쓸 때는 첫 명령을 생략하고 `--cache`에 해당 디렉터리를 지정하세요. `--base` 없이 받은 자료로는 한 작가만 있어 단독 분류기를 만들 수 없습니다. `--base`를 주면 검토한 미술관 원장과 결합해 일곱 번째 라벨로 학습할 수 있습니다. 판화만 사용한 결과와 별도로 [검증 보고서](../reports/DEV2.md)에 기록했습니다.
