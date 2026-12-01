"""Classical computer-vision baseline (no deep learning, no API key).

Pipeline: deskew -> detect shelf boards -> colour-segment products against the
catalogue's reference swatches -> merge parts into product detections -> map
to row/slot grid -> (optional) Tesseract OCR on shelf-edge tags.

It only uses the task prompt and the photo, plus the catalogue swatches (a
realistic assumption: retailers have pack-shot colours for every SKU). It is
a reference point for what simple, cheap CV gets right and where it breaks.
"""
from __future__ import annotations

import difflib
import re
import shutil
from functools import lru_cache

import cv2
import numpy as np

from ..catalog import BY_ID, CATALOG, base_skus

HAS_TESSERACT = shutil.which("tesseract") is not None
if HAS_TESSERACT:
    import pytesseract  # noqa

BOARD_FRAC = 0.45
COLOR_T = 22.0


def _lab(rgb):
    px = np.uint8([[list(rgb)[::-1]]])
    return cv2.cvtColor(px, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32)


SWATCHES = [(s.sku_id, _lab(s.body)) for s in base_skus()]


def _deskew(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    e = cv2.Canny(g, 60, 160)
    lines = cv2.HoughLinesP(e, 1, np.pi / 720, 200, minLineLength=img.shape[1] * 0.35, maxLineGap=25)
    ang = 0.0
    if lines is not None:
        a = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in lines.reshape(-1, 4)]
        a = [v for v in a if abs(v) < 10]
        if a:
            ang = float(np.median(a))
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE), ang


def _boards(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, w = img.shape[:2]
    s, v = hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    boardlike = (s < 45) & (v > 80) & (v < 190)
    x0, x1 = int(w * 0.2), int(w * 0.8)
    prof = boardlike[:, x0:x1].mean(axis=1)
    on = prof > BOARD_FRAC
    bands, y = [], 0
    while y < h:
        if on[y]:
            y2 = y
            while y2 < h and on[y2]:
                y2 += 1
            if y2 - y >= 12:
                xs = np.nonzero(boardlike[y + 1: y + 3].any(axis=0))[0]   # top lip of the board: no tags there
                bands.append(dict(top=y, bottom=y2, left=int(np.percentile(xs, 0.5)) if len(xs) else 0,
                                  right=int(np.percentile(xs, 99.5)) if len(xs) else w))
            y = y2
        y += 1
    # the bottom frame of the unit can look board-like; keep bands that have product space above them
    return bands


@lru_cache(maxsize=64)
def analyze(image_path: str):
    raw = cv2.imread(image_path)
    img, ang = _deskew(raw)
    bands = _boards(img)
    h, w = img.shape[:2]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    dists = np.stack([np.sqrt(((lab[..., 0] - L[0]) * 0.35) ** 2 + (lab[..., 1] - L[1]) ** 2 + (lab[..., 2] - L[2]) ** 2)
                      for _, L in SWATCHES])
    best = dists.argmin(0)
    ok = dists.min(0) < COLOR_T
    dets = []
    gaps = [bands[i]["top"] - bands[i - 1]["bottom"] for i in range(1, len(bands))]
    typical = float(np.median(gaps)) if gaps else 170.0
    for r, b in enumerate(bands):
        y_lo = bands[r - 1]["bottom"] if r else max(0, int(b["top"] - typical))
        row_h = b["top"] - y_lo
        for k, (sid, _) in enumerate(SWATCHES):
            m = ((best == k) & ok).astype(np.uint8)
            m[:y_lo] = 0
            m[b["top"] + 4:] = 0
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            n, lbl, st, _ = cv2.connectedComponentsWithStats(m)
            comps = [st[i] for i in range(1, n) if st[i][4] >= 250]
            comps.sort(key=lambda s: s[0])
            merged = []
            for x, y, cw, ch, a in comps:
                for g in merged:
                    ov = min(g[0] + g[2], x + cw) - max(g[0], x)
                    if ov > 0.5 * min(g[2], cw):
                        nx0, ny0 = min(g[0], x), min(g[1], y)
                        nx1, ny1 = max(g[0] + g[2], x + cw), max(g[1] + g[3], y + ch)
                        g[:] = [nx0, ny0, nx1 - nx0, ny1 - ny0, g[4] + a]
                        break
                else:
                    merged.append([x, y, cw, ch, a])
            for x, y, cw, ch, a in merged:
                bottom = y + ch
                if a < 1200 or bottom < b["top"] - 0.15 * row_h:   # must stand on the shelf
                    continue
                dets.append(dict(sku_id=sid, row=r, x0=x, x1=x + cw, y0=y, y1=bottom, rel_h=ch / max(1, row_h)))
    # look-alike pack sizes share a colour: decide by relative height
    for d in dets:
        fam = [s for s in CATALOG if s.sku_id == d["sku_id"] or s.lookalike_of == d["sku_id"]]
        if len(fam) > 1:
            # split at the midpoint between the two pack heights (usable height is ~0.92 of the gap)
            hs = sorted(fam, key=lambda s: s.height)
            cut = 0.92 * (hs[0].height + hs[1].height) / 2 * (0.92 if hs[0].shape == "bottle" else 1.0)
            d["sku_id"] = hs[0].sku_id if d["rel_h"] < cut else hs[1].sku_id
    for d in dets:
        b = bands[d["row"]]
        left = b["left"] + (b["right"] - b["left"]) * 8 / 1184
        right = b["right"] - (b["right"] - b["left"]) * 8 / 1184
        d["xc"] = (d["x0"] + d["x1"]) / 2
        d["left"], d["right"] = left, right
    return dict(img=img, bands=bands, dets=dets, angle=ang)


def _ocr_tags(image_path):
    a = analyze(image_path)
    img = a["img"]
    out = []
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    tag_lab = _lab((255, 253, 225))
    d = np.sqrt(((lab - tag_lab) ** 2).sum(-1))
    for b in a["bands"]:
        m = (d < 14).astype(np.uint8)
        m[: b["top"]] = 0
        m[b["bottom"] + 2:] = 0
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lbl, st, _ = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            x, y, cw, ch, ar = st[i]
            if cw < 50 or ch < 15:
                continue
            crop = img[max(0, y - 1): y + ch + 1, max(0, x - 1): x + cw + 1]
            crop = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            hh = g.shape[0]
            name = pytesseract.image_to_string(g[: int(hh * 0.45)], config="--psm 7").strip()
            price_txt = pytesseract.image_to_string(g[int(hh * 0.38):, int(g.shape[1] * 0.35):],
                                                    config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
            out.append(dict(name=name, price_txt=price_txt))
    return out


# --------------------------------------------------------------------------- prompt parsing
def _quoted(p):
    m = re.search(r'"([^"]+)"', p.split("Task:")[1])
    return m.group(1) if m else None


def _listed(p):
    return re.findall(r"^\s+- (.+?)(?::\s*₹(\d+))?$", p, re.M)


def _sid(name):
    return next((s.sku_id for s in CATALOG if s.name == name), None)


def _grid(p):
    rows = int(re.search(r"has (\d+) shelf rows", p).group(1))
    slots = int(re.search(r"has (\d+) equal-width slot", p).group(1))
    return rows, slots


class CVBaseline:
    name = "cv_baseline"

    def predict(self, task: dict, image_path: str) -> dict:
        p, t = task["prompt"], task["type"]
        a = analyze(image_path)
        dets = a["dets"]
        counts = {}
        for d in dets:
            counts[d["sku_id"]] = counts.get(d["sku_id"], 0) + 1
        if t == "facing_count":
            return {"count": counts.get(_sid(_quoted(p)), 0)}
        if t == "out_of_stock":
            names = [n for n, _ in _listed(p)]
            return {"out_of_stock": [n for n in names if counts.get(_sid(n), 0) == 0]}
        if t == "planogram_compliance":
            home = {}
            for r, line in re.findall(r"Row (\d+): (.+)", p):
                for n in line.split(", "):
                    home[_sid(n.strip())] = int(r) - 1
            out = {(BY_ID[d["sku_id"]].name, d["row"] + 1) for d in dets
                   if d["sku_id"] in home and d["row"] != home[d["sku_id"]]}
            return {"misplaced": [{"product": n, "row": r} for n, r in sorted(out)]}
        if t == "share_of_shelf":
            brand = _quoted(p)
            tot = len(dets)
            return {"percent": round(100 * sum(1 for d in dets if BY_ID[d["sku_id"]].brand == brand) / tot) if tot else 0}
        if t == "locate":
            sid = _sid(_quoted(p))
            ds = [d for d in dets if d["sku_id"] == sid]
            if not ds:
                return {"row": None, "slot": None}
            rows, slots = _grid(p)
            row = max(set(d["row"] for d in ds), key=lambda r: sum(d["row"] == r for d in ds))
            d = min((d for d in ds if d["row"] == row), key=lambda d: d["xc"])
            sw = (d["right"] - d["left"]) / slots
            return {"row": row + 1, "slot": int(np.clip((d["xc"] - d["left"]) // sw, 0, slots - 1)) + 1}
        if t == "price_check":
            if not HAS_TESSERACT:
                return {"mismatches": []}
            plist = {n: int(pr) for n, pr in _listed(p) if pr}
            names = list(plist)
            out = []
            for tag in _ocr_tags(image_path):
                m = difflib.get_close_matches(tag["name"], names, n=1, cutoff=0.6)
                digits = re.sub(r"\D", "", tag["price_txt"])
                if not m or not digits:
                    continue
                price = int(digits)
                # the rupee sign is often read as a leading '2' or '3'
                if price != plist[m[0]] and len(digits) >= 3 and int(digits[1:]) == plist[m[0]]:
                    price = int(digits[1:])
                elif len(digits) >= 3 and price > 3 * plist[m[0]]:
                    price = int(digits[1:])
                if not (0.4 * plist[m[0]] <= price <= 2.5 * plist[m[0]]):
                    continue          # unreadable tag: skip rather than guess
                if price != plist[m[0]]:
                    out.append({"product": m[0], "tag_price": price})
            return {"mismatches": out}
        raise ValueError(t)
