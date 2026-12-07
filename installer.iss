; Why1Min Studio 설치 파일 스크립트 (Inno Setup 6)
; 빌드:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
; 결과:  dist\installer\Why1Min_Studio_Setup.exe
; 전제:  pyinstaller --noconfirm --clean Why1Min_Studio.spec  → dist\Why1Min_Studio\ 폴더
;
; 관리자 권한이 없는 학교·직장 PC 에서도 설치되도록
; PrivilegesRequired=lowest + %LOCALAPPDATA%\Why1MinStudio 에 설치한다.

#define AppName "Why1Min Studio"
#define AppNameKo "왜 그런지 1분 스튜디오"
#define AppVersion "1.2"
#define AppExe "Why1Min_Studio.exe"
#define AppPublisher "Why1Min Studio"

[Setup]
AppId={{8E2A6C1D-4F3B-4C7A-9A55-1B0E7D3C5F21}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion=1.2.0.0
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
UninstallDisplayIcon={app}\{#AppExe}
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

[Files]
Source: "dist\Why1Min_Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "README_KO.md"; DestDir: "{app}"; DestName: "사용설명서.md"; Flags: ignoreversion

[Icons]
; 시작 메뉴
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "{#AppNameKo}"
Name: "{group}\사용설명서"; Filename: "{app}\사용설명서.md"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
; 바탕화면 · 시작 메뉴(작업 선택)
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: quicklaunchicon

[Run]
; 마지막 화면에서 "Why1Min Studio 바로 실행" 기본 체크
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 바로 실행(&R)"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 설치 폴더 안의 실행 중 생긴 __pycache__ 등만 정리. 사용자 설정(%APPDATA%\Why1MinStudio)은 남긴다.
Type: filesandordirs; Name: "{app}\_internal\__pycache__"
