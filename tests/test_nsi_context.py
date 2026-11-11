"""Đầu nối nsi-tin <- Nguyễn Sơn Invest (audit 11/11/2026): từ 18/10 tới 11/11 bản tin nào cũng ghi "nsi": {}."""
from tin import nsi_context as N

T = {"asof": "2026-11-10", "light": "CAM", "light_by_date": {"2026-11-0%d" % k: "VANG" for k in range(3, 10)},
     "regime_live": {"light": "CAM", "state": {"g1": 1}},
     "book": {"positions": [{"sym": "TCH", "shares": 100}]},
     "cua_v": {"bat": True, "ds": [{"sym": "HCM", "can": 25000}]},
     "syms": {"AAA": {"state": "cho", "score": 60}, "BBB": {"state": "cho", "score": 70},
              "CCC": {"state": "chan", "score": 90}, "TCH": {"state": "cho", "score": 50, "dang_cam": True},
              "DDD": {"state": "cho", "score": 80, "loai": True}}}
PF = {"open": [{"sym": "TCH", "sh": 11500}, {"sym": "VND", "sh": 0}],
      "closed": [{"sym": "BSR"}, {"sym": "PLX"}], "so_cu": {"closed": [{"sym": "PVP"}]}}


def test_den_va_watchlist_va_dang_cam():
    c = N.tu_json(T, PF)
    assert c["den_thi_truong"] == "CAM" and c["asof"] == "2026-11-10"
    assert len(c["den_5_phien"]) == 5
    assert c["watchlist"] == ["BBB", "AAA"]              # chỉ mã CHỜ ĐIỂM MUA, điểm cao trước; bỏ mã đang cầm / bị loại
    assert c["dang_cam"] == ["TCH"]                      # chỉ vị thế còn mở — không gộp mã đã bán
    assert c["he_thong_dang_cam"] == ["TCH"] and c["cua_v_theo_doi"] == ["HCM"]


def test_file_hong_khong_sap():
    assert N.tu_json(None, None) == {}
    assert N.tu_json({"light": "DO"}, {"open": "x"})["den_thi_truong"] == "ĐỎ"


def test_mac_dinh_doc_repo_public(monkeypatch):
    goi = []

    class R:
        def json(self):
            return T

    monkeypatch.delenv("NSI_THRESHOLDS_URL", raising=False)
    monkeypatch.delenv("NSI_PORTFOLIO_URL", raising=False)
    monkeypatch.setattr(N, "http_get", lambda u, **kw: (goi.append(u) or R()))
    c = N.load()
    assert goi == [N.NSI_RAW + "thresholds.json", N.NSI_RAW + "portfolio.json"]
    assert c["den_thi_truong"] == "CAM"
    monkeypatch.setenv("NSI_THRESHOLDS_URL", "https://vi-du.example/t.json")
    goi.clear(); N.load()
    assert goi[0] == "https://vi-du.example/t.json"     # có secret thì secret được ưu tiên
