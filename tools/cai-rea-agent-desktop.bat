@echo off
rem Cai REA (rea-agents) va agent-desktop tren may Windows + quet man hinh Edusoft dang mo (chi doc). Khong tham so: hien menu.
rem   cai-rea-agent-desktop.bat --cai | --quet [ten ung dung] | --kiem-tra      them --tu-dong: khong hoi, khong dung cho
chcp 65001 >nul
set "AQ_FILE=%~f0"
set "AQ_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:AQ_FILE,[Text.Encoding]::UTF8); $i=$t.LastIndexOf('#'+'PS1'); & ([ScriptBlock]::Create($t.Substring($i)))" & exit /b
#PS1
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$REA = '7.2.0'; $AGD = '1.4.1'          # phiên bản đã xem mã và chạy thử; đổi số thì thử lại
$a = @("$env:AQ_ARGS" -split '\s+' | Where-Object { $_ })
$tuDong = $a -contains '--tu-dong'

function Dong($s, $mau = 'Gray') { Write-Host $s -ForegroundColor $mau }
function NapPath { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + "$env:APPDATA\npm" + ';' + $env:Path }
function Chay($lenh) { $cu = $ErrorActionPreference; $ErrorActionPreference = 'Continue'; try { & $lenh 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $cu } }
function NodeDuoc {                      # REA cần Node 22.23.4+, 24.22.1+ hoặc 26.12.1+
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) { return $false }
  $v = [version]((node -v).TrimStart('v') -replace '-.*', '')
  return ($v.Major -eq 22 -and $v -ge [version]'22.23.4') -or ($v.Major -eq 24 -and $v -ge [version]'24.22.1') -or ($v -ge [version]'26.12.1')
}
function LaAdmin { ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) }

function Cai {
  NapPath
  Dong '1/4 Node.js' Cyan
  if (-not (NodeDuoc)) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Máy chưa có Node.js phù hợp và không có winget. Cài Node.js bản LTS mới nhất ở https://nodejs.org rồi chạy lại file này.' }
    Dong '   Đang cài Node.js LTS (có thể hiện hộp xin quyền, bấm Yes)...'
    Chay { winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements } | Select-Object -Last 2
    NapPath
    if (-not (NodeDuoc)) { throw 'Node.js vẫn chưa đúng phiên bản. Gỡ bản Node.js cũ, cài bản LTS mới nhất ở https://nodejs.org rồi chạy lại.' }
  }
  Dong "   OK - Node $(node -v)" Green
  Dong "2/4 REA $REA và agent-desktop $AGD (tải khoảng 70 MB)" Cyan
  $co = (Get-Command rea -ErrorAction SilentlyContinue) -and (Get-Command agent-desktop -ErrorAction SilentlyContinue) -and "$(Chay { rea --version })" -match [regex]::Escape($REA) -and "$(Chay { agent-desktop --version })" -match [regex]::Escape($AGD)
  if ($co) { $global:LASTEXITCODE = 0 }          # đã có đúng phiên bản: không cài lại
  else { $r = Chay { npm install -g --no-audit --no-fund "rea-agents@$REA" "agent-desktop@$AGD" } }
  if ($LASTEXITCODE) { $r | Select-Object -Last 15; throw 'npm cài không được (xem dòng trên). Hay gặp: mất mạng hoặc bị phần mềm diệt virus chặn.' }
  NapPath
  Dong "   OK - REA $(rea --version), $(agent-desktop --version)" Green
  Dong '3/4 Nối REA với Claude Desktop' Cyan
  $co = (Test-Path "$env:APPDATA\Claude") -or (Get-ChildItem "$env:LOCALAPPDATA\Packages" -Filter 'Claude_*' -ErrorAction SilentlyContinue)
  if (-not $co -and -not $tuDong) { Dong '   Không thấy Claude Desktop trên máy này: bỏ qua bước nối.' Yellow }
  else {
    while (-not $tuDong -and (Get-Process claude -ErrorAction SilentlyContinue)) {
      Dong '   Claude Desktop đang mở. Bấm chuột phải biểu tượng Claude ở góc phải thanh tác vụ, chọn Quit, rồi quay lại đây.' Yellow
      if ((Read-Host '   Đã thoát thì nhấn Enter (gõ B để bỏ qua bước này)') -match '^[bB]') { $boQua = $true; break }
    }
    if ($boQua) { Dong '   Đã bỏ qua. Chạy lại file này khi muốn nối.' Yellow }
    else {
      $env:REA_MCP_TOOL_FAMILIES = 'managed'        # chỉ bật nhóm đọc .NET cho gọn
      $r = Chay { rea setup --yes --client claude-desktop --tool-families managed }
      $dk = @("$env:APPDATA\Claude\claude_desktop_config.json") + @(Get-ChildItem "$env:LOCALAPPDATA\Packages\Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json" -ErrorAction SilentlyContinue | ForEach-Object FullName) + @(Get-ChildItem "$env:LOCALAPPDATA\Claude-Data\*\claude_desktop_config.json" -ErrorAction SilentlyContinue | ForEach-Object FullName)   # Claude-Data: bản Claude mới
      if ($dk | Where-Object { (Test-Path $_) -and ([IO.File]::ReadAllText($_) -match 'rea-agents') }) { Dong '   OK - mở lại Claude Desktop là dùng được (cấu hình cũ đã được sao lưu).' Green }
      else { $r | Select-Object -Last 15; Dong '   Chưa nối được với Claude Desktop (xem dòng trên). REA vẫn dùng được bằng dòng lệnh.' Yellow; if ($tuDong) { throw 'Chưa nối được' } }
    }
  }
  Dong '4/4 Kiểm tra' Cyan
  KiemTra
  Dong ''
  Dong 'Xong. agent-desktop KHÔNG được nối vào Claude, vì nối vào là Claude bấm được mọi cửa sổ trên máy; ở đây chỉ dùng để quét màn hình (mục 2).'
}

function KiemTra {
  NapPath
  foreach ($c in 'rea', 'agent-desktop') { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { throw "Chưa cài $c - chọn mục 1 trước." } }
  $r = Chay { agent-desktop list-windows } | Out-String
  if ($r -match '"ok"\s*:\s*true') { Dong '   agent-desktop: đọc được danh sách cửa sổ' Green } else { Dong "   agent-desktop: $r" Yellow; if ($tuDong) { throw 'agent-desktop lỗi' } }
  $f = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\System.Configuration.Install.dll"      # file .NET có sẵn của Windows
  $r = Chay { rea inspect-managed-artifact $f --json } | Out-String
  if ($r -match 'rea-dotnet-static') { Dong '   REA: đọc được file .NET' Green } else { Dong ('   REA: ' + $r.Substring(0, [Math]::Min(600, $r.Length))) Yellow; if ($tuDong) { throw 'REA lỗi' } }
}

# Chỉ giữ loại, tên điều khiển, trạng thái. Chữ chỉ giữ của nút / menu / tab / tiêu đề cột; bỏ giá trị ô, dòng lưới, nhãn (có thể là họ tên, mã SV).
$GIU_CHU = '^(button|splitbutton|menubutton|menuitem|menu|menubar|tab|tabitem|tablist|toolbar|checkbox|radiobutton|radio|columnheader|header|headeritem|link)$'
function Gon($n) {
  $o = [ordered]@{}
  foreach ($k in 'role', 'native_id', 'automation_id', 'class_name', 'states', 'bounds') { if ($null -ne $n.$k -and "$($n.$k)") { $o[$k] = $n.$k } }
  if ("$($n.role)" -match $GIU_CHU -and $n.name) { $o['name'] = $n.name }
  $c = @($n.children | Where-Object { $_ } | ForEach-Object { Gon $_ })
  if ($c.Count) { $o['children'] = $c }
  [pscustomobject]$o
}
function Dem($n) { $s = 1; foreach ($c in @($n.children | Where-Object { $_ })) { $s += Dem $c }; $s }

function Quet($ung) {
  NapPath
  if (-not (Get-Command agent-desktop -ErrorAction SilentlyContinue)) { throw 'Chưa cài agent-desktop - chọn mục 1 trước.' }
  if (-not (LaAdmin) -and -not $tuDong) {           # Edusoft chạy quyền admin: chương trình thường không đọc được cửa sổ của nó
    Dong 'Edusoft chạy quyền quản trị nên bước quét cũng cần quyền quản trị: bấm Yes ở hộp vừa hiện.' Yellow
    Start-Process -FilePath $env:AQ_FILE -ArgumentList "--quet $ung" -Verb RunAs
    return
  }
  $w = (Chay { agent-desktop list-windows } | Out-String | ConvertFrom-Json)
  $tat = @($w.data | Where-Object { $_.id })
  $ds = @($tat | Where-Object { "$($_.app_name)" -like "*$ung*" })                          # đúng chương trình trước; không có mới xét tiêu đề (tránh tab trình duyệt)
  if (-not $ds) { $ds = @($tat | Where-Object { "$($_.title)" -like "*$ung*" }) }
  if (-not $ds) { throw "Không thấy cửa sổ nào của '$ung'. Mở Edusoft, vào đúng màn hình cần quét rồi chạy lại." }
  $luc = Get-Date -Format 'yyyyMMdd-HHmmss'
  $tm = Join-Path ([IO.Path]::GetTempPath()) "aq-quet-$luc"; New-Item -ItemType Directory $tm | Out-Null
  $i = 0; $tong = 0
  foreach ($x in $ds) {
    $i++
    $s = Chay { agent-desktop snapshot --window-id $x.id --max-depth 40 --include-bounds --timeout-ms 60000 } | Out-String
    $j = $s | ConvertFrom-Json
    if (-not $j.ok) { Dong "   Cửa sổ $i : $($j.error.code) - $($j.error.message)" Yellow; continue }
    $g = Gon $j.data.tree
    $n = Dem $g; $tong += $n
    [IO.File]::WriteAllText("$tm\cua-so-$i.json", ($g | ConvertTo-Json -Depth 90 -Compress), (New-Object Text.UTF8Encoding $false))
    Dong "   Cửa sổ $i : $n phần tử" Green
  }
  if (-not $tong) { throw 'Không đọc được phần tử nào (xem dòng trên).' }
  $tai = Join-Path $env:USERPROFILE 'Downloads'; if (-not (Test-Path $tai)) { New-Item -ItemType Directory $tai | Out-Null }
  $zip = Join-Path $tai "AQ-quet-man-hinh-$luc.zip"
  Compress-Archive -Path "$tm\*" -DestinationPath $zip
  Remove-Item $tm -Recurse -Force
  Dong "Đã lưu: $zip" Green
  Dong 'File chỉ có loại, tên điều khiển, chữ trên nút / menu / tab / tiêu đề cột; không có giá trị ô, dòng dữ liệu hay ảnh màn hình.'
}

try {
  $viec = @($a | Where-Object { $_ -in '--cai', '--quet', '--kiem-tra' })[0]
  if (-not $viec) {
    Dong 'REA + agent-desktop cho AQ Auto Test' Cyan
    Dong '  1  Cài cả hai, nối REA với Claude Desktop'
    Dong '  2  Quét màn hình Edusoft đang mở (chỉ đọc)'
    Dong '  3  Kiểm tra'
    $viec = @{ '1' = '--cai'; '2' = '--quet'; '3' = '--kiem-tra' }[(Read-Host 'Chọn 1, 2 hoặc 3').Trim()]
  }
  switch ($viec) {
    '--cai' { Cai }
    '--quet' { $u = @($a | Where-Object { $_ -notlike '--*' }) -join ' '; if (-not $u) { $u = 'Edusoft' }; Quet $u }
    '--kiem-tra' { KiemTra }
    default { Dong 'Không chọn mục nào.' }
  }
  $ma = 0
} catch { Dong ("LỖI: " + $_.Exception.Message) Red; $ma = 1 }
if (-not $tuDong) { Read-Host 'Nhấn Enter để đóng' | Out-Null }
exit $ma
