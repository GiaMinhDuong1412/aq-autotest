# -*- coding: utf-8 -*-
"""Sửa nhãn ô trong danh mục màn hình theo VỊ TRÍ thật trên form (chạy sau gan_form_tay.py, trước lien_ket_view.py).
gan_form_tay.py ghép nhãn với ô theo thứ tự khai báo nên có form bị gán chéo ("Chọn môn học" ↔ "Chọn khóa học"): bộ test tìm nhầm ô.
Ở đây đọc toạ độ / dòng – cột trong *.Designer.cs của source rồi dùng chung cách ghép nhãn với doc_nguoc.py.

    python tools/nhan_theo_vi_tri.py <thư mục source> [--json web/edusoft-catalog.json] [--xem]"""
import argparse, collections, json, re, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import doc_nguoc as D  # noqa: E402

CHU = r'"(?:[^"\\]|\\.)*"'
MOI = re.compile(r"^this\.(\w+) = new ([\w.]+)\(")
GAN = re.compile(r"^this\.(?:(\w+)\.)?((?:Properties\.)?\w+) = ((?:%s)(?: ?\+ ?%s)*)$" % (CHU, CHU))
DIEM = re.compile(r"^this\.(\w+)\.(Location|Size) = new System\.Drawing\.(?:Point|Size)\((-?\d+), (-?\d+)\)$")
THEM = re.compile(r"^this\.(?:(\w+)\.)?Controls\.Add\(this\.(\w+)(?:, (\d+), (\d+))?\)$")
ITEM = re.compile(r"^this\.(\w+)\.Control = this\.(\w+)$")


KHOA = re.compile(r"^[A-Z0-9]+(_[A-Z0-9]+)+$")                    # khoá dịch (TU_NGAY…), không phải chữ hiện trên màn hình


def giong_id(nhan, ma):
    """Nhãn nói cùng thứ với tên điều khiển? ("Loại thời gian" ~ comLoaiThoiGian)"""
    x = unicodedata.normalize("NFD", nhan.lower().replace("đ", "d"))
    ts = re.findall(r"[a-z0-9]+", "".join(c for c in x if not unicodedata.combining(c)))
    return bool(ts) and "".join(ts) in re.sub(r"[^a-z0-9]", "", ma.lower())


def lenh_form(t):
    """Nội dung *.Designer.cs → danh sách gán như doc_nguoc.di_theo()"""
    i = t.find("void InitializeComponent()")
    if i < 0:
        return []
    than = re.sub(r"^\s*//.*$", "", t[i:], flags=re.M)
    kieu, ra = {}, []
    f = lambda x: ("f", x, kieu.get(x, ""))                       # noqa: E731
    for c in re.split(r";\s*\n", than[than.find("{") + 1:]):
        c = re.sub(r"\s+", " ", c).strip()
        m = MOI.match(c)
        if m:
            kieu[m[1]] = m[2]
            continue
        m = GAN.match(c)
        if m:
            try:
                ra.append((f(m[1]) if m[1] else ("f", "", ""), m[2], "".join(json.loads(x.replace("\\'", "'")) for x in re.findall(CHU, m[3]))))
            except ValueError:
                pass
            continue
        m = DIEM.match(c)
        if m:
            ra.append((f(m[1]), m[2], ("m", m[2], [int(m[3]), int(m[4])])))
            continue
        m = THEM.match(c)
        if m:
            ra.append((f(m[1]) if m[1] else ("f", "", ""), "Controls.()Add", [f(m[2]), int(m[3]), int(m[4])] if m[3] else f(m[2])))
            continue
        m = ITEM.match(c)
        if m:
            ra.append((f(m[1]), "Control", f(m[2])))
    return [x for x in ra if not x[0][1] or x[0][2]]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src")
    ap.add_argument("--json", default="web/edusoft-catalog.json")
    ap.add_argument("--xem", action="store_true", help="chỉ xem, không ghi")
    a = ap.parse_args()
    form = {}
    for p in Path(a.src).rglob("*.Designer.cs"):
        t = p.read_text("utf-8-sig", "replace")
        ns, cl = re.search(r"namespace\s+([\w.]+)", t), re.search(r"partial class (\w+)", t)
        if ns and cl:
            ds = lenh_form(t)
            if ds:
                form.setdefault(ns[1] + "." + cl[1], []).append(D.gom(ds)[1])
    cat = json.loads(Path(a.json).read_text("utf-8"))
    dem, doi = collections.Counter(), []
    for lop, f in cat["forms"].items():
        vt = {x[0]: x for x in (form.get(lop) or [[]])[0]}
        if not vt:
            dem["form không có file thiết kế"] += 1
            continue
        for x in f.get("o", []):
            y = vt.get(x[0])
            if not y or x[1] in ("đánh dấu", "lựa chọn"):          # ô đánh dấu / lựa chọn: chữ của chính nó
                continue
            cu, moi = D._sach(x[2]), "" if KHOA.match(y[2]) else y[2]
            if cu and giong_id(cu, x[0]) and not giong_id(moi, x[0]):
                dem["giữ"] += 1
            elif moi and moi.lower() != cu.lower():
                dem["sửa" if cu else "thêm"] += 1
                doi.append((lop, x[0], x[2], moi))
                x[2] = moi
            elif cu and not moi:                                   # vị trí không cho nhãn: nhãn đoán theo thứ tự không đáng tin
                dem["bỏ"] += 1
                doi.append((lop, x[0], x[2], ""))
                x[2] = ""
            elif cu:
                dem["giữ"] += 1
    if a.xem:
        for x in doi:
            print(" | ".join(x))
    else:
        Path(a.json).write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Đọc %d form thiết kế ·" % len(form), dict(dem))


if __name__ == "__main__":
    sys.exit(main())
