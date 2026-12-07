; Why1Min Studio v1.3.1 설치 파일 스크립트 (Inno Setup 6)
; 빌드:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
; 결과:  dist\installer\Why1Min_Studio_Setup.exe
; 전제:  .github/workflows/build-exe.yml 이 만든 dist_embed\ 폴더
;          dist_embed\python\  ← 공식 python.org embeddable 패키지 + pip 패키지 + tkinter
;          dist_embed\app\     ← app.py · gui.py · why1min\ · assets\ · tools\ffmpeg.exe
;        (PyInstaller 는 쓰지 않는다. 실행되는 python.exe / pythonw.exe 는
;         Python Software Foundation 이 서명한 공식 바이너리다.)
;
; 관리자 권한이 없는 학교·직장 PC 에서도 설치되도록
; PrivilegesRequired=lowest + %LOCALAPPDATA%\Why1MinStudio 에 설치하고,
; 실행은 pythonw.exe 에 app\app.py 를 넘겨서 한다.

#define AppName "Why1Min Studio"
#define AppNameKo "왜 그런지 1분 스튜디오"
#define AppVersion "1.3.1"
#define AppPublisher "Why1Min Studio"
#define AppPython "pythonw.exe"

[Setup]
AppId={{8E2A6C1D-4F3B-4C7A-9A55-1B0E7D3C5F21}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion=1.3.1.0
VersionInfoDescription={#AppName} 설치 프로그램
DefaultDirName={localappdata}\Why1MinStudio
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist\installer
OutputBaseFilename=Why1Min_Studio_Setup
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\app\assets\app.ico
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
AllowNoIcons=no
; 설치 후 첫 실행 안내(체크박스)를 위한 값
AppComments={#AppNameKo} · 주제 한 줄로 1080x1920 쇼츠 MP4 를 자동 제작

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기(&D)"; GroupDescription: "추가 바로가기:"; Flags: checkedonce
Name: "quicklaunchicon"; Description: "시작 메뉴에 바로가기 만들기(&S)"; GroupDescription: "추가 바로가기:"; Flags: checkedonce

[InstallDelete]
; v1.2(PyInstaller onedir)에서 올라오는 경우, 남은 exe·_internal 폴더를 지운다.
Type: files; Name: "{app}\Why1Min_Studio.exe"
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; 공식 파이썬 런타임 (python.exe · pythonw.exe · python312.dll · tcl · Lib\site-packages)
Source: "dist_embed\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs
; 프로그램 소스·에셋·ffmpeg
Source: "dist_embed\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README_KO.md"; DestDir: "{app}"; DestName: "사용설명서.md"; Flags: ignoreversion

[Icons]
; 시작 메뉴 (실행 = pythonw.exe + app\app.py)
Name: "{group}\{#AppName}"; Filename: "{app}\python\{#AppPython}"; Parameters: """{app}\app\app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\app.ico"; Comment: "{#AppNameKo}"
Name: "{group}\사용설명서"; Filename: "{app}\사용설명서.md"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
; 바탕화면 · 시작 메뉴(작업 선택)
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\python\{#AppPython}"; Parameters: """{app}\app\app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\app.ico"; Tasks: desktopicon
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\python\{#AppPython}"; Parameters: """{app}\app\app.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\app.ico"; Tasks: quicklaunchicon

[Run]
; 마지막 화면에서 "Why1Min Studio 바로 실행" 기본 체크
Filename: "{app}\python\{#AppPython}"; Parameters: """{app}\app\app.py"""; WorkingDir: "{app}\app"; Description: "{#AppName} 바로 실행(&R)"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 설치 폴더 안에서 실행 중에 생긴 __pycache__ 등만 정리. 사용자 설정(%APPDATA%\Why1MinStudio)과 렌더 결과물은 남긴다.
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: filesandordirs; Name: "{app}\app\why1min\__pycache__"
Type: filesandordirs; Name: "{app}\python\Lib"
Type: filesandordirs; Name: "{app}\app\tools"
