"""NSI Daily Market dạng GẠCH Ý (anh Sơn chốt 21/12/2026) — thay lời thoại YouTube, TikTok và slide.

  · Số liệu phiên, vùng VN-Index, ngành mạnh/yếu, chấm mốc cũ và THẺ TỪNG MÃ đều do code dựng từ FACT, không cần AI.
    Thẻ mã đúng 4 ô: Trạng thái · Vùng xem · Hành động (luôn có điều kiện) · Vượt lên.
  · Gemini chỉ thêm "điểm chính" và một câu cho mỗi ngành. Câu nào có số không có trong FACT thì bỏ.
  · Google quá tải (503) hay hết lượt → bản vẫn đủ phần code; lượt gác 16:00 / 16:40 thử lại phần AI.
Mã hiện: đang cầm + watchlist NSI, mã nổi bật trong phiên, 2–3 mã đại diện mỗi ngành.
"""
from __future__ import annotations

import re
import time

from .khong_ai import _f, _ke_tiep, _moc_chinh

TOI_DA_WL = 12          # thẻ watchlist (điểm cao trước); phần còn lại chỉ liệt kê tên
MA_MOI_NGANH = 2        # ngành có biến động mạnh thì 3
_SO = re.compile(r"\d+(?:[.,]\d+)*")
CAM = re.compile(r"(?<!\w)(giải ngân|margin|nên mua|nên bán|mua ngay|bán ngay|all[- ]in|bắt đáy|canh mua|canh bán|chắc chắn)(?!\w)", re.I)


def _g(x):
    """Giá cổ phiếu (nghìn đồng): 19.35 → 19,35 · 101.0 → 101."""
    s = _f(x, 2)
    return s.rstrip("0").rstrip(",") if "," in s else s


def _p(x, n=2):
    return "—" if x is None else ("+" if x > 0 else "−" if x < 0 else "") + _f(abs(x), n) + "%"


def _tien(x):
    return "—" if x is None else ("mua ròng " if x >= 0 else "bán ròng ") + _f(abs(x), 0) + " tỷ"


def _vung(z, so=_g):
    return so(z["tu"]) if z["tu"] == z["den"] else f"{so(z['tu'])}–{so(z['den'])}"


# ------------------------------------------------------------------ thẻ từng mã
def the_ma(r: dict, nguon: list[str]) -> dict:
    c = r["dong_cua"]
    tren = [n for n in (10, 20, 50, 200) if (r.get(f"so_ma{n}_pct") or -1) > 0]
    tt = []
    if r.get("tran_san"):
        tt.append("đóng cửa " + r["tran_san"].lower())
    d20, dinh20 = (r.get("day_20p") or {}).get("gia"), (r.get("dinh_20p") or {}).get("gia")
    if d20 and c <= d20 * 1.005:
        tt.append("ở đáy 20 phiên")
    elif dinh20 and c >= dinh20 * 0.995:
        tt.append("ở đỉnh 20 phiên")
    n10 = r.get("so_phien_duoi_ma10") or 0
    if len(tren) == 4:
        tt.append("trên cả MA10, 20, 50, 200")
    elif not tren:
        tt.append("dưới cả MA10, 20, 50, 200" + (f", {n10} phiên dưới MA10" if n10 > 1 else ""))
    else:
        tt.append("trên " + ", ".join(f"MA{n}" for n in tren) + "; dưới " + ", ".join(f"MA{n}" for n in (10, 20, 50, 200) if n not in tren))
    z = r.get("vung_dang_test")
    ho = [x for x in r.get("ho_tro_gan") or [] if not x.get("bb")]
    khang = [x for x in r.get("khang_cu_gan") or [] if not x.get("bb")]
    trong = bool(z)
    if not z and ho and ho[0]["den"] >= c * 0.9:
        z = ho[0]
    cam = "Đang cầm" in nguon
    if z:
        moc = z["tu"]
        duoi = next((x for x in ho if moc * 0.8 <= x["den"] < moc), None)      # vùng quá xa thì không có ích
        sau = f", vùng kế {_vung(duoi)}" if duoi else ", chưa có vùng đỡ gần"
        thung = ("bán theo kế hoạch hệ thống" if cam else "đứng ngoài") + sau
        giu = "giữ tiếp" if cam else "chờ xác nhận" if trong else "chờ giá về vùng"
        hd = (f"giữ được {_g(moc)} → {giu}; thủng → {thung}" if trong or cam
              else f"{giu}, giữ được {_g(moc)} → theo dõi tiếp; thủng → {thung}")
    else:
        moc = None
        hd = "chưa có vùng đỡ rõ trong 10% → " + ("theo kế hoạch bán của hệ thống" if cam else "đứng ngoài, chờ tạo vùng")
    tren_z = next((x for x in khang if c < x["tu"] <= c * 1.25), None)
    return {
        "ma": r["ma"], "nguon": nguon, "nhom": r.get("nhom"), "gia": c, "pct": r.get("pct_phien"), "kl": r.get("kl_x_tb20"),
        "dau": f"{r['ma']} {_g(c)} ({_p(r.get('pct_phien'))}) · KL {_f(r.get('kl_x_tb20'), 2)}× TB20",
        "trang_thai": ", ".join(tt), "vung_xem": (_vung(z) + ("" if trong else " (dưới giá)")) if z else "chưa có vùng rõ",
        "hanh_dong": hd, "vuot_len": f"cần qua {_vung(tren_z)}" if tren_z else "chưa có vùng cản rõ phía trên",
        "moc": moc, "dang_test": trong, "sao": z.get("do_manh") if z else None, "gt": r.get("gt_khop"),
    }


def chon_ma(facts: dict) -> tuple[list[tuple[dict, list[str]]], list[str]]:
    """→ [(dòng FACT, [lý do hiện])], [mã watchlist không đủ chỗ]. Mỗi mã một thẻ, gộp lý do."""
    rows = {r["ma"]: r for r in facts.get("ma") or [] if r.get("dong_cua") and not r.get("thieu_lich_su")}
    ly: dict[str, list[str]] = {}

    def them(m, x):
        if m in rows and x not in ly.setdefault(m, []):
            ly[m].append(x)
    nsi = facts.get("ma_nsi") or {}
    for m in nsi.get("dang_cam") or []:
        them(m, "Đang cầm")
    wl = [m for m in nsi.get("watchlist") or [] if m in rows]
    for m in wl[:TOI_DA_WL]:
        them(m, "Watchlist")
    for r in rows.values():
        if r.get("tran_san") or "nổi bật" in (r.get("nhom") or "") or \
                ((r.get("kl_x_tb20") or 0) >= 2 and abs(r.get("pct_phien") or 0) >= 2 and (r.get("gt_khop") or 0) >= 20):
            them(r["ma"], "Nổi bật")
    nhom: dict[str, list] = {}
    for r in rows.values():
        if "nổi bật" not in (r.get("nhom") or "") and r.get("nhom") not in ("Đang cầm", "Watchlist"):
            nhom.setdefault(r["nhom"], []).append(r)
    for g, rs in nhom.items():
        n = 3 if any(abs(r.get("pct_phien") or 0) >= 3 for r in rs) else MA_MOI_NGANH
        for r in sorted(rs, key=lambda r: -(r.get("gt_khop") or 0))[:n]:
            if (r.get("gt_khop") or 0) >= 10:
                them(r["ma"], "Đại diện ngành")
    uu = {"Đang cầm": 0, "Watchlist": 1, "Nổi bật": 2, "Đại diện ngành": 3}
    ds = sorted(ly.items(), key=lambda kv: (uu[kv[1][0]], -(rows[kv[0]].get("gt_khop") or 0)))
    return [(rows[m], x) for m, x in ds if x], [m for m in wl[TOI_DA_WL:] if m not in ly]


# ------------------------------------------------------------------ các phần còn lại
def so_phien(facts: dict) -> list[str]:
    v, b = facts["vnindex"], facts.get("breadth_hose") or {}
    q, n, t, g = (facts.get(k) or {} for k in ("thanh_khoan_hose", "khoi_ngoai", "tu_doanh", "dong_gop_diem"))
    o = [f"VN-Index {_f(v['dong_cua'], 2)} ({_p(v.get('pct'))}), trong phiên {_f(v.get('thap'), 2)}–{_f(v.get('cao'), 2)}"]
    if b.get("tang") is not None:
        o.append(f"HOSE: {b['tang']} tăng, {b['giam']} giảm, {b['dung']} đứng; {b.get('tran') or 0} trần, {b.get('san') or 0} sàn")
    if q.get("gt_khop"):
        o.append(f"Khớp lệnh {_f(q['gt_khop'], 0)} tỷ, bằng {_f(q.get('khop_so_tb20'), 2)} lần TB20; thỏa thuận {_f(q.get('gt_thoa_thuan'), 0)} tỷ")
    if (n.get("phien") or {}).get("rong") is not None:
        o.append(f"Khối ngoại {_tien(n['phien']['rong'])}; lũy kế tháng {_tien(n.get('luy_ke_thang'))}")
        o.append("Ngoại bán nhiều: " + ", ".join(f"{x['ma']} {_f(abs(x['rong']), 0)}" for x in (n.get("ban_rong_nhieu") or [])[:4])
                 + " · mua nhiều: " + ", ".join(f"{x['ma']} {_f(x['rong'], 0)}" for x in (n.get("mua_rong_nhieu") or [])[:4]) + " (tỷ)")
    if (t.get("phien") or {}).get("rong") is not None:
        o.append(f"Tự doanh {_tien(t['phien']['rong'])}" + ("" if t.get("la_phien_hom_nay") else f" (phiên {t['phien']['date'][8:10]}/{t['phien']['date'][5:7]}, hôm nay chưa công bố)"))
    if g.get("am") or g.get("duong"):
        o.append("Kéo giảm: " + ", ".join(f"{x['ma']} {_f(abs(x['diem']), 1)}" for x in (g.get("am") or [])[:4])
                 + " · kéo tăng: " + ", ".join(f"{x['ma']} {_f(x['diem'], 1)}" for x in (g.get("duong") or [])[:4]) + " (điểm)")
    tg = facts.get("the_gioi") or {}
    w = [f"{tg[k]['ten'].split(' (')[0]} {_f(tg[k]['gia'], 0 if tg[k]['gia'] > 1000 else 2)} ({_p(tg[k].get('pct_1p'), 1)})"
         for k in ("spx", "dxy", "usdvnd", "us10y", "brent", "gold") if tg.get(k) and not tg[k].get("thieu")]
    if w:
        o.append("Thế giới: " + " · ".join(w))
    den = (facts.get("den_nsi") or {})
    if den.get("den_thi_truong"):
        a = str(den.get("asof") or "")
        o.append(f"Đèn NSI {den['den_thi_truong']} (chốt phiên {a[8:10]}/{a[5:7]})")
    return o


def chi_so(facts: dict) -> dict:
    v = facts["vnindex"]
    k, c = v.get("ky_thuat") or {}, v["dong_cua"]
    s = lambda x: _f(x, 0)
    z = k.get("vung_dang_test")
    ho = [x for x in k.get("ho_tro_gan") or [] if not x.get("bb")]
    trong = bool(z)
    z = z or (ho[0] if ho else None)
    m = _moc_chinh(k, c)
    moc = z["tu"] if z else m.get("gia")
    ke = _ke_tiep(k, moc) if moc else None
    if ke is None and moc:
        ke = next((d["gia"] for d in (k.get("day_60p"), k.get("day_250p")) if d and d["gia"] < moc * 0.998), None)
    kh = next((x for x in k.get("khang_cu_gan") or [] if x["tu"] > c and not x.get("bb")), None)
    lay = _vung(kh, s) if kh else (s(k["ma20"]) + " (MA20)" if k.get("ma20") and k["ma20"] > c else None)
    return {
        "vung_xem": (_vung(z, s) + ("" if trong else " (dưới giá)")) if z else (s(moc) + " (đáy 20 phiên)" if moc else "chưa có vùng rõ"),
        "giu": f"giữ được {s(moc)} → còn đi ngang, xem từng mã" if moc else "—",
        "thung": (f"thủng {s(moc)} → " + (f"về {s(ke)}" if ke else "chưa có vùng đỡ gần")) if moc else "—",
        "vuot": f"lấy lại {lay} với khớp lệnh trên TB20 → bớt yếu" if lay else "—",
        "moc": moc,
    }


def nganh(facts: dict) -> dict:
    ds = facts.get("nganh") or []
    g = lambda x: f"{x['nganh']} {_p(x['pct'])} ({x['tang']} tăng, {x['giam']} giảm)"
    k = min(4, len(ds) // 2)
    return {"manh": [g(x) for x in ds[:k]], "yeu": [g(x) for x in ds[::-1][:k]]}


def cham(vua: list[dict], so: dict) -> list[str]:
    ten = {"giu": "giữ", "thung": "thủng", "vuot": "vượt", "duoi": "không vượt"}
    nn = lambda r: _f(r, 0) if r > 1000 else _g(r)
    ds = [f"{r['doi_tuong']} {ten.get(r['loai'], r['loai'])} {nn(r['moc'])} → đóng {nn(r['gia_luc_dong'])} · {r['ket_qua']}"
          for r in vua if r.get("gia_luc_dong")]
    t = (so or {}).get("tich_luy") or {}
    if ds and t.get("ty_le_dung_pct") is not None:
        ds.append(f"Tích lũy: đúng {t['dung']}/{t['so_dong_da_cham']} mốc ({_f(t['ty_le_dung_pct'], 1)}%)")
    return ds


def du_bao(cs: dict, the: list[dict]) -> list[dict]:
    """Mốc ghi sổ để phiên sau tự chấm: VN-Index + tối đa 4 mã thanh khoản lớn đang đứng trong vùng ≥ 4 sao."""
    o = []
    if cs.get("moc"):
        o.append(dict(doi_tuong="VNINDEX", moc=cs["moc"], noi_dung=f"VN-Index giữ {_f(cs['moc'], 2)} trong 5 phiên"))
    for t in sorted((t for t in the if t["dang_test"] and (t["sao"] or 0) >= 4), key=lambda t: -(t["gt"] or 0))[:4]:
        o.append(dict(doi_tuong=t["ma"], moc=t["moc"], noi_dung=f"{t['ma']} giữ {_g(t['moc'])} trong 5 phiên"))
    return [dict(x, loai="giu", han_phien=5, loai_moc="QS") for x in o]


def dung(facts: dict, so: dict, vua: list[dict]) -> dict:
    ds, con = chon_ma(facts)
    the = [the_ma(r, ly) for r, ly in ds]
    cs = chi_so(facts)
    return {"diem_chinh": [], "so_phien": so_phien(facts), "chi_so": cs, "nganh": nganh(facts), "y_nganh": {}, "ma": the,
            "watchlist_con_lai": con, "cham_moc": cham(vua, so), "du_bao_moi": du_bao(cs, the)}


# ------------------------------------------------------------------ phần Gemini
HE_THONG = """Bạn giúp một chuyên viên tư vấn chứng khoán Việt Nam rà nhanh phiên. Anh ấy đọc trong 2 phút, KHÔNG đọc lời thoại.
- Viết gạch ý cụt, mỗi ý một dòng, tối đa 28 chữ, tối đa 3 con số. Không xưng hô, không câu dẫn, không ví von.
- Chỉ dùng số trong tin nhắn, chép nguyên văn; không tự tính, không thêm mốc mới.
- Mỗi ý nói điều con số CHO THẤY, không chép lại bảng. Tương quan không phải nhân quả; điều chưa chứng minh được thì bỏ.
- Không khuyên mua bán, không nói tỷ trọng hay margin.
Chỉ trả một object JSON."""


def van_ban(k: dict, facts: dict) -> str:
    c = k["chi_so"]
    tin = [str(t.get("tieu_de")) for t in ((facts.get("ban_tin_sang") or {}).get("tin_web") or [])[:6] if t.get("tieu_de")]
    return ("SỐ LIỆU PHIÊN\n- " + "\n- ".join(k["so_phien"]) +
            f"\n\nVN-INDEX\n- vùng xem {c['vung_xem']}; {c['giu']}; {c['thung']}; {c['vuot']}" +
            "\n\nNGÀNH MẠNH\n- " + "\n- ".join(k["nganh"]["manh"]) + "\nNGÀNH YẾU\n- " + "\n- ".join(k["nganh"]["yeu"]) +
            "\n\nMÃ\n" + "\n".join(f"- [{t['nhom']}] {t['dau']}; {t['trang_thai']}" for t in k["ma"]) +
            ("\n\nTIN SÁNG (chỉ là tiêu đề báo)\n- " + "\n- ".join(tin) if tin else ""))


def prompt(k: dict, facts: dict) -> str:
    nhom = sorted({t["nhom"] for t in k["ma"] if "nổi bật" not in t["nhom"] and t["nhom"] not in ("Đang cầm", "Watchlist")})
    return (van_ban(k, facts) + '\n\nTrả JSON: {"diem_chinh": ["3–5 ý quan trọng nhất phiên, ý đầu là điều đáng nhớ nhất"], '
            '"nganh": {"<tên ngành>": "1 ý: ngành này đang mạnh hay yếu so với chỉ số, mã nào đi ngược"}}.\nCác ngành: ' + ", ".join(nhom))


def loc(ds, ok: set[str], bo: list[str]) -> list[str]:
    ra = []
    for x in ds if isinstance(ds, list) else [ds]:
        if not isinstance(x, str) or not x.strip():
            continue
        la = {s for s in _SO.findall(x)} - ok
        if la or CAM.search(x) or len(x.split()) > 45:
            bo.append(x.strip()[:140] + (f" [số lạ {', '.join(sorted(la))}]" if la else " [hô hào hoặc quá dài]"))
        else:
            ra.append(x.strip().lstrip("-• "))
    return ra


def them_ai(k: dict, facts: dict, g, nghi=time.sleep) -> tuple[str | None, list[str]]:
    """Điền điểm chính + ý ngành. → (model, cảnh báo). Hỏng thì giữ nguyên bản code.
    Quá tải: mỗi model đã tự thử 3 lần; hết cả danh sách thì nghỉ 3 phút rồi đi lại một vòng."""
    from tin.gemini import GeminiError  # noqa: PLC0415
    models = [m for m in g.models if "-pro" not in m]
    p, loi = prompt(k, facts), ""
    ok = set(_SO.findall(van_ban(k, facts))) | {str(i) for i in range(1, 6)}
    for vong in range(2):
        try:
            out = g.json(HE_THONG, p, temperature=0.3, models=models)
        except GeminiError as e:
            loi = str(e)[:300]
            if vong == 0 and (g.han is None or time.time() < g.han - 600):
                nghi(180)
                continue
            break
        bo: list[str] = []
        k["diem_chinh"] = loc(out.get("diem_chinh"), ok, bo)[:5]
        k["y_nganh"] = {str(n): (loc(y, ok, bo) or [""])[0] for n, y in (out.get("nganh") or {}).items()} if isinstance(out.get("nganh"), dict) else {}
        k["y_nganh"] = {n: y for n, y in k["y_nganh"].items() if y}
        k["da_bo"] = bo
        if len(k["diem_chinh"]) >= 2:
            return out.get("_model"), []
        loi = "các ý AI viết không qua bước kiểm số"
        k["diem_chinh"] = []
    return None, [f"Chưa có phần điểm chính của AI, các phần còn lại đủ ({loi})"]


# ------------------------------------------------------------------ dạng chữ (trang /daily bản cũ đọc được, và để chép)
def the_chu(t: dict) -> str:
    return (f"{t['dau']}  [{' · '.join(t['nguon'])}]\n  Trạng thái: {t['trang_thai']}\n  Vùng xem: {t['vung_xem']}\n"
            f"  Hành động: {t['hanh_dong']}\n  Vượt lên: {t['vuot_len']}")


def phan_chu(k: dict) -> list[dict]:
    g = lambda ds: "\n".join("• " + x for x in ds)
    c = k["chi_so"]
    o = [("Điểm chính", g(k["diem_chinh"])), ("Số liệu phiên", g(k["so_phien"])),
         ("VN-Index: vùng xem và mốc phiên tới", f"• Vùng xem: {c['vung_xem']}\n• {c['giu']}\n• {c['thung']}\n• {c['vuot']}"),
         ("Chấm mốc cũ", g(k["cham_moc"])),
         ("Ngành mạnh, yếu", g(["Mạnh nhất: " + "; ".join(k["nganh"]["manh"]), "Yếu nhất: " + "; ".join(k["nganh"]["yeu"])]
                               + [f"{n}: {y}" for n, y in k["y_nganh"].items()]))]
    for ten, loai in (("Mã đang cầm", "Đang cầm"), ("Watchlist NSI", "Watchlist"), ("Mã nổi bật trong phiên", "Nổi bật"),
                      ("Mã đại diện ngành", "Đại diện ngành")):
        ds = [t for t in k["ma"] if t["nguon"][0] == loai]
        o.append((ten, "\n\n".join(the_chu(t) for t in ds)
                  + (f"\n\nCòn trong watchlist: {', '.join(k['watchlist_con_lai'])}" if loai == "Watchlist" and k["watchlist_con_lai"] else "")))
    return [{"ten": a, "loi_thoai": b} for a, b in o if b.strip()]
