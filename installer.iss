; Use gerar_instalador.bat, que gera antes o executável e informa a versão de main.py.
#ifndef AppVersion
  #error "Informe a versao: ISCC /DAppVersion=1.8.0 installer.iss"
#endif
#define AppName "AtivaBuscaLEADs"
#define AppKey "{6B0F3C5E-9A41-4D0B-8E7C-2D5A71C4F9B8}"
#define AppExe "AtivaBuscaLEADs.exe"
#define MotorExe "AtivaBuscaMotor.exe"

[Setup]
AppId={{#AppKey}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Ativa Soluções Tech
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppExe}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
OutputDir=dist\installer
OutputBaseFilename=AtivaBuscaLEADs-Setup-x64
SetupIconFile=assets\icone.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=AtivaBuscaLEADs.App
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar ícone do AtivaBuscaLEADs na Área de Trabalho"; GroupDescription: "Atalhos"

[InstallDelete]
; Sem isto, arquivos que saíram do programa ficariam misturados com os da versão nova. Aqui não há dados do usuário.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\AtivaBuscaLEADs\*"; DestDir: "{app}"; Excludes: "*.db,*.db-wal,*.db-shm,*.sqlite3,.env,.engine"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENCA-AtivaBuscaLEADs.txt"; Flags: ignoreversion
Source: "kit\LICENSE"; DestDir: "{app}"; DestName: "LICENCA-Google-Maps-Scraper-Kit.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir o AtivaBuscaLEADs"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppKey}_is1';

{ O motor pode continuar em segundo plano se o programa foi encerrado à força, e prenderia os arquivos. }
procedure EncerrarMotor();
var
  Codigo: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#MotorExe} /T /F', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

function InitializeSetup(): Boolean;
var
  Instalada: String;
  Antiga, Nova: Int64;
begin
  Result := True;
  if RegQueryStringValue(HKLM64, UninstallKey, 'DisplayVersion', Instalada) and
     StrToVersion(Instalada, Antiga) and StrToVersion('{#AppVersion}', Nova) and
     (ComparePackedVersion(Antiga, Nova) > 0) then
  begin
    SuppressibleMsgBox('Este computador já tem uma versão mais nova (' + Instalada + ') do que a deste instalador ({#AppVersion}).',
      mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  EncerrarMotor();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Codigo: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    EncerrarMotor();
    { Criada por agendador.py quando a opção de abrir sozinho está ligada. }
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/Delete /TN "AtivaBuscaLEADs Copiloto" /F', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  end;
end;
