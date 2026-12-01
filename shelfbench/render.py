"""Render a scene dict into a shelf photo plus a pixel-exact label mask.

Mask encoding (uint16, aligned with the final image):
    0                      background / wall / occluder
    900 + row              shelf board of that row
    (sku_index+1)*1000 + k k-th facing instance of that SKU
"""
from __future__ import annotations

import io
import math
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .catalog import BY_ID, CATALOG

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
SKU_INDEX = {s.sku_id: i for i, s in enumerate(CATALOG)}
W = 1280
MARGIN_X, TOP, BOTTOM = 56, 46, 30
ROW_H, BOARD_H = 205, 36
MAX_OCCLUSION = 0.35          # no facing may be more than 35% hidden
MAX_TAG_GLARE = 0.30          # glare alpha over any price tag stays below this

_font_cache: dict = {}


def font(size: int, bold: bool = True, condensed: bool = False):
    name = "DejaVuSansCondensed-Bold.ttf" if condensed else ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    key = (name, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(FONT_DIR / name), size)
    return _font_cache[key]


def fit_font(draw, text, max_w, start, bold=True, condensed=True, min_size=7):
    size = start
    while size > min_size:
        f = font(size, bold, condensed)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 1
    return font(min_size, bold, condensed)


def _contrast(rgb):
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (20, 20, 20) if lum > 150 else (250, 250, 250)


def mask_value(sku_id: str, k: int) -> int:
    return (SKU_INDEX[sku_id] + 1) * 1000 + k


def geometry(scene: dict) -> dict:
    rows, slots = scene["rows"], scene["slots_per_row"]
    H = TOP + rows * ROW_H + BOTTOM
    sw = (W - 2 * MARGIN_X) / slots
    rows_geo = []
    for r in range(rows):
        y_top = TOP + r * ROW_H              # top of product area (under board above)
        y_board = y_top + ROW_H - BOARD_H    # products stand here
        rows_geo.append(dict(y_top=y_top, y_board=y_board, y_bottom=y_top + ROW_H))
    return dict(W=W, H=H, sw=sw, rows=rows_geo)


# --------------------------------------------------------------------------- shapes
def _product_polys(shape, x0, y0, x1, y1):
    """Return list of (polygon/ellipse spec, role) for drawing and mask."""
    w, h = x1 - x0, y1 - y0
    if shape == "bottle":
        neck_w, cap_h, neck_h = w * 0.34, h * 0.08, h * 0.12
        cx = (x0 + x1) / 2
        body = [(x0, y0 + cap_h + neck_h + h * 0.06), (x0 + w * 0.15, y0 + cap_h + neck_h),
                (x1 - w * 0.15, y0 + cap_h + neck_h), (x1, y0 + cap_h + neck_h + h * 0.06),
                (x1, y1 - 3), (x1 - 3, y1), (x0 + 3, y1), (x0, y1 - 3)]
        neck = [(cx - neck_w / 2, y0 + cap_h), (cx + neck_w / 2, y0 + cap_h),
                (cx + neck_w / 2, y0 + cap_h + neck_h + 1), (cx - neck_w / 2, y0 + cap_h + neck_h + 1)]
        cap = [(cx - neck_w / 2 - 2, y0), (cx + neck_w / 2 + 2, y0),
               (cx + neck_w / 2 + 2, y0 + cap_h), (cx - neck_w / 2 - 2, y0 + cap_h)]
        return dict(parts=[(body, "body"), (neck, "body"), (cap, "accent")],
                    label=(x0 + 2, y0 + h * 0.42, x1 - 2, y0 + h * 0.82))
    if shape == "can":
        e = h * 0.07
        body = [(x0, y0 + e), (x1, y0 + e), (x1, y1 - e), (x0, y1 - e)]
        return dict(parts=[(body, "body")], ellipses=[((x0, y0, x1, y0 + 2 * e), "top"),
                                                      ((x0, y1 - 2 * e, x1, y1), "body")],
                    label=(x0 + 1, y0 + h * 0.30, x1 - 1, y0 + h * 0.80))
    if shape == "pouch":
        zig = []
        n = 8
        for i in range(n + 1):
            zig.append((x0 + w * 0.05 + (w * 0.9) * i / n, y0 + (3 if i % 2 else 0)))
        body = zig + [(x1, y1), (x0, y1)]
        return dict(parts=[(body, "body")], label=(x0 + 3, y0 + h * 0.25, x1 - 3, y0 + h * 0.72))
    # box
    top = h * 0.05
    body = [(x0, y0 + top), (x1, y0 + top), (x1, y1), (x0, y1)]
    lid = [(x0 + 3, y0), (x1 - 3, y0), (x1, y0 + top), (x0, y0 + top)]
    return dict(parts=[(body, "body"), (lid, "top")], label=(x0 + 3, y0 + h * 0.22, x1 - 3, y0 + h * 0.70))


def draw_product(draw, mdraw, sku, box, mval):
    x0, y0, x1, y1 = box
    spec = _product_polys(sku.shape, x0, y0, x1, y1)
    darker = tuple(int(c * 0.78) for c in sku.body)
    for poly, role in spec["parts"]:
        col = sku.accent if role == "accent" else (darker if role == "top" else sku.body)
        draw.polygon(poly, fill=col, outline=tuple(int(c * 0.55) for c in sku.body))
        mdraw.polygon(poly, fill=mval)
    for ell, role in spec.get("ellipses", []):
        draw.ellipse(ell, fill=darker if role == "top" else sku.body)
        mdraw.ellipse(ell, fill=mval)
    # label panel
    lx0, ly0, lx1, ly1 = spec["label"]
    lh = ly1 - ly0
    draw.rectangle((lx0, ly0, lx1, ly0 + lh * 0.12), fill=sku.accent)
    panel = (lx0 + 2, ly0 + lh * 0.16, lx1 - 2, ly1)
    draw.rounded_rectangle(panel, radius=4, fill=(250, 248, 240))
    pw = panel[2] - panel[0] - 4
    ph = panel[3] - panel[1]
    brand_f = fit_font(draw, sku.brand.upper(), pw, max(9, int(ph * 0.34)))
    var_f = fit_font(draw, sku.variant, pw, max(8, int(ph * 0.24)), bold=False)
    size_f = fit_font(draw, sku.size, pw, max(8, int(ph * 0.26)))
    cx = (panel[0] + panel[2]) / 2
    y = panel[1] + ph * 0.06
    draw.text((cx, y), sku.brand.upper(), font=brand_f, fill=tuple(int(c * 0.8) for c in sku.accent)
              if sum(sku.accent) < 600 else (30, 30, 30), anchor="mt")
    y += ph * 0.36
    draw.text((cx, y), sku.variant, font=var_f, fill=(40, 40, 40), anchor="mt")
    y += ph * 0.28
    draw.text((cx, y), sku.size, font=size_f, fill=(200, 30, 30), anchor="mt")


def draw_tag(draw, x, y, w, h, sku, price):
    draw.rectangle((x, y, x + w, y + h), fill=(255, 253, 225), outline=(150, 150, 120))
    nf = fit_font(draw, sku.tag_name, w - 6, 10, bold=False, condensed=True, min_size=7)
    draw.text((x + 3, y + 2), sku.tag_name, font=nf, fill=(30, 30, 30))
    draw.text((x + w - 4, y + h - 2), f"₹{price}", font=font(15), fill=(10, 10, 10), anchor="rb")


# --------------------------------------------------------------------------- main render
def render(scene: dict, faults: frozenset = frozenset()):
    cfg = scene["config"]
    rng = random.Random(f"render:{scene['seed']}:{scene['scene_id']}")
    nrng = np.random.default_rng(abs(hash_str(scene["scene_id"] + str(scene["seed"]))) % (2**32))
    g = geometry(scene)
    H, sw = g["H"], g["sw"]
    img = Image.new("RGB", (W, H), (214, 210, 200))
    mask = Image.new("I", (W, H), 0)
    d, md = ImageDraw.Draw(img), ImageDraw.Draw(mask)

    # unit frame
    d.rectangle((MARGIN_X - 22, 8, W - MARGIN_X + 22, H - 4), fill=(70, 72, 78))
    for r, rg in enumerate(g["rows"]):
        d.rectangle((MARGIN_X, rg["y_top"], W - MARGIN_X, rg["y_board"]), fill=(226, 224, 218))
        d.rectangle((MARGIN_X, rg["y_top"], W - MARGIN_X, rg["y_top"] + 10), fill=(196, 194, 188))
    # header sign
    d.rectangle((MARGIN_X, 12, W - MARGIN_X, TOP - 6), fill=(25, 95, 140))
    d.text((W / 2, (12 + TOP - 6) / 2), "DAILY NEEDS", font=font(18), fill=(255, 255, 255), anchor="mm")

    drop = None
    if "drop_facing_render" in faults:
        occupied = [(r, c) for r in range(scene["rows"]) for c in range(scene["slots_per_row"])
                    if scene["actual"][r][c]]
        drop = rng.choice(occupied)

    instances, counter = [], {}
    for r, rg in enumerate(g["rows"]):
        usable = rg["y_board"] - rg["y_top"] - 14
        for c in range(scene["slots_per_row"]):
            sid = scene["actual"][r][c]
            if not sid or (r, c) == drop:
                continue
            sku = BY_ID[sid]
            wf = {"bottle": 0.66, "can": 0.70, "pouch": 0.86, "box": 0.84}[sku.shape]
            pw = sw * wf
            ph = usable * sku.height * rng.uniform(0.97, 1.03)
            cx = MARGIN_X + sw * (c + 0.5) + rng.uniform(-2.5, 2.5)
            box = (cx - pw / 2, rg["y_board"] - ph, cx + pw / 2, rg["y_board"])
            counter[sid] = counter.get(sid, 0) + 1
            mval = mask_value(sid, counter[sid])
            draw_product(d, md, sku, box, mval)
            instances.append(dict(mval=mval, sku_id=sid, row=r, slot=c, bbox=[round(v, 1) for v in box]))

    # boards + tags
    for r, rg in enumerate(g["rows"]):
        d.rectangle((MARGIN_X - 8, rg["y_board"], W - MARGIN_X + 8, rg["y_bottom"]), fill=(120, 124, 132))
        d.rectangle((MARGIN_X - 8, rg["y_board"], W - MARGIN_X + 8, rg["y_board"] + 3), fill=(160, 164, 172))
        md.rectangle((MARGIN_X - 8, rg["y_board"], W - MARGIN_X + 8, rg["y_bottom"]), fill=900 + r)
    tag_boxes = []
    for t in scene["tags"]:
        rg = g["rows"][t["row"]]
        tw = max(96, sw * 0.98)
        x = MARGIN_X + sw * t["slot"] + 2
        x = min(x, W - MARGIN_X - tw)
        y = rg["y_board"] + 3
        draw_tag(d, x, y, tw, BOARD_H - 6, BY_ID[t["sku_id"]], t["price_shown"])
        tag_boxes.append((x, y, x + tw, y + BOARD_H - 6))

    m = np.array(mask, dtype=np.int32)
    pre_area = {i["mval"]: int((m == i["mval"]).sum()) for i in instances}

    # ---- occluders (shelf-talker cards) -------------------------------------
    occluders = []
    n_occ = rng.randint(*cfg["occluders"])
    for _ in range(n_occ):
        for attempt in range(60):
            r = rng.randrange(scene["rows"])
            rg = g["rows"][r]
            ow, oh = sw * rng.uniform(0.55, 0.85), (rg["y_board"] - rg["y_top"]) * rng.uniform(0.28, 0.42)
            if "occluder_unbounded" in faults:
                ow, oh = sw * 1.6, (rg["y_board"] - rg["y_top"]) * 0.95
            x = rng.uniform(MARGIN_X, W - MARGIN_X - ow)
            y = rg["y_top"] + 4 + rng.uniform(0, 0.45) * (rg["y_board"] - rg["y_top"] - oh)
            m2 = m.copy()
            m2[int(y): int(y + oh), int(x): int(x + ow)] = 0
            ok = all(int((m2 == v).sum()) >= (1 - MAX_OCCLUSION) * a for v, a in pre_area.items() if a)
            if ok or "occluder_unbounded" in faults:
                break
        else:
            continue
        col = rng.choice([(220, 30, 40), (250, 200, 20), (20, 150, 70)])
        d.rectangle((x + ow / 2 - 1, rg["y_top"], x + ow / 2 + 1, y), fill=(60, 60, 60))
        d.rounded_rectangle((x, y, x + ow, y + oh), radius=6, fill=col, outline=(255, 255, 255), width=2)
        txt = rng.choice(["OFFER!", "NEW", "2 FOR 1", "SALE"])
        f = fit_font(d, txt, ow - 8, int(oh * 0.4))
        d.text((x + ow / 2, y + oh / 2), txt, font=f, fill=_contrast(col), anchor="mm")
        m[int(y): int(y + oh), int(x): int(x + ow)] = 0
        occluders.append([round(x, 1), round(y, 1), round(x + ow, 1), round(y + oh, 1)])

    visibility = {i["mval"]: (int((m == i["mval"]).sum()) / pre_area[i["mval"]]) if pre_area[i["mval"]] else 0
                  for i in instances}
    for i in instances:
        i["visible_frac"] = round(visibility[i["mval"]], 3)

    arr = np.asarray(img).astype(np.float32)

    # ---- per-product cylindrical shading --------------------------------------
    for i in instances:
        x0, _, x1, _ = i["bbox"]
        sel = m == i["mval"]
        ys, xs = np.nonzero(sel)
        if len(xs) == 0:
            continue
        t = np.clip((xs - x0) / max(1.0, (x1 - x0)), 0, 1)
        shade = 1.08 - 0.30 * (t ** 1.6)
        arr[ys, xs] *= shade[:, None]

    # ---- lighting gradient + glare ------------------------------------------
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    if cfg["light"] > 0:
        ang = rng.uniform(0, 2 * math.pi)
        grad = (np.cos(ang) * (xx / W - 0.5) + np.sin(ang) * (yy / H - 0.5))
        arr *= (1 + cfg["light"] * grad)[..., None]
    glare = []
    alpha_total = np.zeros((H, W), np.float32)
    for _ in range(rng.randint(*cfg["glare"])):
        for attempt in range(40):
            gx, gy = rng.uniform(150, W - 150), rng.uniform(TOP + 40, H - 120)
            rad = rng.uniform(55, 110)
            a = 0.6 * np.exp(-(((xx - gx) ** 2 + (yy - gy) ** 2) / (2 * rad ** 2)))
            worst = max(float(a[int(ty0):int(ty1), int(tx0):int(tx1)].max()) for tx0, ty0, tx1, ty1 in tag_boxes)
            if worst < MAX_TAG_GLARE:
                break
        else:
            continue
        alpha_total = np.maximum(alpha_total, a)
        glare.append([round(gx, 1), round(gy, 1), round(rad, 1)])
    arr = arr * (1 - alpha_total[..., None]) + 255 * alpha_total[..., None]
    arr = np.clip(arr, 0, 255).astype(np.uint8)

    # ---- perspective + rotation ------------------------------------------------
    Hm = np.eye(3)
    if cfg["persp"] > 0 or cfg["rotate"] > 0:
        p = cfg["persp"]
        src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
        jit = lambda: rng.uniform(0, p) * W
        dst = np.float32([[jit(), jit() * 0.6], [W - jit(), jit() * 0.6], [W - jit(), H - jit() * 0.6],
                          [jit(), H - jit() * 0.6]])
        Hm = cv2.getPerspectiveTransform(src, dst)
        ang = math.radians(rng.uniform(-cfg["rotate"], cfg["rotate"]))
        R = cv2.getRotationMatrix2D((W / 2, H / 2), math.degrees(ang), 1.0)
        R = np.vstack([R, [0, 0, 1]])
        Hm = R @ Hm
        arr = cv2.warpPerspective(arr, Hm, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        m = cv2.warpPerspective(m.astype(np.float32), Hm, (W, H), flags=cv2.INTER_NEAREST,
                                borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.int32)

    if cfg["blur"] > 0:
        arr = cv2.GaussianBlur(arr, (0, 0), cfg["blur"])
    if cfg["noise"] > 0:
        arr = np.clip(arr.astype(np.float32) + nrng.normal(0, cfg["noise"], arr.shape), 0, 255).astype(np.uint8)

    out = Image.fromarray(arr)
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=cfg["jpeg"])
    jpeg_bytes = buf.getvalue()

    meta = dict(width=W, height=H, slot_width=round(sw, 2), rows_geo=g["rows"], homography=Hm.tolist(),
                instances=instances, occluders=occluders, glare=glare,
                tag_boxes=[[round(v, 1) for v in b] for b in tag_boxes],
                dropped_by_fault=list(drop) if drop else None)
    return jpeg_bytes, m.astype(np.uint16), meta


def hash_str(s: str) -> int:
    import hashlib
    return int(hashlib.sha256(s.encode()).hexdigest()[:12], 16)
