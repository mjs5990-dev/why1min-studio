# Why1Min Studio v1.3.1

**주제 한 줄만 넣으면, '왜 그런지 1분' 쇼츠 한 편이 완성됩니다.**

대본 → 장면 이미지 4장 → 음성 → 자막 → 효과음·BGM → 1080×1920 MP4 → 유튜브 제목·설명·태그까지
한 번의 [제작 시작]으로 끝납니다.

- 화면: 1080×1920 · 30fps · Pretendard Black 자막
- 목소리: `ko-KR-HyunsuMultilingualNeural` · **+22%** · **-3Hz**
- 소리: 장면 전환 whoosh, 반전 boom·riser·ding, 자막 pop, BGM 자동 덕킹
- 음량: **-14 LUFS** (유튜브 쇼츠 표준)
- 길이: 30~45초 (대본 6줄)

## v1.3.1 에서 달라진 것

0. **Gemini 기본 대본 모델을 `gemini-3.5-flash-lite` 로 바꿨습니다.**
   Google 이 새 키에 `gemini-2.5-flash` 를 막아(404 · no longer available to new users)
   대본 생성이 실패하던 문제입니다. 예전 `config.json` 에 남은 모델도 켤 때 자동으로 옮기고,
   그래도 막히면 flash 계열로 한 번씩 자동 재시도합니다. 설정 탭 이름도 `대본 모델` 로 바꿨습니다.

1. **PyInstaller 를 완전히 뺐습니다.** 프로그램 안에 **공식 Python 3.12(64-bit)** 이 들어 있고,
   실행은 그 안의 `python.exe` / `pythonw.exe` 가 `app.py` 를 직접 읽어서 합니다.
   - 아카이브를 여는 과정이 없어 **`Failed to extract script from archive!` 오류가 날 수 없습니다.**
   - 실행 파일이 **Python Software Foundation 서명 바이너리**라, 백신이 막던 문제가 크게 줄어듭니다.
2. 설치 폴더가 `python\`(런타임)과 `app\`(프로그램·에셋·ffmpeg)으로 나뉩니다. 바탕화면·시작 메뉴
   바로가기는 그대로 **Why1Min Studio** 하나입니다.

## v1.2 에서 달라진 것

1. **설치 파일(Setup.exe) 하나로 설치합니다.** 바탕화면·시작 메뉴 바로가기가 생기고,
   **관리자 권한 없이** 내 계정 폴더에 설치됩니다.
2. **`failed to open archive file` 오류가 사라졌습니다.** 실행할 때마다 임시 폴더에 압축을 풀던
   onefile 방식을 설치형(onedir)으로 바꿨습니다.

## v1.1 에서 달라진 것

1. **압축을 풀면 파일이 하나만 보입니다.** `더블클릭_설치_및_실행.bat` 만 더블클릭하면
   Python 확인 → 준비 폴더(.venv) 생성 → 패키지 설치 → 프로그램 화면까지 한 번에 끝납니다.
   (두 번째 실행부터는 3~5초 만에 바로 열립니다.)
2. **BGM 이 폰 스피커에서도 또렷하게 들립니다.** BGM 원본의 들쭉날쭉한 음량을 컴프레션으로 고르게 만든 뒤,
   말이 나오면 자동으로 줄이고(덕킹) 말 사이에는 올려 줍니다.
   - 말 사이 약 **-26 dB**, 말할 때 약 **-35 dB** (내레이션 기준 약 10 dB 아래)
3. **BGM 을 켜고 끄거나, 내 PC 의 MP3/WAV 로 바꾸거나, 크기를 고를 수 있습니다.**
   (설정 탭: BGM 넣기 / BGM 크기 약하게·보통·선명하게 / BGM 파일 찾기)
4. **영상 말미에 '구독 · 좋아요' 부탁**이 기본으로 들어갑니다.
   마지막 나레이션이 "…구독과 좋아요, 부탁드립니다!" 로 끝나고, 그 말이 나오는 순간
   빨간 **구독 · 좋아요** 배지가 화면에 뜹니다. (설정 탭에서 끌 수 있습니다.)

## 1. 설치와 실행 (처음 한 번, 1분)

1. `Why1Min_Studio_Setup.exe` 를 더블클릭합니다.
   (다운로드: https://github.com/mjs5990-dev/why1min-studio/releases/latest/download/Why1Min_Studio_Setup.exe)
2. 설치 마법사에서 **[다음]** 만 누르면 됩니다. **관리자 권한은 필요 없습니다.**
   (내 계정 폴더 `%LOCALAPPDATA%\Why1MinStudio` 에 설치됩니다.)
3. 마지막 화면의 **"Why1Min Studio 바로 실행"** 체크를 그대로 두고 **[마침]**.
4. 바탕화면·시작 메뉴의 **Why1Min Studio** 바로가기로 언제든 실행합니다.

> Python 설치, 압축 풀기, ffmpeg 설치는 모두 필요 없습니다(프로그램 안에 들어 있습니다).
> Windows SmartScreen 이 "알 수 없는 앱"이라며 막으면 [추가 정보] → [실행] 을 누르면 됩니다.
> 지우려면 **설정 → 앱 → Why1Min Studio → 제거** (설정·렌더 결과물은 남습니다).
>
> `Failed to extract ... from archive!` 오류는 v1.1 이 실행할 때마다 압축을 풀던(onefile)
> 방식 때문에 생겼습니다. v1.3 부터는 PyInstaller 를 쓰지 않고 **공식 Python 3.12** 를 그대로
> 설치해 실행하므로, 압축을 푸는 과정 자체가 없습니다.

## 2. 첫 영상 (키 없이, 2분)

1. 왼쪽 주제 칸에 한 줄을 씁니다. 예: `비 오는 날 유독 유난히 졸린 이유`
2. 방식은 그대로 둡니다 — 대본 **데모**, 이미지 **내장 샘플**.
3. **[▶ 제작 시작]** 을 누릅니다.
4. 끝나면 `내 Videos\Why1Min` 폴더에 mp4·미리보기·업로드 문안이 생깁니다.

데모 대본은 **형식 확인용 예시**입니다. 실제 업로드에는 아래 3번처럼 AI 대본을 쓰세요.

## 3. 진짜 AI로 만들기

### 대본 (택 1)
| 방식 | 키 | 비용 | 특징 |
|---|---|---|---|
| Google Gemini (`gemini-3.5-flash-lite`) | Gemini API 키 | 무료 한도 있음 | 가장 먼저 추천 |
| OpenAI GPT | OpenAI API 키 | 편당 1센트 미만 | 안정적 |
| 데모 | 없음 | 무료 | 형식 확인용 |

- 키 발급: [설정] 탭 → `Gemini API 키 발급` / `OpenAI API 키 발급`
- 키는 이 PC의 `config.json` 에만 저장되고 화면에는 가려서 보입니다.

### 이미지 (택 1)
| 방식 | 비용 | 설명 |
|---|---|---|
| 내장 샘플 4장 | 무료 | 키 없이 테스트 |
| 내 PC 폴더 | 무료 | 폴더의 사진을 a→b→c→d 순서로 사용 |
| OpenAI 이미지 | 장당 $0.02~$0.08 | `gpt-image-1` 또는 `dall-e-3` |
| Gemini Imagen | 장당 약 $0.02~$0.04 | `imagen-4.0-generate-*` |

- API 이미지가 실패해도 **[설정] → '이미지 API 실패 시 샘플 이미지로 계속'** 이 켜져 있으면
  샘플로 렌더를 끝까지 진행합니다(로그에 표시).
- 이미지는 9:16 세로로 자동 크롭되어 1080×1920에 맞춰집니다.

## 4. 소리: BGM 과 '구독 · 좋아요'

[설정] 탭의 **소리** 구역에서 바꿉니다.

| 항목 | 기본값 | 설명 |
|---|---|---|
| 효과음 | 켜짐 | whoosh·boom·ding·pop |
| BGM 넣기 | 켜짐 | 말할 때 자동으로 줄어듭니다 |
| BGM 크기 | 보통 | 약하게 / 보통 / 선명하게 |
| BGM 파일 | 비움(내장) | 내 PC의 MP3·WAV·M4A 등을 고를 수 있습니다 |
| 마지막 '구독 · 좋아요' 부탁 | 켜짐 | 나레이션 + 빨간 배지 |

- BGM 은 원본 음량을 먼저 고르게 만든(컴프레션) 뒤 목표 음량에 맞춰 넣습니다.
  그래서 곡의 조용한 부분과 큰 부분이 비슷하게 들립니다.
- 진행 로그에 실제 측정값이 남습니다.
  예: `BGM 보통 · bed_mystery.mp3 · 말 사이 -26 dB / 말할 때 -35 dB (내레이션 -16 dB)`
- 내 BGM 파일을 쓰면 첫 0.5초는 서서히 커지고 마지막 1.1초는 서서히 작아집니다.

## 5. 대본·연출 고쳐서 다시 렌더

[대본·연출] 탭에는 AI가 만든 JSON이 그대로 있습니다. 고친 뒤 **[JSON 검증] → [이 대본으로 제작]**.

| 키 | 뜻 |
|---|---|
| `lines[].text` | 실제로 읽는 대사. `**단어**` 는 노란 강조 |
| `lines[].pad` | 줄 사이 쉬는 시간(초) |
| `scenes[].top` | 위쪽 작은 라벨 |
| `scenes[].big` | 중앙 큰 글씨 1~2줄. 조각별 색 `w`(흰) / `y`(노랑) |
| `scenes[].small` | 큰 글씨 아래 설명 한 줄 |
| `scenes[].z`, `pan` | 켄번즈 줌·이동 |
| `scenes[].reveal` | 4번째 장면 반전 카드 `{kicker, keyword, sub}` |
| `scenes[].cta` | 마지막 장면 CTA(빨간 구독 배지가 뜨는 화면) |
| `image_prompts` | a~d 이미지 생성 프롬프트(영어) |
| `youtube` | 업로드 문안 |

- 대사만 고치면 **음성·자막·길이가 자동으로 다시 계산**됩니다.
- 같은 대사면 이미 만든 음성을 다시 써서 빠르게 렌더합니다.
- 이미지 프롬프트를 고쳤다면 [이미지도 다시 만들기] 를 켜세요.
- 마지막 대사에 '구독'과 '좋아요'가 없으면 프로그램이 자동으로 붙여 줍니다.

## 6. 결과물

```
내 Videos\Why1Min\
  why1min_20261207_0912_주제.mp4          ← 완성 영상
  why1min_..._preview.png                 ← 대표 장면(미리보기)
  why1min_..._sheet.png                   ← 2×2 장면 모음
  why1min_..._업로드문안.md                ← 제목·설명·태그·체크리스트
  why1min_..._episode.json                ← 이 영상의 대본(다시 열기 가능)
  work\20261207_091220_주제\               ← 이미지·음성·중간 영상
```

[업로드 문안] 탭에서 제목·설명·태그를 버튼 하나로 복사할 수 있습니다.

## 7. 화면·소리 기준값

| 항목 | 값 |
|---|---|
| 해상도·프레임 | 1080×1920 · 30fps |
| 자막 | Pretendard Black, 하단 1288px 기준(쇼츠 UI 세이프존), 흰색 + 노란 강조, 검은 테두리 |
| 배너 | 좌상단 `● 왜 그런지 1분` (CTA 장면에서는 숨김) |
| 목소리 | `ko-KR-HyunsuMultilingualNeural`, +22%, -3Hz |
| 효과음 | whoosh / boom / pop / ding / riser |
| BGM | 내장 `assets/bed_mystery.mp3` 또는 내 파일 · 컴프레션 + 덕킹 |
| 음량 | loudnorm I=-14 LUFS, TP=-1.5 |
| 엔딩 | 마지막 대사 "구독과 좋아요, 부탁드립니다!" + 빨간 `구독 · 좋아요` 배지 |

## 8. 문제가 생기면

| 증상 | 해결 |
|---|---|
| 창이 안 열림 | `%APPDATA%\Why1MinStudio\error.log` 확인. 설치 폴더에서 `python\python.exe app\app.py --smoke-test` 로 점검 |
| 바탕화면 아이콘을 눌렀는데 아무 반응 없음 | 설치 폴더의 `python\pythonw.exe` 와 `app\app.py` 가 있는지 확인. 없으면 설치 파일을 다시 실행 |
| 백신이 막음 | `python\python.exe` 는 공식 파이썬 서명 바이너리입니다. 예외/허용에 설치 폴더(`%LOCALAPPDATA%\Why1MinStudio`)를 추가 |
| ffmpeg를 찾지 못함 | 설치 폴더의 `app\tools\ffmpeg.exe` 가 있는지 확인. 없으면 설치 파일을 다시 실행 |
| 음성 합성 실패 | 인터넷 연결 확인(Edge TTS는 온라인). 잠시 후 다시 |
| API 401 / 429 | 키 오타·만료 / 무료 한도. [설정]에서 다시 입력하거나 잠시 후 |
| BGM 이 안 들림 | 설정의 'BGM 넣기' 와 'BGM 크기' 확인. '선명하게' 로 한 번 시험 |
| BGM 파일 오류 | mp3·wav·m4a 인지 확인. 설정에서 '기본' 버튼으로 되돌리기 |
| 글자가 깨짐 | 설치 폴더의 `app\assets` 에 Pretendard 폰트 4개가 있는지 확인 |
| 렌더가 느림 | 다른 프로그램을 닫기. 30초 영상은 보통 2~4분 |

## 9. 폴더 구조

```
C:\Users\<내 계정>\AppData\Local\Why1MinStudio\   ← 설치 위치 (바로가기로만 실행)
  python\                 ← 공식 Python 3.12 + pip 패키지 + tkinter/tcl (열 필요 없음)
    pythonw.exe           ← 바로가기가 실행하는 파일
  app\                    ← 프로그램 본체
    app.py  gui.py  cli.py
    why1min\             ← 대본·이미지·음성·렌더·믹스 모듈
    assets\              ← 폰트, BGM, 효과음 5종, 샘플 이미지 4장, 앱 아이콘
    tools\ffmpeg.exe     ← 영상 합성용 ffmpeg (따로 설치하지 않아도 됨)
    config.example.json  README_KO.md
  사용설명서.md
src\ (저장소)\            ← 소스에서 직접 쓰는 경우
  app.py  gui.py  cli.py
  why1min\  assets\  tests\
  requirements.txt / requirements-embed.txt / requirements-optional.txt
  installer.iss          ← Inno Setup 설치 파일 스크립트
  README_KO.md
```

명령줄로도 만들 수 있습니다.

```
설치폴더\python\python.exe 설치폴더\app\cli.py --topic "비 오는 날 유독 졸린 이유" --no-bgm --no-cta
설치폴더\python\python.exe 설치폴더\app\cli.py --bgm-file "D:\music\bgm.mp3" --bgm-gain clear
설치폴더\python\python.exe 설치폴더\app\cli.py --check
```

## 10. 꼭 알아 두세요

- AI 대본의 **사실은 업로드 전에 한 번 확인**하세요. 의학적 진단·치료, 투자 권유,
  정치·종교·특정인 비하는 넣지 마세요.
- 이미지에 실제 인물(연예인 등)을 닮은 얼굴이 나오면 다시 만드세요. 초상권 문제가 될 수 있습니다.
- 외부 이미지·음악을 쓸 때는 사용 권한을 확인하세요. 내장 샘플·BGM은 이 프로그램용으로 만든 파일입니다.
- 폰트: Pretendard (SIL Open Font License 1.1).
- 이 프로그램은 유튜브에 자동 업로드하지 않습니다. 파일과 문안만 만들어 드립니다.

---

v1.3.1 · 2026-12
