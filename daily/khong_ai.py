"""Mốc chính và hỗ trợ kế tiếp của VN-Index chọn bằng quy tắc (gach_y.py dùng)."""
from __future__ import annotations


def _f(x, n=1):
    if x is None:
        return "—"
    s = f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def _moc_chinh(kt: dict, close: float) -> dict:
    """Ưu tiên vùng giá đang test (≥3 sao), rồi vùng hỗ trợ gần nhất ≥3 sao, rồi chân nến tăng mạnh gần, rồi đáy 20 phiên."""
    z = kt.get("vung_dang_test")
    if z and z.get("do_manh", 0) >= 3:
        return {"gia": z["tu"], "nguon": f"vùng {z['tu']}–{z['den']} {'★' * z['do_manh']} ({', '.join(z['nguon'])}) — giá đang test",
                "da_gay": False}
    for z in kt.get("ho_tro_gan") or []:
        if z.get("do_manh", 0) >= 3 and not z.get("bb"):
            return {"gia": z["gia"], "nguon": f"vùng hỗ trợ {z['tu']}–{z['den']} {'★' * z['do_manh']} ({', '.join(z['nguon'])})",
                    "da_gay": False}
    for x in reversed(kt.get("nen_phat_dong") or []):
        if abs(close / x["chan"] - 1) <= 0.03:
            return {"gia": x["chan"], "nguon": f"chân cây nến phát động ngày {x['ngay']} (+{x['pct']}%)",
                    "da_gay": x["da_gay"]}
    for z in kt.get("ho_tro_gan") or []:
        if z["cham"] >= 2:
            return {"gia": z["gia"], "nguon": f"vùng đáy chạm {z['cham']} lần, gần nhất {z['ngay_gan_nhat']}", "da_gay": False}
    for z in kt.get("ho_tro_gan") or []:
        if z.get("bb"):
            return {"gia": z["gia"], "nguon": f"{z['nguon'][0]} — mốc động vì chưa có vùng hỗ trợ rõ", "da_gay": False}
    d = kt.get("day_20p") or {}
    return {"gia": d.get("gia"), "nguon": f"đáy 20 phiên ngày {d.get('ngay')}", "da_gay": False}


def _ke_tiep(kt: dict, duoi: float) -> float | None:
    for z in kt.get("ho_tro_gan") or []:
        if z["gia"] < duoi * 0.995:
            return z["gia"]
    d = (kt.get("day_60p") or {}).get("gia")
    return d if d and d < duoi else None
