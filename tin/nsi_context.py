"""Bối cảnh từ Nguyễn Sơn Invest: đèn thị trường + mã đang cầm + watchlist + bảng theo dõi cửa V.
Mặc định đọc thresholds.json / portfolio.json ở repo public của trang; secrets NSI_THRESHOLDS_URL /
NSI_PORTFOLIO_URL (nếu cài) được ưu tiên. Hỏng thì bỏ qua, không làm sập."""
from __future__ import annotations

import os
import re

from .common import http_get

SYM = re.compile(r"^[A-Z0-9]{3}$")


def _walk_syms(obj, keys=("sym", "ma", "symbol", "code", "ticker"), out=None):
    out = out if out is not None else set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys and isinstance(v, str) and SYM.match(v):
                out.add(v)
            else:
                _walk_syms(v, keys, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_syms(v, keys, out)
    return out


def _find(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


# 11/11/2026 (audit): hai secret NSI_THRESHOLDS_URL / NSI_PORTFOLIO_URL chưa từng được cài -> từ 18/10 tới 11/11
# bản tin sáng nào cũng ghi "nsi": {} và bản Daily ghi "không đọc được đèn NSI". Hai file này nằm ở repo PUBLIC
# của trang, nên mặc định đọc thẳng ở đó; có secret thì secret vẫn được ưu tiên.
NSI_RAW = "https://raw.githubusercontent.com/hson07071979/nguyensoninvest/main/"
TEN_DEN = {"XANH": "XANH", "VANG": "VÀNG", "CAM": "CAM", "DO": "ĐỎ"}


def _dang_cho_mua(j: dict) -> list:
    """Watchlist thật của trang: các mã trong `syms` đang ở trạng thái CHỜ ĐIỂM MUA (state = 'cho').
    thresholds.json không có khoá 'watchlist' — bản cũ tìm khoá đó nên luôn ra rỗng."""
    syms = j.get("syms") if isinstance(j, dict) else None
    if not isinstance(syms, dict):
        return []
    cho = [(k, v.get("score") or 0) for k, v in syms.items()
           if isinstance(v, dict) and v.get("state") == "cho" and not v.get("dang_cam") and not v.get("loai")]
    return [k for k, _ in sorted(cho, key=lambda t: (-t[1], t[0]))][:40]


def _ma_dang_mo(pf) -> list:
    """Chỉ các vị thế CÒN MỞ của sổ ghi tiến (open, sh > 0). Bản cũ quét mọi khoá 'sym' trong file nên gộp cả
    mã đã bán từ lâu (BSR, BVH, PLX, PVP, PVT, ORS...) vào 'đang cầm'."""
    if not isinstance(pf, dict):
        return []
    return sorted({p["sym"] for p in (pf.get("open") or [])
                   if isinstance(p, dict) and SYM.match(str(p.get("sym") or "")) and (p.get("sh") or 0) > 0})


def tu_json(j, pf=None) -> dict:
    """Dựng bối cảnh từ thresholds.json (j) và portfolio.json (pf) đã đọc. Tách riêng để kiểm thử không cần mạng."""
    ctx: dict = {}
    if isinstance(j, dict):
        rl = j.get("regime_live")
        mau = j.get("light")
        if not mau and isinstance(rl, dict):
            mau = rl.get("light")
        ctx["den_thi_truong"] = TEN_DEN.get(str(mau).upper(), mau) if mau else None
        ctx["den_che_do"] = "chốt phiên"
        ctx["asof"] = j.get("asof")
        lbd = j.get("light_by_date")
        if isinstance(lbd, dict) and lbd:
            ctx["den_5_phien"] = {k: TEN_DEN.get(v, v) for k, v in sorted(lbd.items())[-5:]}
        ctx["watchlist"] = _dang_cho_mua(j)
        # sổ hệ thống (bộ máy) đang cầm gì + bảng theo dõi cửa V cho phiên tới
        book = j.get("book") if isinstance(j.get("book"), dict) else {}
        ctx["he_thong_dang_cam"] = sorted({p["sym"] for p in (book.get("positions") or [])
                                           if isinstance(p, dict) and SYM.match(str(p.get("sym") or ""))})
        cv = j.get("cua_v") if isinstance(j.get("cua_v"), dict) else {}
        if cv.get("bat"):
            ctx["cua_v_theo_doi"] = [x.get("sym") for x in (cv.get("ds") or []) if isinstance(x, dict) and x.get("sym")][:20]
    if pf is not None:
        ctx["dang_cam"] = _ma_dang_mo(pf)
    return ctx


def load() -> dict:
    hdr = {}
    if os.environ.get("NSI_READ_TOKEN"):
        hdr = {"Authorization": f"Bearer {os.environ['NSI_READ_TOKEN']}", "Accept": "application/vnd.github.raw"}

    def _doc(env, ten):
        u = (os.environ.get(env) or "").strip() or (NSI_RAW + ten)
        r = http_get(u, headers=hdr, tries=2)
        if r is None:
            return None
        try:
            return r.json()
        except ValueError:
            return None

    j = _doc("NSI_THRESHOLDS_URL", "thresholds.json")
    pf = _doc("NSI_PORTFOLIO_URL", "portfolio.json")
    try:
        return tu_json(j, pf)
    except Exception as e:  # noqa: BLE001 — bối cảnh NSI hỏng không được làm sập bản tin
        print(f"  [nsi] dựng bối cảnh hỏng: {type(e).__name__}: {e}")
        return {}
