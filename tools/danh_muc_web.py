#!/usr/bin/env python3
"""Đọc component của trang web AQTech từ source → web/web-catalog.json: mỗi trang có đường dẫn, tiêu đề, ô nhập, nút, cột bảng, tab.

  python tools/danh_muc_web.py <thư mục source> [--ra web/web-catalog.json]

<thư mục source> gồm các thư mục con tải từ TFS (tools/tai_source.py):  netweb_projects_web-main/…  (Angular – Netweb SV/GV)
và  apps_gam/…, apps_ims/…  (Next.js – các app web mới). Chỉ ghi NHÃN hiện trên màn hình và khoá ô, không chép source.
Bộ test web (kit/aqrun.py – lệnh web_…) và trang Test case ACS dùng danh mục này để biết trang nào có ô / nút gì.
"""
import argparse
import html
import json
import os
import re
import sys

SP = {"netweb_projects_web-main": "Netweb SV / GV", "netweb_projects_web-admin": "Netweb quản trị", "netweb_projects_web-logon": "Netweb đăng nhập"}
VI = re.compile(r"[a-zà-ỹđA-ZÀ-Ỹ]", re.I)


def doc(p):
    try:
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def sach(t):
    t = re.sub(r"<[^>]*>", " ", t)
    t = html.unescape(re.sub(r"\s+", " ", t)).strip(" :*")
    return t if 1 < len(t) <= 80 and VI.search(t) and not re.search(r"[{}=;]|=>|\b(true|false|null|undefined|return)\b", t) else ""


def them(ds, x):
    if x and (x[0] if isinstance(x, list) else x) and x not in ds:
        ds.append(x)


# ------------------------------------------------------------------ Angular (Netweb)
def doc_msg(goc):
    m = {}
    for r, _, fs in os.walk(goc):
        for f in fs:
            if f.endswith("msg.ts"):
                s = doc(os.path.join(r, f))
                for k, a in re.findall(r"\bget\s+([A-Z]\w+)\(\)[^\n]*?tiengViet\w*\s*\|\|\s*'([^'\n]*)'", s):
                    m.setdefault(k, a)
                for k, _, a in re.findall(r"\b([A-Z][A-Z0-9_]+)\s*[:=]\s*(['\"`])(.*?)\2", s):
                    m.setdefault(k, a)
    return m


def html_ng(s, msg):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    return re.sub(r"\{\{\s*(?:this\.)?msg\w*\??\.(\w+)[^}]*\}\}", lambda m: msg.get(m.group(1), ""), s)


def ngan(s, msg):
    """Template Angular → {o, nut, cot, tab, td}."""
    s = html_ng(s, msg)
    out = {"td": "", "o": [], "nut": [], "cot": [], "tab": []}
    m = re.search(r'class="[^"]*card-header[^"]*"[^>]*>(.*?)</div>', s, re.S)
    out["td"] = sach(re.sub(r"\{\{.*?\}\}", "", m.group(1))) if m else ""
    for x in re.findall(r"<button\b[^>]*>(.*?)</button>|<a\b[^>]*\bbtn\b[^>]*>(.*?)</a>", s, re.S):
        them(out["nut"], sach(re.sub(r"\{\{.*?\}\}", "", x[0] or x[1])))
    for x in re.findall(r"<th\b[^>]*>(.*?)</th>", s, re.S):
        them(out["cot"], sach(re.sub(r"\{\{.*?\}\}", "", x)))
    for x in re.findall(r"<(?:mat-tab|ngb-tab|p-tabPanel)\b[^>]*(?:label|title|header)=\"([^\"]+)\"", s):
        them(out["tab"], sach(x))
    vt = 0
    for m in re.finditer(r"<(input|select|textarea|ng-select|mat-select|p-calendar|p-dropdown|ngx-editor)\b([^>]*)>", s, re.S):
        a = dict(re.findall(r"[\[(]*([\w-]+)[\])]*\s*=\s*\"([^\"]*)\"", m.group(2)))
        if a.get("type") in ("hidden", "submit", "button"):
            continue
        khoa = a.get("formControlName") or a.get("name") or a.get("id") or a.get("ngModel") or ""
        nhan = a.get("placeholder") or a.get("title") or a.get("aria-label") or ""
        if not nhan:                                           # <label> gần nhất phía trên
            lb = re.findall(r"<label\b[^>]*>(.*?)</label>", s[max(vt, m.start() - 700):m.start()], re.S)
            nhan = lb[-1] if lb else ""
        vt = m.end()
        nhan = sach(re.sub(r"\{\{.*?\}\}", "", nhan)) or ""
        kieu = "tick" if a.get("type") in ("checkbox", "radio") else "chọn" if "select" in m.group(1) or "dropdown" in m.group(1) else "ngày" if a.get("type") == "date" or "calendar" in m.group(1) else "ô"
        if nhan or (khoa and re.match(r"^[\w.\-]+$", khoa)):
            them(out["o"], [nhan, kieu, khoa if re.match(r"^[\w.\-]+$", khoa) else ""])
    return out


def angular(goc, ten, msg):
    src = os.path.join(goc, "src") if os.path.isdir(os.path.join(goc, "src")) else goc
    ds, theo_sel, theo_lop = [], {}, {}
    tep = {}
    for r, _, fs in os.walk(src):
        for f in fs:
            if f.endswith(".ts"):
                p = os.path.join(r, f)
                tep[os.path.normpath(p)] = doc(p)
    for p, s in tep.items():
        m = re.search(r"@Component\(\{(.*?)\}\)\s*export class (\w+)", s, re.S)
        if not m:
            continue
        sel = re.search(r"selector:\s*['\"]([^'\"]+)", m.group(1))
        tu = re.search(r"templateUrl:\s*['\"]([^'\"]+)", m.group(1))
        c = {"lop": m.group(2), "html": os.path.normpath(os.path.join(os.path.dirname(p), tu.group(1))) if tu else "", "src": os.path.relpath(p, src).replace("\\", "/")}
        theo_lop[c["lop"]] = c
        if sel:
            theo_sel[sel.group(1)] = c

    def ghi(url, c, sau=0):
        s = doc(c["html"])
        x = ngan(s, msg)
        if sau < 2:                                            # thành phần con nằm trong trang
            for t in dict.fromkeys(re.findall(r"<(app-[\w-]+)", s)):
                k = theo_sel.get(t)
                if k and k is not c:
                    y = ngan(doc(k["html"]), msg)
                    for n in ("o", "nut", "cot", "tab"):
                        for v in y[n]:
                            them(x[n], v)
        if x["o"] or x["nut"] or x["cot"]:
            ds.append(dict(x, url=url, src=os.path.dirname(c["src"]), lop=c["lop"]))

    def di(p, tien, sau=0):
        s = re.sub(r"(?m)^\s*//.*$", "", tep.get(p, ""))
        for m in re.finditer(r"path:\s*['\"]([^'\"]*)['\"]((?:(?!path:\s*['\"]).){0,700})", s, re.S):
            url = "/".join(x for x in (tien, m.group(1)) if x)
            c = re.search(r"\bcomponent:\s*(\w+)", m.group(2))
            i = re.search(r"import\(\s*['\"]([^'\"]+)", m.group(2))
            if c and c.group(1) in theo_lop:
                ghi("#/" + url, theo_lop[c.group(1)])
            elif i and sau < 4:
                b = os.path.normpath(os.path.join(os.path.dirname(p), i.group(1)))
                q = [x for x in (b.replace(".module", "-routing.module") + ".ts", b.replace(".module", ".routing") + ".ts", b + ".ts") if x in tep]
                q = [x for x in q if re.search(r"path:\s*['\"]", tep[x])]
                if q:
                    di(q[0], url, sau + 1)
                else:                                          # module chỉ có một component
                    th = os.path.dirname(b)
                    cc = [x for x in theo_lop.values() if os.path.dirname(os.path.join(src, x["src"])).startswith(th)]
                    if cc:
                        ghi("#/" + url, min(cc, key=lambda x: len(x["src"])))
    for p in tep:
        if p.replace("\\", "/").endswith("app/app-routing.module.ts"):
            di(p, "")
    # trang chính home/:id chọn component theo mã chức năng: <app-xxx *ngIf="id === 'ma'">, ngSwitchCase="'ma'"
    for p in [x["html"] for x in theo_lop.values() if x["lop"] == "HomeComponent"]:
        s = doc(p)
        for m in re.finditer(r"<(app-[\w-]+)\b([^>]*)>", s):
            k = theo_sel.get(m.group(1))
            ma = re.search(r"\*ng(?:If|SwitchCase)=\"[^\"]*?'([\w-]+)'", m.group(2))
            if not ma:                                         # điều kiện đặt ở thẻ bọc ngoài
                tr = re.findall(r"\*ng(?:If|SwitchCase)=\"[^\"]*?'([\w-]+)'", s[max(0, m.start() - 260):m.start()])
                ma = tr[-1] if tr else ""
            else:
                ma = ma.group(1)
            if k and ma:
                ghi("#/home/" + ma, k)
    out, co = [], set()
    for x in ds:
        if (x["url"], x["lop"]) not in co:
            co.add((x["url"], x["lop"]))
            out.append(dict(x, sp=ten))
    return out


# ------------------------------------------------------------------ Next.js (AQNewWeb)
def tsx(s):
    s = re.sub(r"\{/\*.*?\*/\}|/\*.*?\*/|(?<!:)//[^\n]*", "", s, flags=re.S)
    out = {"td": "", "o": [], "nut": [], "cot": [], "tab": []}
    m = re.search(r"<Title\b[^>]*>(.*?)</Title>", s, re.S)
    out["td"] = sach(m.group(1)) if m else ""
    for m in re.finditer(r"<(\w*(?:Button|ActionIcon|Tooltip)\w*)\b((?:[^>\"'{]|\"[^\"]*\"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\})*)>(.{0,160}?)</\1>", s, re.S):
        t = re.search(r"\blabel=[{]?[\"']([^\"']+)", m.group(2))
        them(out["nut"], sach(t.group(1)) if t and m.group(1) != "Button" else sach(re.sub(r"\{.*?\}", "", m.group(3), flags=re.S)))
    for m in re.finditer(r"<(\w*(?:Input|Select|Textarea|Picker|Checkbox|Radio|Switch|Autocomplete)\w*)\b((?:[^>\"'{]|\"[^\"]*\"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\})*)>", s, re.S):
        a = {k: v for k, v in re.findall(r"\b(label|placeholder|name|aria-label)=[{]?[\"']([^\"']+)", m.group(2))}
        g = re.search(r"getInputProps\(\s*['\"]([\w.]+)", m.group(2))
        n = sach(a.get("label") or a.get("aria-label") or a.get("placeholder") or "")
        k = m.group(1)
        kieu = "chọn" if "Select" in k or "Auto" in k else "ngày" if "Picker" in k or "Date" in k else "tick" if re.search("Checkbox|Radio|Switch", k) else "ô"
        if n:
            them(out["o"], [n, kieu, a.get("name") or (g.group(1) if g else "")])
    for x in re.findall(r"\bheader:\s*['\"]([^'\"]+)|<Table\.Th\b[^>]*>(.*?)</Table\.Th>|<th\b[^>]*>(.*?)</th>", s, re.S):
        them(out["cot"], sach(re.sub(r"\{.*?\}", "", next((y for y in x if y), ""), flags=re.S)))
    for x in re.findall(r"<Tabs\.Tab\b[^>]*>(.*?)</Tabs\.Tab>", s, re.S):
        them(out["tab"], sach(re.sub(r"\{.*?\}", "", x, flags=re.S)))
    return out


def next_js(goc, ten):
    src = os.path.join(goc, "src") if os.path.isdir(os.path.join(goc, "src")) else goc
    tep = {}
    for r, _, fs in os.walk(src):
        for f in fs:
            if f.endswith((".tsx", ".ts")) and not f.endswith((".test.tsx", ".d.ts", ".stories.tsx")):
                p = os.path.normpath(os.path.join(r, f))
                tep[p] = doc(p)
    menu = {}
    for s in tep.values():
        for a, b in re.findall(r"label:\s*['\"]([^'\"]+)['\"](?:(?!label:).){0,300}?\b(?:link|href|path|url):\s*['\"](/[^'\"]*)", s, re.S):
            menu.setdefault(b.rstrip("/"), a)

    def tim(tu, p):
        b = os.path.join(src, tu[2:]) if tu.startswith("@/") else os.path.join(os.path.dirname(p), tu) if tu.startswith(".") else None
        if not b:
            return None
        b = os.path.normpath(b)
        return next((x for x in (b + ".tsx", os.path.join(b, "index.tsx"), os.path.join(b, "index.ts"), b + ".ts") if x in tep), None)

    out = []
    for p in tep:
        q = p.replace("\\", "/")
        m = re.search(r"/app/(.*?)/?page\.tsx$", q)
        if not m:
            continue
        url = "/" + "/".join(x for x in m.group(1).split("/") if x and not re.match(r"^\(.*\)$|^@", x))
        x = {"td": "", "o": [], "nut": [], "cot": [], "tab": []}
        qua, hang, noi = set(), [(p, 0)], ""
        while hang and len(qua) < 70:
            f, sau = hang.pop(0)
            if f in qua:
                continue
            qua.add(f)
            fq = f.replace("\\", "/")
            if not noi and "/features/" in fq:
                noi = "features/" + os.path.dirname(fq.split("/features/")[1])
            if f.endswith(".tsx"):
                y = tsx(tep[f])
                x["td"] = x["td"] or y["td"]
                for n in ("o", "nut", "cot", "tab"):
                    for v in y[n]:
                        them(x[n], v)
            if sau < 5:
                for tu in re.findall(r"from\s+['\"]([^'\"]+)|import\(\s*['\"]([^'\"]+)", tep[f]):
                    t = tim(tu[0] or tu[1], f)
                    if t and not re.search(r"/(layout|providers|stores|icons|configs|APIs)/", t.replace("\\", "/")):
                        hang.append((t, sau + 1))
        if x["o"] or x["nut"] or x["cot"]:
            x["td"] = menu.get(url.rstrip("/")) or x["td"]
            out.append(dict(x, url=url, src=noi, sp=ten))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("nguon")
    ap.add_argument("--ra", default="web/web-catalog.json")
    a = ap.parse_args()
    msg = doc_msg(a.nguon)
    tat = []
    for d in sorted(os.listdir(a.nguon)):
        g = os.path.join(a.nguon, d)
        if d in SP:
            r = angular(g, d.replace("netweb_projects_", ""), msg)
        elif d.startswith("apps_"):
            r = next_js(g, d[5:])
        else:
            continue
        print("%-12s %4d trang · ô %d · nút %d · cột %d · có tiêu đề %d" % (d.split("_")[-1], len(r), *(sum(len(x[k]) for x in r) for k in ("o", "nut", "cot")), sum(bool(x["td"]) for x in r)))
        tat += r
    for x in tat:
        x.pop("lop", None)
        for k in ("o", "nut", "cot", "tab"):
            x[k] = x[k][:60]
            if not x[k]:
                del x[k]
    with open(a.ra, "w", encoding="utf-8") as f:
        json.dump({"ver": 1, "sp": dict({d.replace("netweb_projects_", ""): t for d, t in SP.items()}), "trang": tat}, f, ensure_ascii=False, separators=(",", ":"))
    print("Ghi %s: %d trang (%d KB)" % (a.ra, len(tat), os.path.getsize(a.ra) // 1024))


if __name__ == "__main__":
    sys.exit(main())
