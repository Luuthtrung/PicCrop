; Script Inno Setup 6 tạo bộ cài đặt PicCrop cho Windows (siêu nhẹ nhờ nén LZMA2/ultra64)
; Không yêu cầu quyền Administrator (cài theo người dùng hiện tại) & hỗ trợ đăng ký Trình xem ảnh mặc định.

#define MyAppName "PicCrop"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Lưu Thành Trung"
#define MyAppEmail "trunglt@co-opbank.vn"
#define MyAppExeName "PicCrop.exe"

[Setup]
AppId={{8D7E4A1C-4C8B-4B9E-9A56-7F9A3D1C2E45}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppContact={#MyAppEmail}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=PicCrop-{#MyAppVersion}-Windows-x64-Setup
SetupIconFile=PicCrop.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng PicCrop ngoài màn hình Desktop"; GroupDescription: "Tùy chọn bổ sung:"
Name: "associateimages"; Description: "Đăng ký PicCrop trong danh sách trình xem ảnh (Open With / Default Apps)"; GroupDescription: "Định dạng hình ảnh:"

[Files]
Source: "..\dist\PicCrop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Đăng ký ứng dụng để Windows Settings -> Default Apps & Explorer "Open with" nhận diện PicCrop
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\DefaultIcon"; ValueType: string; ValueData: "{app}\{#MyAppExeName},0"; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\shell\open\command"; ValueType: string; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".png"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".jpg"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".jpeg"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".jfif"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".heic"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".heif"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".avif"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".webp"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".bmp"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".tif"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".tiff"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".gif"; ValueData: ""; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".jp2"; ValueData: ""; Tasks: associateimages

Root: HKCU; Subkey: "Software\PicCrop\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Crop ảnh tự động, tối ưu tài liệu và ghép ảnh / Print to ... offline"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".png"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpg"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jpeg"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jfif"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heic"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".heif"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avif"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webp"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".bmp"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tif"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".tiff"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".gif"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\PicCrop\Capabilities\FileAssociations"; ValueType: string; ValueName: ".jp2"; ValueData: "PicCrop.Image"; Tasks: associateimages
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "PicCrop"; ValueData: "Software\PicCrop\Capabilities"; Flags: uninsdeletevalue; Tasks: associateimages

Root: HKCU; Subkey: "Software\Classes\PicCrop.Image"; ValueType: string; ValueData: "PicCrop Image"; Flags: uninsdeletekey; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\PicCrop.Image\DefaultIcon"; ValueType: string; ValueData: "{app}\{#MyAppExeName},0"; Tasks: associateimages
Root: HKCU; Subkey: "Software\Classes\PicCrop.Image\shell\open\command"; ValueType: string; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: associateimages

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Khởi chạy {#MyAppName} ngay"; Flags: nowait postinstall skipifsilent
