## Why1Min Studio v1.3 · PyInstaller 제거 (공식 파이썬 내장)

학교 PC 에서 나던 **`Failed to extract script from archive!`** 오류를 없애기 위해,
v1.3 은 프로그램을 묶는 방식을 통째로 바꿨습니다.

**이제 PyInstaller 를 쓰지 않습니다.**
프로그램 안에는 파이썬 재단(python.org)이 배포하는 **공식 Python 3.12 (64-bit embeddable)** 이
들어 있고, 실행은 그 안의 `python.exe` / `pythonw.exe` 가 직접 `app.py` 를 읽어서 합니다.

- **아카이브를 여는 과정이 아예 없습니다** → `Failed to extract ... from archive!` 가 구조적으로 날 수 없습니다.
- **실행 파일이 공식 서명 바이너리입니다** → 백신이 "서명 없는 PyInstaller exe" 로 막던 문제가 크게 줄어듭니다.
  (`python.exe` 는 Python Software Foundation 서명)
- **tkinter·tcl도 정식 파일 그대로** 들어 있어, 임시 폴더에 풀었다 지웠다 하지 않습니다.

### 받는 방법
1. 아래 **Assets** 의 `Why1Min_Studio_Setup.exe` 클릭
   (직접 링크: https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio_Setup.exe)
2. 받은 파일 더블클릭 → 설치 마법사 진행
   - **관리자 권한 없이 설치됩니다** (`%LOCALAPPDATA%\Why1MinStudio`)
   - v1.2 가 설치되어 있으면 그 위에 그대로 덮어 업그레이드됩니다(설정·API 키 유지).
3. 마지막 화면의 **"Why1Min Studio 바로 실행"** 체크 그대로 두고 **마침**

> "Windows의 PC 보호" 창이 뜨면 → **추가 정보** → **실행**

### 설치 폴더 구조 (v1.3)
```
%LOCALAPPDATA%\Why1MinStudio\
  python\        ← 공식 Python 3.12 + 설치된 패키지 + tkinter
  app\           ← app.py · gui.py · why1min\ · assets\ · tools\ffmpeg.exe
  사용설명서.md
  제거: 설정 → 앱 → Why1Min Studio → 제거
```

### 쓰는 방법 (v1.2 와 동일)
- 주제 한 줄 → 대본·이미지·음성·자막 → 1080×1920 쇼츠 MP4 자동 제작
- AI 대본: 데모(무료) / OpenAI / Gemini 선택
- 이미지: 내장 샘플 4장 / 내 PC 폴더 / OpenAI / Gemini Imagen
- 음성: Edge TTS 한국어 남녀 5종, 속도·피치 조절
- BGM·효과음·자막 크기·브랜드 문구 조절, 업로드용 제목·설명·태그 복사
- 렌더 완료 후 결과 폴더 바로 열기

### 참고
- 설정·API 키: `%APPDATA%\Why1MinStudio\config.json`
- 결과물: 기본 `내 PC\Videos\Why1Min\`
- 문제 발생 시 `%APPDATA%\Why1MinStudio\error.log` 확인
- 64비트 Windows 전용입니다.
