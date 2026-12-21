"""Thu gọn FACT của phiên để lưu kèm bản Daily (trang /daily và bản kiểm đọc lại)."""
from __future__ import annotations

import json


def _ng(d: str, nam: str) -> str:
    """2026-07-28 → 28/07 (cùng năm phiên) hoặc 28/07/25."""
    if not d:
        return ""
    y, m, dd = d[:10].split("-")
    return f"{dd}/{m}" if y == nam else f"{dd}/{m}/{y[2:]}"


def compact(facts: dict) -> dict:
    """Thu gọn FACT cho AI (~20k token): mã gom theo nhóm, mốc viết gọn 'giá(số lần chạm·ngày·cách%)'."""
    nam = facts["ngay"][:4]

    def vung(x):
        if not x:
            return None
        if x.get("bb"):
            return f"{x['gia']} ({x['nguon'][0]} — mốc động vì không có vùng rõ, cách {x['cach_pct']:+}%)"
        khoang = f"{x['tu']}–{x['den']}" if x["tu"] != x["den"] else f"{x['gia']}"
        return (f"{khoang} {'★' * x.get('do_manh', 1)} ({x['cham']} lần chạm, {', '.join(x.get('nguon', []))}, "
                f"cách {x['cach_pct']:+}%)")

    def mocs(xs, k=2):
        return [vung(x) for x in (xs or [])[:k]]

    def ddd(x):
        return f"{x['gia']}·{_ng(x['ngay'], nam)}·{x['cach_pct']:+}%" if x else None

    def ky(a):
        if not a or a.get("thieu_lich_su"):
            return {"thieu_lich_su": True}
        ma = " ".join(f"MA{n}={a.get(f'ma{n}')}({a.get(f'so_ma{n}_pct'):+}%)" for n in (10, 20, 50, 200)
                      if a.get(f"ma{n}") is not None and a.get(f"so_ma{n}_pct") is not None)
        return {
            "dong": a["dong_cua"], "pct": a["pct_phien"], "kl_x_tb20": a["kl_x_tb20"],
            "pct_5p_20p_60p": [a["pct_5p"], a["pct_20p"], a.get("pct_60p")],
            "duong_ma": ma, "doc_ma20_ma50": f"{a.get('ma20_doc')}/{a.get('ma50_doc')}", "phien_duoi_ma10": a["so_phien_duoi_ma10"],
            "day_20_60_250p": [ddd(a["day_20p"]), ddd(a["day_60p"]), ddd(a["day_250p"])],
            "dinh_60_250p": [ddd(a["dinh_60p"]), ddd(a["dinh_250p"])],
            "vung_dang_test": vung(a.get("vung_dang_test")),
            "ho_tro": mocs(a.get("ho_tro_gan")), "khang_cu": mocs(a.get("khang_cu_gan")),

            "gap": [f"{g['loai']} {g['tu']}–{g['den']} ({_ng(g['ngay'], nam)})" for g in a.get("gap") or []],
            "rs_5p_20p": [a.get("rs_5p"), a.get("rs_20p")],
        }

    nhom: dict[str, list] = {}
    for r in facts.get("ma", []):
        d = {"ma": r["ma"], "gt_khop_ty": r.get("gt_khop"), "tran_san": r.get("tran_san"),
             "pb": r.get("pb"), "pe": r.get("pe"), "nn_rong_ty": r.get("nn_rong"), "tu_doanh_ty": r.get("tu_doanh_rong"),
             "diem_dong_gop": r.get("diem_dong_gop"), **ky(r)}
        nhom.setdefault(r["nhom"], []).append({k: v for k, v in d.items() if v not in (None, [], {}, "")})
    vn = dict(facts["vnindex"])
    vn["ky_thuat"] = ky(vn.get("ky_thuat"))
    if isinstance(facts["vnindex"].get("ky_thuat"), dict):
        k = facts["vnindex"]["ky_thuat"]
        vn["ky_thuat"]["ho_tro"] = mocs(k.get("ho_tro_gan"), 3)
        vn["ky_thuat"]["khang_cu"] = mocs(k.get("khang_cu_gan"), 3)
        vn["ky_thuat"]["dinh_20p"] = ddd(k.get("dinh_20p"))
    tg = {k: {kk: vv for kk, vv in v.items() if vv is not None} for k, v in (facts.get("the_gioi") or {}).items()}
    return {
        "ngay": facts["ngay"], "vnindex": vn, "breadth_hose": facts.get("breadth_hose"),
        "thanh_khoan_hose_ty": facts.get("thanh_khoan_hose"), "khoi_ngoai_ty": facts.get("khoi_ngoai"),
        "tu_doanh_ty": facts.get("tu_doanh"), "dong_gop_diem": facts.get("dong_gop_diem"),
        "nganh_hose": facts.get("nganh"), "the_gioi_luc_chay": tg, "khong_co_nguon": facts.get("khong_co_nguon"),
        "ban_tin_sang_7h": facts.get("ban_tin_sang"), "den_nsi": facts.get("den_nsi") or "không đọc được",
        "thieu_du_lieu": facts.get("thieu_du_lieu"),
        "chu_giai": "hỗ trợ/kháng cự là VÙNG 'từ–đến ★độ mạnh (số lần chạm, nguồn, cách % so giá đóng cửa)'; "
                    "vung_dang_test = vùng giá đóng cửa đang nằm trong; phía nào không có vùng thì để trống, không lấp bằng chỉ báo; "
                    "MA=giá(cách%); "
                    "pct_5p_20p_60p = % thay đổi 5/20/60 phiên; rs = hơn/kém VN-Index (điểm %)",
        "ma_theo_nhom": nhom,
    }


def _j(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
