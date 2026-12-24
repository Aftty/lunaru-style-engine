# 참고 프로젝트 분석 및 저작권 검토

## v3 반영 내역

[Lunaru 개발판 24d21af와 연결](../integration/README.md)하여 실제 작품과 프롬프트 이동을 확인했습니다. [CC0 자료](v3data.md)로 직접 학습했습니다. [외부 모델의 FP16·INT8 수정](../reports/COMPACT.md)과 [WD 태거의 출처](../reports/TAGGER.md)를 따로 기록합니다. Kaloscope 3.0-preview와 DINOv3 코드는 배포하지 않습니다. Kaloscope 2.0 변환본, CSV와 자체 모델의 출처·형식·수정 내용을 릴리스에 고지하고 Apache-2.0 전문, 원본 카드, ONNX Runtime Web 라이선스 및 고지를 포함합니다. 브라우저 실행에 사용한 추가 파일은 같은 ONNX Runtime Web 1.23.2의 WebGPU 번들과 JSEP WASM입니다. 아래 버전별 설명은 해당 버전 시점의 구현입니다.

## dev4에서 추가한 자료

[Danbooru 태그](https://danbooru.donmai.us/tags)와 [별칭](https://danbooru.donmai.us/tag_aliases)의 공개 API에서 이름, ID, 카테고리, 사용 상태, 게시물 수와 별칭 관계를 대조했습니다. [요청 기록](danbooru-sources.json)에 URL 및 응답 해시를 남겼습니다. [이용약관](https://danbooru.donmai.us/terms_of_service)의 API 호출 제한을 고려해 순차 요청했습니다. 내려받은 응답이나 게시물 이미지를 배포하지 않습니다. 개발판에는 태그 식별과 매핑에 쓰이는 필드만 포함합니다. 태그 사용이 작품의 저작권이나 학습 권리까지 주지는 않습니다.

[추가 평가 원장](tyson-eval.json)과 [데이터 검토](../DATASET.md)에 별도 출처를 기록했습니다. Kaloscope 가중치를 변경하지 않았고, LSE가 외부 클래스 순서에 Danbooru 태그와 판화 판별을 추가한 부분을 별도 모델로 내보냈습니다. 공개 서비스 적용이나 외부 재배포 시 관련 권리를 다시 확인하세요.

아래 기존 판화 실험의 참고 조사는 카드, 라이선스, 설정 파일, 추론 소스의 정적 검토입니다. 아래 링크는 확인한 리비전을 가리킵니다. 참고 모델의 체크포인트, CSV, 제3자 이미지 파일, 기존 Lunaru 소스는 LSE 코드 번들에 포함하지 않았습니다. dev3에서는 별도 연구용 추론 경로를 추가했습니다. 공개 모델 카드의 성능 수치는 재현하지 않았습니다.

## dev3에서 적용한 부분

[DraconicDragon Space의 구현](https://huggingface.co/spaces/DraconicDragon/Kaloscope-artist-style-classifier/blob/ed9487a6578696d0a913d9d193451eb613b806d0/app.py)을 검토했습니다. 모델별 `class_id,class_name` 매핑, 전체 softmax 뒤 상위 후보와 하한 선택, 태그 복사 및 JSON 저장을 참고했습니다. [전처리 설정](https://huggingface.co/spaces/DraconicDragon/Kaloscope-artist-style-classifier/blob/ed9487a6578696d0a913d9d193451eb613b806d0/lsnet/lsnet_artist.py)의 0.9 크롭 비율을 사용하되 투명도, 방향 보정과 극단적인 종횡비 처리를 명시적으로 구현했습니다. Space로 이미지나 URL을 전송하지 않습니다.

LSE는 [고정한 ONNX 변환본과 CSV](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252/v2.0)를 선택적으로 읽습니다. 카드의 Apache-2.0 표기와 연구·교육용 안내를 고려해 로컬 연구용으로 한정했습니다. 원 학습 그림에 대한 개별 허가까지 확인한 것은 아닙니다. 외부 모델의 결과는 학습에 사용하지 않았습니다. [별도 모델 릴리스](https://github.com/Aftty/lunaru-style-engine/releases/tag/kaloscope-v2.0-onnx)에 ONNX와 CSV를 파일명만 바꿔 저장하고 원본 모델 카드 2종, Apache-2.0 전문, 출처 고지와 SHA-256 목록을 첨부했습니다. 생성한 HTML에는 Safebooru에서 일치한 클래스명과 원래 출력 위치를 연결한 변환 정보, ONNX Runtime Web 1.23.2 WASM 및 [제3자 고지](../web/licenses/runtime-and-mapping.txt)가 들어갑니다. DINOv3, 외부 Python 코드 및 체크포인트는 번들에 없습니다.

## Lunaru의 연동 지점

[Aftty/lunaru · v2.0-development](https://github.com/Aftty/lunaru/tree/2d009e861cab2552ea893285a4ac29df18a4b3ce)의 README와 `public/art.mjs`, `public/prompt.mjs`, `public/studio.mjs`를 확인했습니다.

- 현재 유사 작품은 공통 태그와 후보 내 희소성에 따라 정렬합니다. 이미지 특징 기반 검색은 별도로 검증한 후 결합할 수 있습니다.
- `post`가 Danbooru의 `tag_string_artist`를 `by`로 변환합니다. `importTags`는 이 값을 가중치가 있는 작가 목록에 넣고 `artistTag`가 플랫폼별로 출력합니다. 향후 분석 결과는 별도 네임스페이스에 저장하고 원본 크레딧과 섞지 않습니다. 프롬프트로 옮길 후보는 사용자가 선택하며 모델 점수를 프롬프트 가중치로 사용하지 않습니다.
- 기존 브라우저 직접 API 호출과 등급별 저장 경계를 유지해야 합니다. 웹 이미지 읽기에는 CORS가 필요합니다. 분석 동의, 캐시 삭제, 모델 버전 분리, 메모리 한도를 통합 전에 검증합니다. 현재는 Lunaru 파일과 사이트를 수정하지 않았습니다.

## 네 가지 참조

| 대상과 확인 근거 | 기술 관찰 | 라이선스 판단 |
| --- | --- | --- |
| [DraconicDragon Space](https://huggingface.co/spaces/DraconicDragon/Kaloscope-artist-style-classifier/tree/ed9487a6578696d0a913d9d193451eb613b806d0) | `inference_pytorch.py`는 timm 입력 설정을 모델별 224 또는 448로 맞춥니다. `inference_onnx.py`는 CUDA, OpenVINO CPU, ORT CPU 경로를 둡니다. `inference_dinov3.py`는 512 입력과 별도 정규화 분류 헤드를 씁니다. | Space 카드 Apache-2.0. [v3 하위 라이선스](https://huggingface.co/spaces/DraconicDragon/Kaloscope-artist-style-classifier/blob/ed9487a6578696d0a913d9d193451eb613b806d0/v3/LICENSE.md)는 DINOv3. 전체 파일과 외부 가중치에 단일 허가를 가정할 수 없습니다. |
| [DraconicDragon/Kaloscope-onnx](https://huggingface.co/DraconicDragon/Kaloscope-onnx/tree/9943edc1c2baaa6b496e1e71be8f161cb7be8252) | LSNet 1.0, 1.1, 2.0 변환, 동적 배치, EMA 별도 제공. 단독 예제는 224 LANCZOS 강제 리사이즈, ImageNet 정규화, NCHW, softmax와 CSV 매핑을 씁니다. 448 모델에 이 기본값을 적용하면 안 됩니다. 카드도 예제의 점수 차이를 언급합니다. | 저장소 카드 Apache-2.0. 변환본이 의존하는 원 모델별 권리, 외부 코드 및 학습 그림의 이용 범위는 별도 검토 대상입니다. 1.x 원본 권리까지 확인한 것으로 취급하지 않았습니다. |
| [heathcliff01/Kaloscope2.0](https://huggingface.co/heathcliff01/Kaloscope2.0/tree/6b4a2e6edfacfe17df089df98d4f8298473ba64e) | LSNet XL의 광역 문맥과 국소 특징, RGB 448, bicubic·중앙 크롭, ImageNet 정규화, 2,048차원에서 작가 헤드로 연결 후 softmax Top-5. 카드 앞부분 39,260과 뒤쪽 공개 헤드 설명 39,261이 다릅니다. 실제 변환 시 출력 폭과 라벨 수를 대조해야 합니다. | 카드 Apache-2.0. Danbooru 기반 데이터의 개별 작가 학습 허락은 확인되지 않아 학습 자료에서 제외했습니다. dev3의 선택형 추론에서만 ONNX 변환본을 확인했습니다. |
| [heathcliff01/Kaloscope3.0-preview](https://huggingface.co/heathcliff01/Kaloscope3.0-preview/tree/5e4bfa229619b7c459ec126283827373df9de564) | DINOv3 ViT-B/16, EXIF 보정, 흰 배경, 짧은 변 512와 중앙 크롭. CLS와 패치 평균을 이은 1,536차원을 MLP로 256차원에 투영하고 L2 정규화해 검색합니다. 기본 best.pt에는 분류기가 없습니다. [추가 분류기](https://huggingface.co/heathcliff01/Kaloscope3.0-preview/blob/5e4bfa229619b7c459ec126283827373df9de564/v1-artist-classifier/README.md)는 1,536차원 입력의 L2 정규화와 √1536 배율, 44,129개 라벨을 요구합니다. | 카드 other, [DINOv3 License](https://huggingface.co/heathcliff01/Kaloscope3.0-preview/blob/5e4bfa229619b7c459ec126283827373df9de564/LICENSE.md). 추가 분류기도 같은 조건입니다. 코드와 가중치를 채택하지 않았습니다. |

## 설계와 권리의 경계

LSE는 채널별 공간 통계에서 64차원 임베딩을 학습하고, 코사인 분류기와 별도 거절 기준을 사용합니다. 참조 모델의 레이블, 수치 또는 출력을 학습에 쓰지 않습니다. 크롭에 따른 가장자리 유실을 줄이기 위해 비율 유지 여백을 택했고 학습과 변환 검증에 전처리를 공유합니다.

- [Apache-2.0 제4조](https://www.apache.org/licenses/LICENSE-2.0) 적용 자료를 재배포할 경우 라이선스 사본, 수정 파일 표시, 관련 권리 고지 유지, 해당 시 NOTICE 전달 조건을 검토해야 합니다. 모델 카드 표기만으로 원작 이미지, 상표, 인물 관련 권리가 일괄 이전되지 않습니다.
- DINOv3는 사용 및 배포 조건이 있는 별도 계약입니다. 파생물 배포 시 같은 조건과 계약 사본 제공, 관련 연구 발표 시 사용 사실 표시, 특정 용도와 역공학 관련 제한, 무역 통제, 종료 조건 등이 있습니다. 이를 MIT로 재허가할 수 있다고 가정하지 않았습니다.
- 신규 LSE 코드에 [MIT](../LICENSE)를 선택했습니다. 설치 패키지의 메타데이터와 라이선스를 확인한 직접 의존성은 PyTorch·torchvision·NumPy의 BSD 계열, Pillow의 MIT-CMU, ONNX의 Apache-2.0, ONNX Runtime 및 ONNX Runtime Web의 MIT입니다. 의존성 바이너리를 저장소에 넣지 않았습니다. 향후 앱에 런타임·WASM을 묶으면 전이 의존성과 바이너리에 포함된 별도 고지도 보존해야 합니다.
- 모델 라이선스, 학습 데이터 이용 허가, 결과 배포 권한은 서로 다른 검토 항목입니다. [CC0 원장](cma-cc0.json)에 지정한 역사 판화와 합성 검증물 범위에서 학습했습니다. 추가 일러스트와 공개 사전학습 가중치는 별도 검토해야 합니다. 본 기록의 범위는 확인한 파일과 이번 산출물입니다.
