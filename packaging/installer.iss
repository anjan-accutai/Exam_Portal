; Optional Inno Setup script to create a Windows Installer (Setup.exe)
; Requires Inno Setup 6+ (https://jrsoftware.org/isinfo.php)
; Run packaging\build_exe.ps1 first so dist\AccutaiExamPortal.exe exists.

[Setup]
AppName=Accutai Exam Portal
AppVersion=1.0.0
AppPublisher=Accutai
DefaultDirName={autopf}\Accutai Exam Portal
DefaultGroupName=Accutai Exam Portal
OutputDir=..\dist
OutputBaseFilename=AccutaiExamPortal_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Files]
Source: "..\dist\AccutaiExamPortal.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Accutai Exam Portal"; Filename: "{app}\AccutaiExamPortal.exe"
Name: "{commondesktop}\Accutai Exam Portal"; Filename: "{app}\AccutaiExamPortal.exe"

[Run]
; Allow LAN access from student PCs through Windows Defender Firewall
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Accutai Exam Portal (TCP 8000)"" dir=in action=allow protocol=TCP localport=8000"; Flags: runhidden; StatusMsg: "Configuring Windows Firewall for port 8000..."
Filename: "{app}\AccutaiExamPortal.exe"; Description: "Launch Accutai Exam Portal"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Accutai Exam Portal (TCP 8000)"""; Flags: runhidden
