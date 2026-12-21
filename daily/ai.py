"""Gọi Gemini cho NSI Daily Market: client chịu quá tải (thử lại, đổi model) + rà lại theo view.

21/12/2026: bỏ lời thoại YouTube/TikTok; nội dung chính dựng ở gach_y.py.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

from tin.gemini import API, Gemini, GeminiError, parse_json_loose, rank_models

_PRO = re.compile(r"^gemini-(\d+(?:\.\d+)?)-pro(?:-preview(?:-[\w-]+)?)?(?:-\d{2,})?$")


def pick_models(key: str) -> list[str]:
    """Ưu tiên bản pro mới nhất (viết hay hơn) rồi tới flash. Pro hết hạn mức free → tự rơi về flash."""
    env = os.environ.get("DAILY_MODELS")
    if env:
        return [m.strip() for m in env.split(",") if m.strip()]
    have: list[str] = []
    try:
        r = requests.get(f"{API}/models", params={"key": key, "pageSize": 1000}, timeout=20)
        have = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception:  # noqa: BLE001
        pass
    pros = []
    for n in have:
        m = _PRO.match(n)
        if m and not any(b in n for b in ("image", "tts", "audio", "live", "exp")):
            pros.append(((-float(m.group(1)), "preview" in n, len(n)), n))
    chosen = [n for _, n in sorted(pros)[:1]] + rank_models(have)[:6]   # flash + flash-lite: mỗi model một hạn mức riêng
    return chosen or ["gemini-2.5-flash"]


class GeminiDaily(Gemini):
    """Như Gemini của nsi-tin, thêm 3 thứ cho việc viết script dài:
    - nghĩ kỹ hơn (DAILY_THINKING, mặc định medium);
    - model nào hỏng cứng (hết hạn mức ngày, 4xx) thì gạch khỏi danh sách cho cả lần chạy → không đốt thời gian thử lại;
    - ghi nhật ký từng lượt (model, giây, lỗi) để trang /daily và log Actions thấy được.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.chet: set[str] = set()
        self.nhat_ky: list[str] = []
        self.han: float | None = None          # mốc giờ (time.time()) phải dừng gọi AI
        self.bi_429 = 0                        # số lần bị báo hết hạn mức trong lần chạy (model tốt nhất)

    def _stream(self, model: str, body: dict):
        """Gọi dạng stream (SSE) để kết nối không bị cắt khi lời thoại dài (bản thường bị ngắt ở ~270 giây).
        Trả (mã HTTP, chữ, usage, finishReason, đối tượng lỗi có .status_code/.text)."""
        url = f"{API}/models/{model}:streamGenerateContent"
        with requests.post(url, params={"key": self.key, "alt": "sse"}, json=body, stream=True,
                           timeout=(20, 300)) as r:
            if r.status_code != 200:
                class _E:
                    status_code = r.status_code
                    text = r.text
                return r.status_code, "", {}, None, _E()
            r.encoding = "utf-8"               # SSE không ghi charset → requests mặc định latin-1 → hỏng dấu
            parts, usage, fin = [], {}, None
            t_end = time.time() + 600
            for line in r.iter_lines(decode_unicode=True):
                if time.time() > t_end:
                    raise requests.ReadTimeout("quá 10 phút cho một lượt")
                if not line or not line.startswith("data:"):
                    continue
                try:
                    j = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if j.get("usageMetadata"):
                    usage = j["usageMetadata"]
                for c in j.get("candidates") or []:
                    fin = c.get("finishReason") or fin
                    for p in (c.get("content") or {}).get("parts") or []:
                        if p.get("text") and not p.get("thought"):
                            parts.append(p["text"])
            return 200, "".join(parts), usage, fin, None

    def _thinking(self, model: str) -> dict:  # type: ignore[override]
        lv = getattr(self, "muc_nghi", None) or os.environ.get("DAILY_THINKING", "medium")
        if re.match(r"gemini-[3-9]", model):
            return {"thinkingLevel": lv}
        if model.startswith("gemini-2.5"):
            return {"thinkingBudget": {"low": 1024, "medium": 4096, "high": 8192}.get(lv, 4096)}
        return {}

    def json(self, system: str, prompt: str, *, temperature: float = 0.4, max_out: int = 8192,  # noqa: C901
             models: list[str] | None = None) -> dict:
        errs: dict[str, str] = {}
        for model in [m for m in (models or self.models) if m not in self.chet]:
            gen = {"temperature": temperature, "maxOutputTokens": 65536, "responseMimeType": "application/json"}
            th = self._thinking(model)
            if th and model not in self.no_thinking_cfg:
                gen["thinkingConfig"] = th
            body = {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
            for attempt in range(3):
                if self.han and time.time() > self.han:
                    raise GeminiError("hết quỹ thời gian của lần chạy")
                self._wait()
                t0 = time.time()
                try:
                    st, text, u, fin, raw = self._stream(model, body)
                except requests.RequestException as e:
                    errs[model] = f"mạng: {str(e)[:120]}"
                    self._log(model, t0, errs[model])
                    time.sleep(5 * (attempt + 1))
                    continue
                if st == 200:
                    self.tokens_in += u.get("promptTokenCount", 0)
                    self.tokens_out += u.get("candidatesTokenCount", 0)
                    if not text:
                        errs[model] = f"trả rỗng ({fin})"
                        self._log(model, t0, errs[model])
                        break
                    out = parse_json_loose(text)
                    if out is not None:
                        self.calls += 1
                        out["_model"] = model
                        self._log(model, t0, f"ok, ra {u.get('candidatesTokenCount', 0)} token")
                        return out
                    errs[model] = f"JSON hỏng (finishReason={fin}, {len(text)} ký tự)"
                    self._log(model, t0, errs[model])
                    gen["temperature"] = 0.2
                    continue
                r = raw
                msg = r.text[:200].replace("\n", " ")
                errs[model] = f"HTTP {r.status_code}: {msg}"
                self._log(model, t0, errs[model])
                if r.status_code == 400 and "thinking" in r.text.lower() and "thinkingConfig" in gen:
                    self.no_thinking_cfg.add(model)
                    gen.pop("thinkingConfig", None)
                    continue
                if r.status_code == 429:
                    if model != "gemini-2.5-flash" and "-pro" not in model:
                        self.bi_429 += 1
                    if "PerDay" in r.text or "per day" in r.text.lower() or "limit: 0" in r.text:
                        self.chet.add(model)          # hết hạn mức ngày / không có hạn mức free → bỏ hẳn
                        break
                    m = re.search(r'"retryDelay":\s*"(\d+)s"', r.text)
                    time.sleep(min(int(m.group(1)) + 2 if m else 20 * (attempt + 1), 75))
                    continue
                if r.status_code in (500, 502, 503, 504):
                    # 22/10: 503 "high demand" thường kéo 1–3 phút → chờ 20/40/60 giây thay vì 8/16 (cũ bỏ model quá sớm)
                    time.sleep(min(20 * (attempt + 1), 60))
                    continue
                self.chet.add(model)                  # 400/403/404: model không dùng được với key này
                break
        raise GeminiError(" | ".join(f"{k}: {v}" for k, v in errs.items()) or "không gọi được Gemini")

    def _log(self, model: str, t0: float, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {model} {round(time.time() - t0)}s — {msg}"
        self.nhat_ky.append(line)
        print("  [gemini]", line, flush=True)


def new_client() -> GeminiDaily:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise GeminiError("thiếu GEMINI_API_KEY")
    return GeminiDaily(key=key, rpm=int(os.environ.get("GEMINI_RPM", 8)), models=pick_models(key))


# ------------------------------------------------------------------ rà lại theo view của Sơn
def viet_lai(k: dict, facts_chu: str, view: str) -> tuple[dict, dict]:
    """Kiểm từng ý trong view bằng số liệu phiên → bảng kiểm + điểm chính mới dạng gạch ý. Không viết lời thoại."""
    from . import gach_y as G  # noqa: PLC0415
    g = new_client()
    g.han = time.time() + 20 * 60
    g.muc_nghi = "low"
    p = f"""{facts_chu}

VIEW CỦA SƠN (ý kiến, không phải lệnh đổi luật):
<<<
{view.strip()[:2500]}
>>>
Kiểm từng ý bằng số liệu ở trên; số ngược thì nói thẳng là không đồng ý.
Trả JSON: {{"thesis_check": [{{"y": "ý của Sơn", "ung_ho": ["số ủng hộ"], "chong_lai": ["số chống lại"], "thieu_du_lieu": [""],
 "ket_luan": "ĐỒNG Ý|ĐỒNG Ý MỘT PHẦN|KHÔNG ĐỒNG Ý|CẦN THÊM BẰNG CHỨNG", "tu_tin": "cao|vừa|thấp"}}],
 "view_sau_phan_bien": "1–2 câu", "diem_chinh": ["3–5 gạch ý theo view đã chỉnh"]}}"""
    res: dict = {"loi": []}
    try:
        out = g.json(G.HE_THONG, p, temperature=0.3, models=[m for m in g.models if "-pro" not in m])
    except GeminiError as e:
        res["loi"].append(str(e)[:300])
        return res, {"so_luot": g.calls, "nhat_ky": g.nhat_ky[-30:]}
    bo: list[str] = []
    ok = set(G._SO.findall(facts_chu + " " + view)) | {str(i) for i in range(1, 6)}
    y = G.loc(out.get("diem_chinh"), ok, bo)[:5]
    res.update({"thesis_check": out.get("thesis_check") or [], "view_sau_phan_bien": out.get("view_sau_phan_bien"),
                "diem_chinh": y, "model": out.get("_model"), "da_bo": bo,
                "script": {"tieu_de_youtube": "Điểm chính theo view", "phan": [{"ten": "Điểm chính", "loi_thoai": "\n".join("• " + x for x in y)}], "tiktok": []}})
    return res, {"models": g.models, "so_luot": g.calls, "token_vao": g.tokens_in, "token_ra": g.tokens_out, "nhat_ky": g.nhat_ky[-30:]}
