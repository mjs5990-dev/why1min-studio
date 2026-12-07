# Why1Min Studio (왜 그런지 1분 스튜디오) · Windows 설치 파일

주제 한 줄을 넣으면 **대본 → 이미지 → 음성 → 자막 → 1080×1920 쇼츠 MP4**까지 한 번에 만드는 Windows 프로그램입니다.
이 저장소는 그 프로그램을 **Windows 설치 파일(Setup.exe)로 자동 빌드해 배포**하는 곳입니다.

## 바로 받기

**⬇ [Why1Min_Studio_Setup.exe 다운로드](https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio_Setup.exe)**

1. 위 링크를 PC 브라우저에서 클릭 → `Why1Min_Studio_Setup.exe` 저장
2. 받은 파일을 **더블클릭** → 설치 마법사에서 **[다음]** 만 누르면 끝
   - **관리자 권한 없이** 설치됩니다 (`%LOCALAPPDATA%\Why1MinStudio`)
   - 마지막 화면의 **"Why1Min Studio 바로 실행"** 체크 그대로 두고 **[마침]**
3. 바탕화면·시작 메뉴의 **Why1Min Studio** 로 언제든 실행

Python 설치, pip, ffmpeg 설치 모두 필요 없습니다. 폰트·샘플 이미지·효과음·BGM·ffmpeg·**공식 Python 3.12 런타임**이 설치 폴더에 함께 들어 있습니다.

> v1.1 의 단일 exe(`Why1Min_Studio.exe`)와 v1.2 의 onedir exe 는 결국 PyInstaller 가 만든
> 부트로더라서, 학교 PC 에서 `Failed to extract script from archive!` 로 막힐 수 있었습니다.
> **v1.3.1 은 Gemini 기본 모델을 `gemini-3.5-flash-lite` 로 올린 패치입니다.** 설치 방식은 v1.3 과 같이
> PyInstaller 를 완전히 빼고 공식 python.org 의 Python 3.12(embeddable)를 설치해
> `python\pythonw.exe app\app.py` 로 실행합니다. 아카이브를 여는 과정이 없습니다.
> [v1.1](https://github.com/mjs5990-dev/why1min-studio/releases/tag/v1.1) · [v1.2](https://github.com/mjs5990-dev/why1min-studio/releases/tag/v1.2) 릴리스는 그대로 남아 있습니다.

## 처음 실행할 때

- 첫 화면이 **1초대**에 뜨고, 이후 실행마다 압축을 풀지 않아 훨씬 가볍습니다.
- 설정과 API 키는 `%APPDATA%\Why1MinStudio\config.json` 에 저장됩니다(키는 화면에 `sk-....abcd`처럼 가려서 표시).
- 완성된 영상은 기본적으로 `내 PC\Videos\Why1Min\` 에 저장됩니다. 저장 폴더는 설정 탭에서 바꿀 수 있습니다.
- API 키 없이도 **데모 대본 + 내장 샘플 이미지**로 렌더까지 해 볼 수 있습니다. AI 대본/이미지를 쓰려면 설정 탭에 OpenAI 또는 Gemini 키를 넣으세요.
- 화면이 뜨지 않으면 `%APPDATA%\Why1MinStudio\error.log` 를 열어 원인을 확인하세요.

## Windows SmartScreen 안내

이 프로그램은 코드 서명(유료 인증서)이 없어서, 처음 받은 설치 파일을 실행할 때 Windows가
**"Windows의 PC 보호 — PC를 보호했습니다"** 라는 파란 창을 띄울 수 있습니다.
이것은 바이러스 판정이 아니라 "서명 없는 새 파일"에 대한 기본 경고입니다.

1. 창의 **추가 정보** 를 클릭
2. 아래에 나타나는 **실행** 버튼을 클릭

한 번 실행하면 이후에는 이 경고가 다시 뜨지 않는 것이 보통입니다.

## 소스로 직접 실행하기

```bat
pip install -r requirements.txt
python app.py
```

점검: `python cli.py --check` (ffmpeg·폰트·BGM·샘플 이미지 확인)

## 빌드 (GitHub Actions)

`.github/workflows/build-exe.yml` 이 `windows-latest` 에서 다음을 자동으로 합니다. **PyInstaller 는 쓰지 않습니다.**

1. Python 3.12 + `requirements.txt` 설치 (테스트·tkinter 원본용)
2. `tests/` 단위 테스트(GUI 제외) 실행
3. **python.org 의 Python 3.12 embeddable zip(64-bit)** 을 `dist_embed\python\` 에 풀고,
   러너의 표준 Python 에서 `_tkinter.pyd` · `tcl86t.dll` · `tk86t.dll` · `Lib\tkinter` · `tcl\` 을 복사
   (embeddable 에는 tkinter 가 빠져 있음). `python312._pth` 에 `Lib`, `Lib\site-packages`, `..\app`,
   `import site` 를 넣어 site-packages 가 동작하게 함
4. `pip install --target dist_embed\python\Lib\site-packages -r requirements-embed.txt`
   (customtkinter · Pillow · numpy · requests · edge-tts · imageio-ffmpeg)
5. `app\` 소스·`assets\`·`config.example.json`·`tools\ffmpeg.exe` 를 `dist_embed\app\` 에 복사
6. embeddable `python.exe` 로 **import · Tk 창 생성 · 앱 `--smoke-test`** 검증
7. `ISCC.exe installer.iss` 로 **`dist\installer\Why1Min_Studio_Setup.exe`** 생성
8. **`/VERYSILENT` 무인 설치 후** 설치본의 `python\python.exe app\app.py --smoke-test` 와
   `pythonw.exe` 실행까지 검증 (한글 경로 설치도 정보용으로 확인)
9. 성공하면 **Release `v1.3.1`** 에 `Why1Min_Studio_Setup.exe` 업로드 + `releases/latest` HTTP 200 확인

로컬 빌드 (Windows): `build-exe.yml` 의 단계를 PowerShell 에서 그대로 실행하면 됩니다(워크플로 스크립트 참고).

```bat
:: 1) 테스트
pip install -r requirements.txt
python -m pytest tests -q --ignore=tests/test_gui_smoke.py
:: 2) embeddable 파이썬 + tkinter + 패키지 + app 폴더 → dist_embed\  (워크플로 3~6단계)
:: 3) 설치 파일
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
```

> PyInstaller(`--onefile` · `--onedir`)는 실행할 때 아카이브를 열기 때문에
> `Failed to extract script from archive!` · `failed to open archive file!` 오류가 날 수 있어 v1.3 에서 완전히 뺐습니다.

## 구성

| 경로 | 설명 |
| --- | --- |
| `app.py` | 진입점 (화면 실행 / `--smoke-test`) |
| `gui.py` | CustomTkinter 화면 |
| `why1min/` | 대본·이미지·TTS·자막·렌더 파이프라인 |
| `assets/` | Pretendard 폰트, 샘플 이미지, 효과음, 내장 BGM |
| `requirements-embed.txt` | 설치 폴더의 embeddable 파이썬에 넣는 패키지 목록 |
| `installer.iss` | Inno Setup 설치 파일 스크립트 (pythonw.exe + app\app.py 실행) |
| `tests/` | 단위 테스트 |

## 라이선스·고지

폰트 Pretendard(SIL OFL), 이미지·효과음·BGM은 앱에 포함된 무료 라이선스 자료입니다. 자세한 내용은 [LICENSES.md](LICENSES.md), 사용법은 [README_KO.md](README_KO.md)를 보세요.
