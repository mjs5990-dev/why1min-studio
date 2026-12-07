## Why1Min Studio v1.3.1 · Gemini 모델 패치

v1.3.0 을 새 Gemini API 키(무료 등급)로 실행하면 대본을 쓰는 단계에서 아래 오류가 났습니다.

```
Gemini 모델을 찾지 못했습니다(404): This model models/gemini-2.5-flash is no longer
available to new users. Please update your code to use models/gemini-3.5-flash-lite ...
```

Google 이 새 사용자에게 `gemini-2.5-flash` 를 더 이상 열어 주지 않아서 생긴 일입니다.
v1.3.1 은 **처음부터 `gemini-3.5-flash-lite` 를 쓰고, 예전 설정이 남아 있어도 자동으로 옮겨서** 같은 오류가 다시 나지 않게 했습니다.

### 달라진 점
- **Gemini 기본 대본 모델 = `gemini-3.5-flash-lite`** (무료 등급에서 동작)
- **기존 `config.json` 자동 이전**: 예전에 저장된 `"llm_model": "gemini-2.5-flash"` 는 프로그램을 켤 때 `gemini-3.5-flash-lite` 로 바뀝니다. 설정 파일을 지울 필요가 없습니다.
- **안전장치 한 겹 더**: 그래도 Gemini 가 "이 모델은 더 이상 없음(404)" 이라고 하면, 프로그램이 `gemini-3.5-flash-lite` → 다른 flash 모델 순서로 **한 번씩 자동 재시도**하고, 로그에 어떤 모델로 바꿨는지 남깁니다.
- **설정 탭의 `모델 (OpenAI)` → `대본 모델`**: 이름을 바로잡고, 목록에서 고르거나 **직접 입력**할 수 있는 입력 상자(콤보박스)로 바꿨습니다.
- 왼쪽 `② 방식` 에서 대본 제공자를 **Gemini** 로 고르면 대본 모델도 자동으로 `gemini-3.5-flash-lite` 로 맞춰집니다.
- 이미지(Imagen)·음성(Edge TTS)·자막·BGM 등 나머지 기능과 설치 방식은 v1.3 과 같습니다.
  v1.3 의 **PyInstaller 제거 · 공식 Python 3.12 내장** 방식 그대로라 `Failed to extract script from archive!` 오류도 그대로 해결된 상태입니다.

### 받는 방법
1. 아래 **Assets** 의 `Why1Min_Studio_Setup.exe` 클릭
   (직접 링크: https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio_Setup.exe)
2. 받은 파일 더블클릭 → 설치 마법사 진행
   - **관리자 권한 없이 설치됩니다** (`%LOCALAPPDATA%\Why1MinStudio`)
   - v1.3 이 설치되어 있으면 그 위에 덮어 업그레이드됩니다. **설정·API 키·최근 결과 목록은 그대로 남습니다.**
3. 마지막 화면의 **"Why1Min Studio 바로 실행"** 체크 그대로 두고 **마침**

> "Windows의 PC 보호" 창이 뜨면 → **추가 정보** → **실행**

### 확인 방법
- 설정 탭 → **대본 모델** 이 `gemini-3.5-flash-lite` 로 보이는지
- 왼쪽 `② 방식` → 대본 제공자 **Gemini** 선택 → 주제 입력 → **대본만 만들기**
- 로그에 `gemini · gemini-3.5-flash-lite 로 대본을 쓰는 중...` 이 지나가고 대본이 나오면 정상입니다.

### 참고
- 설정·API 키: `%APPDATA%\Why1MinStudio\config.json` (덮어쓰기 설치해도 유지)
- 결과물: 기본 `내 PC\Videos\Why1Min\`
- 문제 발생 시 `%APPDATA%\Why1MinStudio\error.log` 확인
- 64비트 Windows 전용입니다.
