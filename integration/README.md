# Lunaru 개발판과 연결

Lunaru의 [v2.0-development 검증 커밋](https://github.com/Aftty/lunaru/commit/24d21afe3505df2354ca572c5d22afd0f9a66bd6)에서 기존 분석기와 V3를 함께 사용할 수 있습니다. 이 도구는 별도 로컬 복사본의 `public/app.mjs`를 수정하고 `public/lse/v3.html` 및 `public/lse/bridge.mjs`를 추가합니다. Git 전송이나 배포는 하지 않습니다.

## 설치

LSE 저장소 루트에서 실행하세요. 서버와 같은 출처에서 실행되는 HTML이므로 직접 빌드했거나 릴리스 해시를 확인한 파일만 설치하세요. 릴리스 파일을 사용할 때는 `--sha256` 뒤에 해당 HTML의 SHA-256 값을 전달할 수 있습니다.

```bash
git -C ../lunaru worktree add --detach ../lunaru-v3-local 24d21afe3505df2354ca572c5d22afd0f9a66bd6
python scripts/install_lunaru.py ../lunaru-v3-local runs/v3/Lunaru-Vision-3.html
```

대상 앱 파일의 SHA-256이 검증한 버전과 다르거나 설치 경로에 같은 이름의 파일이 있으면 중단합니다. 새 빌드는 깨끗한 새 복사본에 설치하세요. Lunaru 자체 개발 서버를 실행해 같은 HTTP 출처에서 확인합니다. 단일 HTML의 크기가 호스팅 제공자의 정적 파일 제한을 넘는 경우 배포를 위해 자산 분리가 필요합니다. 서비스 워커의 기존 캐시 목록에 V3는 자동 추가되지 않습니다.

- 기존 **그림체** 메뉴에서 **V3**를 선택하면 새 분석기를 엽니다.
- 작품 상세의 **이 그림으로 V3 분석**은 현재 표시한 동일 출처 이미지를 가져옵니다. 파일 종류는 JPEG, PNG, WebP이고 최대 24 MiB입니다. 다른 출처의 이미지는 자동으로 전달하지 않습니다. 분석기에서 직접 파일을 선택할 수 있습니다.
- **프롬프트 → Lunaru로 보내기**를 누르고 확인하면 선택한 플랫폼의 초안을 교체합니다. 취소하면 기존 초안을 유지합니다. 포맷, 태그, 가중치, 본문과 네거티브 문구를 검사하며 원작자 표기는 바꾸지 않습니다.
- 부모와 자식은 출처와 메시지를 보낸 창을 함께 확인합니다. `lse:ready`로 준비를 알린 뒤 `lse:image`의 File을 전달하며, 사용자 동작으로 `lse:prompt` 초안만 반환합니다.

## 오프라인 검사

다음 명령은 새 임시 복사본에서 동작합니다. 첫 명령에서 지정하는 원본 Lunaru의 `public/app.mjs`는 설치 전 상태여야 합니다. HTTP 요청은 Playwright가 로컬 파일로 처리합니다.

```bash
npm --prefix web ci --ignore-scripts
node integration/check.mjs ../lunaru
node integration/check.mjs ../lunaru runs/v3/Lunaru-Vision-3.html
```

Chromium에서 테스트용 프레임의 메시지 거부·승인과 실제 V3 개발 HTML의 작품 전달을 확인했습니다. 화면 너비 390px에서 NovelAI, 1200px에서 PixAI를 선택하고 작가 태그와 추가 태그, 네거티브 문구가 Lunaru 편집기에 반영되는지 대조했습니다. 실제 모바일 기기 및 배포 환경은 검증하지 않았습니다.
