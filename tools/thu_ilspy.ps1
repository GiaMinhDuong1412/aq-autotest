# Chay thu ILSpy that tren Windows (CI): bien dich mot form gia bang csc cua .NET Framework, tai ilspycmd da ghim, dich nguoc, kiem dong mat khau da che.
$ErrorActionPreference = "Stop"
$d = Join-Path $env:RUNNER_TEMP "thu-ilspy"; New-Item -ItemType Directory -Force $d | Out-Null
@'
using System.Windows.Forms;
namespace Edusoft.Thu { public class F_Thu : Form { TextBox txtMa = new TextBox(); public string cs = "Data Source=may;Password=matkhau9";
  public void Luu() { if (txtMa.Text == "") { MessageBox.Show("Chua nhap ma"); return; } } static void Main() { new F_Thu().Luu(); } } }
'@ | Set-Content -Encoding utf8 "$d\a.cs"
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /r:System.Windows.Forms.dll /out:"$d\Edusoft.NET.exe" "$d\a.cs"
if ($LASTEXITCODE) { exit 1 }
$env:THU_D = $d
python -c "import os,ilspy; d=os.environ['THU_D']; ilspy.tai(d); r=ilspy.dich(d, d+'/Edusoft.NET.exe', 'F_Thu'); print(r['ma']); assert 'Chua nhap ma' in r['ma'] and 'matkhau9' not in r['ma'] and r['che']==1; print(ilspy.co_sua(d, d+'/Edusoft.NET.exe', ['F_Thu'], ['Chua nhap ma'])['ket_luan'])"
exit $LASTEXITCODE
