## Why1Min Studio v1.1 · Windows 단일 실행 파일

`Why1Min_Studio.exe` 하나만 받아 더블클릭하면 바로 실행됩니다.
Python 설치, 압축 해제, 별도 ffmpeg 설치가 필요 없습니다.

### 받는 방법
1. 아래 **Assets** 의 `Why1Min_Studio.exe` 클릭 (또는 [이 직접 링크](https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio.exe))
2. 저장한 파일 더블클릭
3. **"Windows의 PC 보호"** 창이 뜨면 → **추가 정보** → **실행**

### v1.1 내용
- 주제 한 줄로 대본 → 이미지 → 음성 → 자막 → 1080×1920 쇼츠 MP4 자동 제작
- AI 대본: 데모(무료) / OpenAI / Gemini 선택
- 이미지: 내장 샘플 4장 / 내 PC 폴더 / OpenAI / Gemini Imagen
- 음성: Edge TTS 한국어 남녀 5종, 속도·피치 조절
- BGM·효과음·자막 크기·브랜드 문구 조절, 업로드용 제목·설명·태그 복사
- 렌더 완료 후 결과 폴더 바로 열기

### 참고
- 첫 실행은 5~20초 걸릴 수 있습니다(exe 압축 해제).
- 설정·API 키: `%APPDATA%\Why1MinStudio\config.json` (키는 가려서 표시)
- 결과물: 기본 `내 PC\Videos\Why1Min\`
- 문제 발생 시 `%APPDATA%\Why1MinStudio\error.log` 확인
