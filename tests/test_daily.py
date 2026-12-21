"""Kiểm offline cho NSI Daily Market (không gọi mạng)."""
from datetime import date, timedelta

from daily import forecast, gach_y, prompts, tech


def _bars(n=260, start=100.0, step=0.1):
    d0 = date(2025, 1, 1)
    out, p = [], start
    for i in range(n):
        p = p + step if i % 7 else p - 3 * step
        out.append({"d": (d0 + timedelta(days=i)).isoformat(), "o": p, "h": p * 1.01, "l": p * 0.99, "c": p,
                    "v": 1000 + (5000 if i == n - 30 else 0)})
    return out


def test_analyse_shape():
    a = tech.analyse(_bars(), _bars())
    for k in ("ma10", "ma200", "ho_tro_gan", "khang_cu_gan", "day_60p", "rs_20p", "so_phien_duoi_ma10"):
        assert k in a
    assert a["ma200"] is not None


def test_analyse_short_history():
    assert tech.analyse(_bars(10)).get("thieu_lich_su")


def test_liquidity():
    days = [{"date": f"2026-10-{30 - i:02d}", "gt_khop": 10000 + i * 100, "gt_tong": 12000, "gt_thoa_thuan": 2000}
            for i in range(25)]
    lq = tech.liquidity(days)
    assert lq["khop_tb20"] and lq["ty_trong_thoa_thuan_pct"] == round(2000 / 12000 * 100, 1)


def test_forecast_cycle():
    rows = []
    forecast.add(rows, "2026-10-12", [{"doi_tuong": "vnindex", "loai": "giu", "moc": 1700, "han_phien": 2},
                                      {"doi_tuong": "SSI", "loai": "vuot", "moc": 20, "han_phien": 3},
                                      {"doi_tuong": "X", "loai": "sai_loai", "moc": 1}], "cach_1_luot")
    assert len(rows) == 2
    forecast.check(rows, "2026-10-12", {"VNINDEX": 1600})          # cùng ngày ghi → không chấm
    assert all(r["trang_thai"] == "mo" for r in rows)
    forecast.check(rows, "2026-10-13", {"VNINDEX": 1710, "SSI": 19})
    forecast.check(rows, "2026-10-13", {"VNINDEX": 1710, "SSI": 19})  # chạy lại trong ngày → không đếm 2 lần
    assert rows[0]["phien_da_qua"] == 1
    forecast.check(rows, "2026-10-14", {"VNINDEX": 1705, "SSI": 20.5})
    assert rows[0]["ket_qua"] == "ĐÚNG" and rows[1]["ket_qua"] == "ĐÚNG"


def test_forecast_thung_sai():
    rows = []
    forecast.add(rows, "2026-10-12", [{"doi_tuong": "VNINDEX", "loai": "giu", "moc": 1720, "han_phien": 5}], "x")
    forecast.check(rows, "2026-10-13", {"VNINDEX": 1700})
    assert rows[0]["ket_qua"] == "SAI"


def test_compact_has_no_key_collision():
    a = tech.analyse(_bars(), _bars())
    facts = {"ngay": "2026-10-12", "vnindex": {"dong_cua": 1, "ky_thuat": a},
             "ma": [{"ma": "SSI", "nhom": "Chứng khoán", **a}]}
    fc = prompts.compact(facts)
    row = fc["ma_theo_nhom"]["Chứng khoán"][0]
    assert row["ma"] == "SSI" and "duong_ma" in row


def test_ghi_khong_de_latest(tmp_path, monkeypatch):
    from daily import run_daily
    monkeypatch.setattr(run_daily, "OUT", tmp_path)
    run_daily._ghi("2026-10-12", {"ngay": "2026-10-12", "trang_thai_chay": "dat", "ban": [1]})
    run_daily._ghi("2026-10-13", {"ngay": "2026-10-13", "trang_thai_chay": "khong_phien"})
    import json
    assert json.loads((tmp_path / "latest.json").read_text())["ngay"] == "2026-10-12"
    assert len(json.loads((tmp_path / "index.json").read_text())) == 2


def test_bb_fallback_khi_khong_co_vung():
    from daily import tech
    bb = {"tren": 110.0, "giua": 100.0, "duoi": 90.0, "pct_b": 0.6, "do_rong_pct": 20.0, "bop_chat": False}
    # không có vùng nào → BB điền cả hai phía
    sup, res, dung = tech.bb_lam_ho_tro_khang_cu([], [], bb, 104.0)
    assert dung == {"ho_tro": True, "khang_cu": True}
    assert [z["gia"] for z in sup] == [100.0, 90.0] and [z["gia"] for z in res] == [110.0]
    assert all(z["bb"] for z in sup + res)
    # có vùng hỗ trợ 3 sao gần → giữ nguyên phía hỗ trợ, chỉ điền kháng cự
    vung = {"gia": 101.0, "tu": 100.5, "den": 101.5, "cham": 3, "ngay_gan_nhat": "2026-10-01",
            "nguon": ["đáy cũ"], "do_manh": 3, "cach_pct": -2.9}
    sup, res, dung = tech.bb_lam_ho_tro_khang_cu([vung], [], bb, 104.0)
    assert sup == [vung] and dung["ho_tro"] is False and dung["khang_cu"] is True
    # bollinger chạy được với lịch sử ngắn
    assert tech.bollinger([float(x) for x in range(30)]) is not None



def test_tin_tho_du_phong_ban_tin_sang():
    from tin import tin_tho
    items = [
        {"id": "w1", "title": "Giá USD tự do vượt ngân hàng", "summary": "USD tự do 26.200 đồng", "group": "bao_vn",
         "src_name": "A", "url": "u1", "published": "2026-10-12T06:00"},
        {"id": "w2", "title": "Giá USD tự do vượt ngân hàng sáng nay", "summary": "", "group": "bao_vn",
         "src_name": "B", "url": "u2", "published": "2026-10-12T06:10"},
        {"id": "w3", "title": "Hoa hậu đi chơi", "summary": "", "group": "bao_vn", "src_name": "C", "url": "u3"},
        {"id": "w4", "title": "Lãi suất huy động tăng", "summary": "", "group": "bao_vn", "src_name": "D", "url": "u4"},
    ]
    tab = tin_tho.dung_tab(items, 10, "HTTP 429")
    tds = [t["tieu_de"] for t in tab["topics"]]
    assert len(tds) == 2 and "Hoa hậu đi chơi" not in tds      # tin không liên quan bị loại, 2 tin USD gộp một
    usd = next(t for t in tab["topics"] if "USD" in t["tieu_de"])
    assert len(usd["item_ids"]) == 2 and usd["nguon"][0]["url"]
    assert tab["tin_tho"] and "429" in tab["loi"]


# ------------------------------------------------------------------ dạng gạch ý (21/12/2026)
def _facts():
    a, s = tech.analyse(_bars(), _bars(), is_index=True), tech.analyse(_bars(), _bars())
    v = lambda tu, den: {"tu": tu, "den": den, "gia": tu, "do_manh": 5, "cham": 3, "nguon": ["đáy cũ"], "cach_pct": 1}
    hpg = {**s, "ma": "HPG", "nhom": "Thép", "dong_cua": 19.35, "pct_phien": -2.27, "kl_x_tb20": 1.27, "gt_khop": 369,
           "vung_dang_test": v(19.35, 19.85), "ho_tro_gan": [v(12.0, 12.5)], "khang_cu_gan": [v(20.05, 20.65)]}
    return {"ngay": "2026-12-21", "vnindex": {"dong_cua": a["dong_cua"], "pct": -1.5, "thap": 1, "cao": 2, "ky_thuat": a},
            "ma": [hpg, {**hpg, "ma": "PVT", "nhom": "Đang cầm"}], "ma_nsi": {"dang_cam": ["PVT"], "watchlist": ["HPG", "ZZZ"]},
            "nganh": [{"nganh": n, "pct": p, "tang": 1, "giam": 2} for n, p in (("A", 1.0), ("B", -2.0))]}


def test_the_ma_dung_mau_4_o():
    k = gach_y.dung(_facts(), {}, [])
    t = {x["ma"]: x for x in k["ma"]}
    assert t["HPG"]["vung_xem"] == "19,35–19,85" and t["HPG"]["vuot_len"] == "cần qua 20,05–20,65"
    assert t["HPG"]["hanh_dong"] == "giữ được 19,35 → chờ xác nhận; thủng → đứng ngoài, chưa có vùng đỡ gần"   # vùng 12 quá xa
    assert t["PVT"]["nguon"][0] == "Đang cầm" and "kế hoạch hệ thống" in t["PVT"]["hanh_dong"]
    assert {d["doi_tuong"] for d in k["du_bao_moi"]} >= {"HPG"}


def test_cham_moc_mot_dong():
    r = dict(doi_tuong="VHM", loai="giu", moc=54.36, gia_luc_dong=53.4, ket_qua="SAI")
    assert gach_y.cham([r], {}) == ["VHM giữ 54,36 → đóng 53,4 · SAI"]


def test_ai_bia_so_bi_bo_va_503_van_co_ban():
    from tin.gemini import GeminiError

    class G:
        models, han = ["m"], None

        def __init__(self, tra):
            self.tra, self.n = tra, 0

        def json(self, *a, **k):
            self.n += 1
            if isinstance(self.tra, Exception):
                raise self.tra
            return dict(self.tra, _model="m")
    f = _facts()
    k = gach_y.dung(f, {}, [])
    m, loi = gach_y.them_ai(k, f, G({"diem_chinh": ["HPG đứng ngay 19,35", "Thép yếu hơn chỉ số", "Sẽ về 1.500", "nên mua HPG"], "nganh": {"Thép": "HPG yếu"}}))
    assert m == "m" and not loi and k["diem_chinh"] == ["HPG đứng ngay 19,35", "Thép yếu hơn chỉ số"] and len(k["da_bo"]) == 2
    k, g, nghi = gach_y.dung(f, {}, []), G(GeminiError("HTTP 503")), []
    m, loi = gach_y.them_ai(k, f, g, nghi=nghi.append)
    assert m is None and g.n == 2 and nghi == [180] and loi            # quá tải → nghỉ 3 phút, đi lại một vòng
    assert any(p["ten"] == "Mã đang cầm" for p in gach_y.phan_chu(k))  # AI chết vẫn đủ phần code
