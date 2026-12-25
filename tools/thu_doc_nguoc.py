# -*- coding: utf-8 -*-
"""Thử doc_nguoc.py trên một DLL mẫu tự viết (form Mã sinh viên / Lớp học phần / Lưu, có một chuỗi kết nối giả phải bị bỏ).   python tools/thu_doc_nguoc.py"""
import base64, json, sys, tempfile, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import doc_nguoc as D  # noqa: E402

DLL = """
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
3+
"""
d = Path(tempfile.mkdtemp())
(d / "Edusoft.SMS.dll").write_bytes(zlib.decompress(base64.b64decode(DLL)))
(d / "Edusoft.NET.exe").write_bytes(b"MZ khong phai .NET")
(d / "DevExpress.Data.dll").write_bytes(b"MZ")
(d / "client.config").write_text("password=1")
r = D.doc_thu_muc(d / "Edusoft.NET.exe")
f = r["forms"].get("Edusoft.SMS.UCT_SinhVien") or {}
loi = []
for ten, ok in (("nhãn đứng trái ô", ["txtMaSV", "chữ", "Mã sinh viên"] in f.get("o", [])), ("nhãn layout", ["lkLop", "chọn", "Lớp học phần"] in f.get("o", [])),
                ("nút", f.get("nut") == [["btnLuu", "Lưu"]]), ("cột", f.get("cot") == [["Điểm tổng kết", "DiemTK"]]), ("tiêu đề", f.get("td") == "Danh sách sinh viên"),
                ("loại nút", all(D.RE_NUT.search(x) for x in ("SimpleButton", "BarButtonItem", "ToolStripMenuItem", "ToolStripButton", "LinkLabel", "Button", "AQButton"))
                 and not any(D.RE_NUT.search(x) for x in ("RadioButton", "AQRadioButton", "ButtonEdit", "AQButtonEdit", "ToolStripSeparator", "TextEdit"))), ("chữ tạm", D.RE_TAM.match("button3") and not D.RE_TAM.match("Lưu")),
                ("loại điều khiển của AQ", all(next((l for rx, l in D.LOAI if D.re.search(rx, k, D.re.I)), None) == x for k, x in (
                    ("AQLockUpEdit", "chọn"), ("AQComboLockUp", "chọn"), ("UC_ComboxChonTuDien", "chọn"), ("AQCheckListBox", "chọn"), ("RangeDateControl", "ngày"), ("AQDateTimePicker", "ngày"),
                    ("UHocKy", "học kỳ"), ("AQCheckBox", "tick"), ("AQSpinEdit", "số"), ("AQTextBox", "chữ"), ("AQButtonEdit", "nút …"), ("AQRichTextBox", "nhiều dòng"), ("AQRadioButtonWin", "chọn 1")))
                 and D.RE_LUOI.search("SourceViewBase") and D.RE_COT.search("DataGridViewTextBoxColumn")),
                ("câu báo", f.get("tb") == ["Mã sinh viên không được để trống"]), ("không lộ chuỗi kết nối", "Password" not in json.dumps(r)),
                ("đọc lại dùng bản nhớ", D.doc_thu_muc(d / "Edusoft.NET.exe", r)["files"] == r["files"]),
                ("cách đọc cũ thì đọc lại", D.doc_thu_muc(d / "Edusoft.NET.exe", {"files": [dict(x, key=x["key"].split("-", 1)[1]) for x in r["files"]], "forms": {}})["forms"] == r["forms"]),
                ("ô trong khung con", D.so_sanh({"forms": {"A.F": {"o": [], "nut": []}, "A.Con": {"o": [["txtX", "chữ", ""]], "nut": []}}}, {"forms": {"A.F": {"o": [["txtX", "chữ", "X"]], "nut": [], "con": ["Con"]}}})["khac"] == []),
                ("so với source", D.so_sanh(r, {"forms": {"Edusoft.SMS.UCT_SinhVien": {"o": [["txtMaSV", "chữ", "Mã"], ["txtCu", "chữ", "Cũ"]], "nut": []}}})["khac"][0]["bot"] == [["txtCu", "Cũ", "o"]])):
    if not ok:
        loi.append(ten)
print("Thử đọc ngược DLL: " + ("lỗi: " + ", ".join(loi) + "\n" + json.dumps(f, ensure_ascii=False) if loi else "OK"))
sys.exit(1 if loi else 0)
