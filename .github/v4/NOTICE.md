# Lunaru Vision 4 · Safebooru Alpha 1

[검증 보고서](https://github.com/Aftty/lunaru-style-engine/blob/v4.0.0-alpha.1/reports/V4.md) · [소스와 학습 방법](https://github.com/Aftty/lunaru-style-engine/tree/v4.0.0-alpha.1) · [작품별 출처와 라이선스](https://github.com/Aftty/lunaru-style-engine/blob/v4.0.0-alpha.1/docs/V4-CREDITS.md)

**자동 분류는 두 작가만 지원합니다.** Safebooru의 공식 작가 태그 `kasuga_(kasuga39)`와 `tyson_tan`을 대상으로 직접 학습한 소형 모델입니다. 미술관 작품과 기존 모델 가중치를 사용하지 않았습니다. Safebooru 태그 39,984개를 검색할 수 있으며 나머지 태그를 자동 식별하지는 않습니다.

1. **Lunaru-Vision-4.zip** 하나를 내려받아 압축을 풉니다. 내장 모델로 분석하므로 별도 ONNX 선택이나 유료 API가 필요 없습니다.
2. 최신 Chromium에서 **Lunaru-Vision-4.html**을 엽니다. PC에서 직접 열기가 제한되면 압축을 푼 폴더에서 아래 명령을 실행하고 [기기 내 스튜디오](http://127.0.0.1:8765/Lunaru-Vision-4.html)를 여세요.
3. **이미지 열기**로 그림을 고릅니다. **내 작가 자료**에서는 권한을 확인한 그림만 등록하세요. 다른 그림을 열면 저장한 작가별 평균 특징과의 유사도를 볼 수 있습니다. 이 기능은 개인 기기의 비교용입니다.

```bash
python -m http.server 8765 --bind 127.0.0.1
```

## 검증 범위

등록 작가 작품 25점 중 15점을 학습에, 5점을 검증에, 5점을 테스트에 사용했습니다. 테스트에서 4점은 맞히고 1점은 보류했습니다. 다른 작가의 그림 23점은 모두 보류했습니다. 추가로 Tyson Tan의 다른 캐릭터 그림 4점에서는 1점 정답과 3점 보류였습니다. 소수 작가와 캐릭터에 치우친 연구용 결과입니다. 원작자나 저작권을 증명하는 점수로 사용할 수 없습니다. 실제 모바일 기기에서는 검증하지 않았습니다.

## 개발자 파일과 저작권

- Python은 **vision4.json** 하나로 실행합니다. **vision4.onnx**는 그래프, **safebooru.json**은 검색과 웹 빌드용 태그 목록입니다. SHA256SUMS로 파일을 검증하세요.
- 자체 코드에 MIT, 모델 가중치·참조 벡터에 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)을 적용합니다. 모델을 공유할 때 **V4-CREDITS.md**를 함께 전달하세요. 출처는 Kasuga의 Wikimedia Commons 작품(CC BY-SA 3.0)과 Copyright © Tyson Tan (钛山)의 Krita 및 공식 홈페이지 작품(CC BY-SA 4.0)입니다. 전처리, 특징 추출과 비생성 분류 학습을 수행했습니다.
- [Safebooru](https://safebooru.donmai.us/) 게시물에서 작가 태그와 작품을 대조했습니다. 개별 작품의 공개 이용허락을 따랐으며, 작가가 이 프로젝트나 AI 학습을 별도로 승인했다는 의미는 없습니다. 원본 그림은 배포하지 않습니다.
