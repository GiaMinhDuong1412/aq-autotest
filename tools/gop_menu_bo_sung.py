#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ghép danh sách menu bổ sung (rút từ các case ACS) vào web/edusoft-catalog.json.

  python tools/gop_menu_bo_sung.py <menu_bo_sung.json> [--json web/edusoft-catalog.json]

Đầu vào: [{ma, ten, duong_dan "A / B / C", lop [..], nguon "FORMXULY" | "chữ trong case", so_case, gan_nhat}].
Giữ nguyên menu đã có (so theo đường dẫn, bỏ khác biệt khoảng trắng / dấu chấm cuối); menu đã có mà thiếu lớp màn hình thì điền lớp.
Menu mới: bs = 1; nguồn "chữ trong case" thêm xn = 1 (cần xác nhận tên). Chạy lại sau mỗi lần sinh lại danh mục (lap_danh_muc.py)."""
import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from plan_rules import _kd  # noqa: E402


def gop(cat, them):
    menus, co = cat["menus"], {}
    for m in menus:
        co.setdefault(_kd(m["path"]), m)
    theo_lop, ph_dau = {}, collections.defaultdict(collections.Counter)
    for m in menus:
        if m.get("lop"):
            theo_lop.setdefault(m["lop"].split(".")[-1], m)
        seg = _kd(m["path"]).split("/")
        for i in range(1, len(seg)):
            ph_dau["/".join(seg[:i])][m["ph"]] += 1
    moi = dien = 0
    for x in them:
        k, lop = _kd(x["duong_dan"]), [str(v).split(",")[0].strip() for v in x.get("lop") or []]
        m = co.get(k)
        if m:
            if lop and not m.get("lop"):
                m["lop"] = lop[0]
                dien += 1
            continue
        seg = k.split("/")
        ph = next((ph_dau["/".join(seg[:i])].most_common(1)[0][0] for i in range(len(seg) - 1, 0, -1) if ph_dau.get("/".join(seg[:i]))), "KHAC")
        cu = theo_lop.get(lop[0].split(".")[-1]) if lop else None
        m = {"ma": x.get("ma") or "", "ph": cu["ph"] if cu else ph, "path": "/ ".join(p.strip() for p in x["duong_dan"].split(" / ")), "lop": lop[0] if lop else "", "p1": "",
             "views": list(cu.get("views") or []) if cu else [], "doan": False, "bs": 1}
        if len(lop) > 1:
            m["lop2"] = lop[1:]
        if x.get("nguon") != "FORMXULY":
            m["xn"] = 1
        fm = (cu or {}).get("fm") or (lop[0] if lop and lop[0] in cat.get("forms", {}) else "")
        if fm:
            m["fm"] = fm
        menus.append(m)
        co[k] = m
        moi += 1
    return moi, dien


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("nguon")
    ap.add_argument("--json", default=str(ROOT / "web" / "edusoft-catalog.json"))
    a = ap.parse_args()
    f = Path(a.json)
    cat = json.loads(f.read_text("utf-8"))
    n0 = len(cat["menus"])
    moi, dien = gop(cat, json.loads(Path(a.nguon).read_text("utf-8")))
    f.write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Menu: %d → %d (thêm %d, trong đó %d cần xác nhận; điền lớp cho %d menu)" % (n0, len(cat["menus"]), moi, sum(1 for m in cat["menus"] if m.get("xn")), dien))
