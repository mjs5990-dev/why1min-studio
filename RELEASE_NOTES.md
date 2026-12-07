## Why1Min Studio v1.2 · 설치 파일(Setup.exe)

`Why1Min_Studio_Setup.exe` 하나만 받아 설치하면 바탕화면·시작 메뉴에 **Why1Min Studio** 바로가기가 생깁니다.
Python 설치도, 압축 풀기 폴더 정리도 필요 없습니다.

### 받는 방법
1. 아래 **Assets** 의 `Why1Min_Studio_Setup.exe` 클릭
   (직접 링크: https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio_Setup.exe)
2. 받은 파일 더블클릭 → 설치 마법사 진행
   - **관리자 권한이 없어도 설치됩니다** (내 계정 폴더 `%LOCALAPPDATA%\Why1MinStudio` 에 설치)
3. 마지막 화면의 **"Why1Min Studio 바로 실행"** 체크 그대로 두고 **마침**

> "Windows의 PC 보호" 창이 뜨면 → **추가 정보** → **실행** 을 누르면 됩니다.

### v1.2 에서 고친 것
- **`Failed to extract _tcl_data\tzdata\America\Shiprock: failed to open archive file!` 오류 해결**
  - 원인: v1.1 의 `--onefile` 방식은 실행할 때마다 `%TEMP%\_MEIxxxx` 폴더에 수천 개 파일을 풀었습니다.
    보안 프로그램(Defender 등)·임시 폴더 경로 제한에 걸리면 실행 자체가 실패했습니다.
- 바뀐 점: `--onedir` 방식으로 바꾸고 설치 파일로 배포합니다.
  - 실행할 때 압축을 풀지 않으므로 위 오류가 원천적으로 사라집니다.
  - 첫 화면이 뜨는 시간이 5~20초 → **1초대**로 빨라집니다.
  - 프로그램 파일은 설치 폴더에 한 번만 기록되어 매 실행마다 임시 폴더를 쓰지 않습니다.
- 바탕화면·시작 메뉴 바로가기와 앱 아이콘 추가, **제어판 → 앱 제거** 로 깨끗하게 삭제 가능.

### 쓰는 방법 (v1.1 과 동일)
- 주제 한 줄 → 대본·이미지·음성·자막 → 1080×1920 쇼츠 MP4 자동 제작
- AI 대본: 데모(무료) / OpenAI / Gemini 선택
- 이미지: 내장 샘플 4장 / 내 PC 폴더 / OpenAI / Gemini Imagen
- 음성: Edge TTS 한국어 남녀 5종, 속도·피치 조절
- BGM·효과음·자막 크기·브랜드 문구 조절, 업로드용 제목·설명·태그 복사
- 렌더 완료 후 결과 폴더 바로 열기

### 참고
- 설정·API 키: `%APPDATA%\Why1MinStudio\config.json` (v1.1 에서 쓰던 설정이 그대로 이어집니다)
- 결과물: 기본 `내 PC\Videos\Why1Min\`
- 문제 발생 시 `%APPDATA%\Why1MinStudio\error.log` 확인
- 삭제: **설정 → 앱 → Why1Min Studio → 제거** (설정·렌더 결과물은 남습니다)
