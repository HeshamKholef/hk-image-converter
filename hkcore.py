#!/usr/bin/python3
"""HK Image Converter core — all image operations, no GUI.

Everything works on one photo or a whole folder. Local only, no network.
The GTK app (hk-image-converter) is a thin shell over this module, which
keeps every operation testable headlessly (see tests/test_hkcore.py).
"""
import hashlib
import io
import json
import os
import shutil
import struct
import uuid
from datetime import date
from pathlib import Path

from PIL import (Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont,
                 ImageOps)
from PIL.PngImagePlugin import PngInfo

VERSION = "1.3.0"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
              ".gif", ".ico", ".avif", ".heic", ".heif", ".ppm", ".pgm"}
# Output formats: extension -> Pillow format name. AVIF only appears in
# the UI when the local Pillow actually supports it (plugin dependent).
OUT_FORMATS = {
    "jpg": "JPEG", "png": "PNG", "webp": "WEBP", "bmp": "BMP",
    "tiff": "TIFF", "gif": "GIF", "ico": "ICO", "avif": "AVIF",
}
ALPHA_FORMATS = {"png", "webp", "tiff", "gif", "ico", "avif"}


def supported_out_formats():
    """Formats this Pillow build can really save (AVIF needs a plugin)."""
    Image.init()  # populate the save registry before checking it
    return [ext for ext, fmt in OUT_FORMATS.items() if fmt in Image.SAVE]


def collect_files(paths, recursive=True, exts=None):
    """Expand files/folders into a sorted list of image paths."""
    exts = exts or IMAGE_EXTS
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            it = p.rglob("*") if recursive else p.glob("*")
            out += [f for f in it if f.is_file()
                    and f.suffix.lower() in exts]
        elif p.is_file() and p.suffix.lower() in exts:
            out.append(p)
    # De-duplicate, keep stable order.
    seen, uniq = set(), []
    for f in sorted(out):
        if str(f) not in seen:
            seen.add(str(f))
            uniq.append(f)
    return uniq


def image_size(path):
    """(width, height) from the header only — no full decode."""
    with Image.open(path) as img:
        return img.size


def load_image(path, draft_size=None):
    """Open an image, honour EXIF orientation, keep mode sane.

    draft_size: optional (w, h) hint — JPEG decoders then decode at a
    reduced scale, much faster for thumbnails/previews of big photos.
    """
    img = Image.open(path)
    if draft_size:
        try:
            img.draft("RGB", draft_size)
        except Exception:
            pass
    img = ImageOps.exif_transpose(img)
    if img.mode in ("P", "PA"):
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")
    elif img.mode == "CMYK":
        img = img.convert("RGB")
    return img


# ---------------------------------------------------------------- pipeline
DEFAULT_OPTS = {
    "format": "jpg", "quality": 90, "target_kb": 0,
    "rotate": 0, "flip_h": False, "flip_v": False,
    "crop_ratio": "",               # "", "1:1", "4:5", "16:9", "3:2"...
    "resize_mode": "none",          # none|width|height|percent|exact|max
    "resize_w": 1920, "resize_h": 1080, "resize_pct": 50,
    "filter": "none",               # none|bw|sepia|invert
    "brightness": 100, "contrast": 100, "saturation": 100,
    "blur_mode": "none",            # none|blur|pixelate
    "blur_strength": 10, "blur_region": "center",  # center|whole
    "border_px": 0, "border_color": "#000000",
    "watermark_mode": "none",       # none|text|image
    "watermark_text": "© Hesham Kholef", "watermark_image": "",
    "watermark_pos": "bottom-right", "watermark_opacity": 30,
    "watermark_size": 18,           # % of image width
    "strip_metadata": False, "stamp_author": "", "stamp_copyright": "",
    "dpi": 0,
}


def _crop_ratio(img, ratio):
    try:
        rw, rh = (float(x) for x in ratio.split(":"))
    except Exception:
        return img
    target = rw / rh
    w, h = img.size
    if w / h > target:
        nw = int(h * target)
        x = (w - nw) // 2
        return img.crop((x, 0, x + nw, h))
    nh = int(w / target)
    y = (h - nh) // 2
    return img.crop((0, y, w, y + nh))


def _resize(img, o):
    mode, w, h = o["resize_mode"], img.width, img.height
    if mode == "none":
        return img
    if mode == "width" and o["resize_w"] > 0:
        nw = int(o["resize_w"]); nh = max(1, round(h * nw / w))
    elif mode == "height" and o["resize_h"] > 0:
        nh = int(o["resize_h"]); nw = max(1, round(w * nh / h))
    elif mode == "percent" and o["resize_pct"] > 0:
        nw = max(1, round(w * o["resize_pct"] / 100))
        nh = max(1, round(h * o["resize_pct"] / 100))
    elif mode == "exact":
        nw, nh = max(1, int(o["resize_w"])), max(1, int(o["resize_h"]))
    elif mode == "max":  # fit inside box, never upscale
        scale = min(o["resize_w"] / w, o["resize_h"] / h, 1.0)
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    else:
        return img
    return img.resize((nw, nh), Image.LANCZOS)


def _filter(img, o):
    f = o["filter"]
    if f == "bw":
        img = ImageOps.grayscale(img).convert(
            "RGBA" if img.mode == "RGBA" else "RGB")
    elif f == "sepia":
        gray = ImageOps.grayscale(img)
        img = ImageOps.colorize(gray, black="#2b1d0e", white="#f5e6c8")
        if o.get("_alpha"):
            img = img.convert("RGBA")
    elif f == "invert":
        alpha = img.getchannel("A") if img.mode == "RGBA" else None
        img = ImageOps.invert(img.convert("RGB"))
        if alpha:
            img.putalpha(alpha)
    if o["brightness"] != 100:
        img = ImageEnhance.Brightness(img).enhance(o["brightness"] / 100)
    if o["contrast"] != 100:
        img = ImageEnhance.Contrast(img).enhance(o["contrast"] / 100)
    if o["saturation"] != 100 and img.mode in ("RGB", "RGBA"):
        img = ImageEnhance.Color(img).enhance(o["saturation"] / 100)
    return img


def _blur_region(img, o):
    if o["blur_mode"] == "none" or o["blur_strength"] <= 0:
        return img
    s = int(o["blur_strength"])
    if o["blur_region"] == "whole":
        box = (0, 0, img.width, img.height)
    else:  # center 50% x 50% — faces/plates are usually central
        box = (img.width // 4, img.height // 4,
               img.width * 3 // 4, img.height * 3 // 4)
    region = img.crop(box)
    if o["blur_mode"] == "blur":
        region = region.filter(ImageFilter.GaussianBlur(s))
    else:  # pixelate: shrink hard, scale back with NEAREST
        small = region.resize(
            (max(1, region.width // max(2, s)),
             max(1, region.height // max(2, s))), Image.BILINEAR)
        region = small.resize(region.size, Image.NEAREST)
    img = img.copy()
    img.paste(region, box[:2])
    return img


def _hex_rgb(value, default=(0, 0, 0)):
    try:
        v = value.lstrip("#")
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def _font(px):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf"):
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, max(8, px))
            except Exception:
                pass
    return ImageFont.load_default()


def _place(base_size, mark_size, pos, margin):
    bw, bh = base_size; mw, mh = mark_size
    xs = {"left": margin, "center": (bw - mw) // 2,
          "right": bw - mw - margin}
    ys = {"top": margin, "center": (bh - mh) // 2,
          "bottom": bh - mh - margin}
    if pos == "center":
        return xs["center"], ys["center"]
    v, _, hpos = pos.partition("-")
    return xs.get(hpos, xs["right"]), ys.get(v, ys["bottom"])


def apply_watermark(img, o):
    mode = o["watermark_mode"]
    if mode == "none":
        return img
    base = img.convert("RGBA")
    target_w = max(20, int(base.width * o["watermark_size"] / 100))
    if mode == "image" and o["watermark_image"] \
            and os.path.isfile(o["watermark_image"]):
        mark = Image.open(o["watermark_image"]).convert("RGBA")
        scale = target_w / mark.width
        mark = mark.resize((target_w, max(1, round(mark.height * scale))),
                           Image.LANCZOS)
    elif mode == "text" and o["watermark_text"].strip():
        text = o["watermark_text"].strip()
        # Size the font so the text spans roughly target_w pixels.
        px = max(10, target_w // max(1, len(text)) * 2)
        font = _font(px)
        probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        bbox = probe.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        mark = Image.new("RGBA", (tw + 8, th + 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(mark)
        d.text((4 - bbox[0], 4 - bbox[1]), text, font=font,
               fill=(255, 255, 255, 255),
               stroke_width=max(1, px // 18), stroke_fill=(0, 0, 0, 200))
    else:
        return img
    alpha = mark.getchannel("A").point(
        lambda a: int(a * o["watermark_opacity"] / 100))
    mark.putalpha(alpha)
    margin = max(8, base.width // 60)
    x, y = _place(base.size, mark.size, o["watermark_pos"], margin)
    base.alpha_composite(mark, (x, y))
    return base if img.mode == "RGBA" else base.convert("RGB")


def apply_pipeline(img, opts):
    """Run the full edit pipeline on an in-memory image."""
    o = {**DEFAULT_OPTS, **opts}
    o["_alpha"] = img.mode == "RGBA"
    if o["rotate"] % 360:
        img = img.rotate(-o["rotate"], expand=True)  # clockwise degrees
    if o["flip_h"]:
        img = ImageOps.mirror(img)
    if o["flip_v"]:
        img = ImageOps.flip(img)
    if o["crop_ratio"]:
        img = _crop_ratio(img, o["crop_ratio"])
    img = _resize(img, o)
    img = _filter(img, o)
    img = _blur_region(img, o)
    if o["border_px"] > 0:
        img = ImageOps.expand(img, border=int(o["border_px"]),
                              fill=_hex_rgb(o["border_color"]))
    img = apply_watermark(img, o)
    return img


# ---------------------------------------------------------------- metadata
EXIF_ARTIST, EXIF_COPYRIGHT, EXIF_DESC = 315, 33432, 270

COPYRIGHT_STYLES = [
    ("c_year_name", "© {year} {name}"),
    ("copyright_year_name_rights",
     "Copyright © {year} {name}. All rights reserved."),
    ("c_name", "© {name}"),
    ("c_year_name_rights", "© {year} {name}. All rights reserved."),
    ("name_c_year", "{name} © {year}"),
    ("copyright_year_name", "Copyright {year} {name}"),
]


def format_copyright(style, author, year=None):
    """Build a copyright line from a style preset + author name."""
    name = (author or "").strip() or "Your Name"
    year = year or date.today().year
    template = dict(COPYRIGHT_STYLES).get(style, COPYRIGHT_STYLES[0][1])
    return template.format(year=year, name=name)


def copyright_presets(author, year=None):
    """[(style_id, rendered_line), ...] for the Signature tab picker."""
    return [(sid, format_copyright(sid, author, year))
            for sid, _ in COPYRIGHT_STYLES]


def read_metadata(path):
    """Basic metadata dict for the viewer (EXIF + PNG text + basics)."""
    info = {"file": str(path)}
    try:
        with Image.open(path) as img:
            info.update(format=img.format, size=f"{img.width}x{img.height}",
                        mode=img.mode)
            exif = img.getexif()
            names = {271: "Make", 272: "Model", 306: "DateTime",
                     EXIF_ARTIST: "Artist", EXIF_COPYRIGHT: "Copyright",
                     EXIF_DESC: "Description", 305: "Software"}
            for tag, name in names.items():
                if exif.get(tag):
                    info[name] = str(exif[tag])
            info["has_gps"] = bool(exif.get_ifd(0x8825)) \
                if hasattr(exif, "get_ifd") else False
            for k, v in (img.text.items() if hasattr(img, "text") else []):
                info[k] = str(v)[:200]
    except Exception as e:
        info["error"] = str(e)
    info["bytes"] = os.path.getsize(path) if os.path.isfile(path) else 0
    return info


def _exif_bytes(src_img, author, copyright_):
    exif = src_img.getexif() if src_img is not None else Image.Exif()
    if author:
        exif[EXIF_ARTIST] = author
    if copyright_:
        exif[EXIF_COPYRIGHT] = copyright_
    exif[305] = f"HK Image Converter {VERSION}"
    try:
        return exif.tobytes()
    except Exception:
        return None


def save_image(img, dst, opts, src_img=None):
    """Save with format/quality/target-size/metadata rules applied."""
    o = {**DEFAULT_OPTS, **opts}
    ext = o["format"].lower().lstrip(".")
    fmt = OUT_FORMATS[ext]
    if ext not in ALPHA_FORMATS and img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    elif ext in ALPHA_FORMATS and img.mode not in ("RGBA", "RGB", "L"):
        img = img.convert("RGBA")
    kw = {}
    if fmt in ("JPEG", "WEBP", "AVIF"):
        kw["quality"] = int(o["quality"])
    if fmt == "JPEG":
        kw["optimize"] = True
    if o["dpi"]:
        kw["dpi"] = (int(o["dpi"]), int(o["dpi"]))
    if not o["strip_metadata"] and fmt in ("JPEG", "TIFF", "WEBP"):
        eb = _exif_bytes(src_img, o["stamp_author"], o["stamp_copyright"])
        if eb:
            kw["exif"] = eb
    if fmt == "PNG" and not o["strip_metadata"] and \
            (o["stamp_author"] or o["stamp_copyright"]):
        info = PngInfo()
        if o["stamp_author"]:
            info.add_text("Author", o["stamp_author"])
        if o["stamp_copyright"]:
            info.add_text("Copyright", o["stamp_copyright"])
        info.add_text("Software", f"HK Image Converter {VERSION}")
        kw["pnginfo"] = info
    if fmt == "ICO":
        kw["sizes"] = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)
                       if s <= max(img.size)] or [(32, 32)]
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if o["target_kb"] and fmt in ("JPEG", "WEBP"):
        _save_target_size(img, dst, fmt, kw, int(o["target_kb"]) * 1024)
    else:
        img.save(dst, fmt, **kw)
    return dst


def _save_target_size(img, dst, fmt, kw, target_bytes):
    """Binary-search quality; shrink dimensions as a last resort."""
    lo, hi, best = 5, 95, None
    for _ in range(7):
        q = (lo + hi) // 2
        buf = io.BytesIO()
        img.save(buf, fmt, **{**kw, "quality": q})
        if buf.tell() <= target_bytes:
            best = buf.getvalue(); lo = q + 1
        else:
            hi = q - 1
    if best is None:  # even q=5 too big: scale down until it fits
        cur = img
        for _ in range(8):
            cur = cur.resize((max(1, cur.width * 3 // 4),
                              max(1, cur.height * 3 // 4)), Image.LANCZOS)
            buf = io.BytesIO()
            cur.save(buf, fmt, **{**kw, "quality": 60})
            if buf.tell() <= target_bytes:
                best = buf.getvalue(); break
        if best is None:
            best = buf.getvalue()
    Path(dst).write_bytes(best)


def rename_for(pattern, src, index, ext):
    """Pattern tokens: {name} {n} {n:03d} {date} {ext}."""
    if not pattern:
        return f"{Path(src).stem}.{ext}"
    out = pattern.replace("{name}", Path(src).stem) \
                 .replace("{date}", date.today().isoformat()) \
                 .replace("{ext}", ext)
    import re
    out = re.sub(r"\{n(?::(\d+)d)?\}",
                 lambda m: str(index).zfill(int(m.group(1) or 1)), out)
    if not out.lower().endswith("." + ext):
        out += "." + ext
    return out


def unique_path(path):
    """Never overwrite: name.jpg -> name-1.jpg -> name-2.jpg ..."""
    path = Path(path)
    if not path.exists():
        return path
    for i in range(1, 10000):
        cand = path.with_name(f"{path.stem}-{i}{path.suffix}")
        if not cand.exists():
            return cand
    return path


def process_file(src, out_dir, opts, index=1, base_dir=None,
                 keep_structure=False, rename_pattern=""):
    """Full pipeline for one file. Returns output Path."""
    o = {**DEFAULT_OPTS, **opts}
    src = Path(src)
    rel = Path()
    if keep_structure and base_dir:
        try:
            rel = src.parent.relative_to(base_dir)
        except ValueError:
            rel = Path()
    name = rename_for(rename_pattern, src, index, o["format"])
    dst = unique_path(Path(out_dir) / rel / name)
    with Image.open(src) as raw:
        src_for_exif = raw.copy()
    img = load_image(src)
    img = apply_pipeline(img, o)
    return save_image(img, dst, o, src_img=src_for_exif)



# ---------------------------------------------------------------- batch rename
# Rename a whole folder of photos in an organized way:
#   001.jpg, 002.jpg ...  /  photo_001.jpg ...  /  holiday-001.jpg ...
# The original extension is always kept. In-place renames are two-phase
# (everything moves to a temp name first), so a target name that is
# itself part of the batch can never be overwritten mid-sequence.

RENAME_SEPARATORS = {"none": "", "_": "_", "-": "-", "space": " "}

# (label, prefix, separator, start, digits, suffix)
RENAME_PRESETS = [
    ("001, 002…", "", "none", 1, 3, ""),
    ("photo001…", "photo", "none", 1, 3, ""),
    ("photo_001…", "photo", "_", 1, 3, ""),
    ("IMG_0001…", "IMG", "_", 1, 4, ""),
    ("holiday-001…", "holiday", "-", 1, 3, ""),
]


def _clean_name_part(text):
    """Strip characters that are illegal/unsafe in a file name part."""
    text = str(text or "")
    for ch in '/\\:*?"<>|\x00':
        text = text.replace(ch, "")
    return text.strip().strip(".")


def batch_rename_name(prefix, separator, number, digits, suffix, ext):
    """One new file name, e.g. ("photo", "_", 7, 3, "", ".jpg")
    -> "photo_007.jpg". Extension (with or without dot) is preserved."""
    sep = RENAME_SEPARATORS.get(separator, separator or "")
    prefix = _clean_name_part(prefix)
    suffix = _clean_name_part(suffix)
    digits = max(1, min(8, int(digits)))
    num = str(int(number)).zfill(digits)
    stem = f"{prefix}{sep}{num}" if prefix else num
    if suffix:
        stem = f"{stem}{sep}{suffix}" if sep else f"{stem}{suffix}"
    ext = str(ext or "")
    if ext and not ext.startswith("."):
        ext = "." + ext
    return stem + ext


def _exif_taken_timestamp(path):
    """EXIF DateTimeOriginal (fallback DateTime) as a timestamp, or None."""
    from datetime import datetime
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            raw = None
            try:
                ifd = exif.get_ifd(0x8769)  # Exif IFD
                raw = ifd.get(36867) or ifd.get(36868)
            except Exception:
                pass
            raw = raw or exif.get(36867) or exif.get(306)
        if raw:
            return datetime.strptime(
                str(raw).strip(), "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:
        pass
    return None


def sort_for_rename(files, order="name"):
    """Order photos for numbering: name | modified | taken (EXIF)."""
    files = [Path(f) for f in files]
    if order == "modified":
        return sorted(files, key=lambda f: (
            f.stat().st_mtime if f.exists() else 0, f.name.lower()))
    if order == "taken":
        def taken(f):
            ts = _exif_taken_timestamp(f)
            if ts is None:
                ts = f.stat().st_mtime if f.exists() else 0
            return (ts, f.name.lower())
        return sorted(files, key=taken)
    return sorted(files, key=lambda f: (f.name.lower(), str(f.parent)))


def plan_batch_rename(files, prefix="", separator="_", start=1, digits=3,
                      suffix="", sort="name", mode="inplace",
                      output_dir=None):
    """Build a rename plan without touching anything.

    Returns {"items": [{src, dst, new_name, conflict, unchanged}, ...],
             "skipped": [non-image paths]}.
    conflict is None, or a human-readable warning string. A target that
    is itself a source in this batch is NOT a conflict (two-phase
    rename handles it); a target that exists outside the batch is.
    """
    images, skipped = [], []
    for f in files:
        f = Path(f)
        if f.suffix.lower() in IMAGE_EXTS and f.is_file():
            images.append(f)
        else:
            skipped.append(f)
    ordered = sort_for_rename(images, sort)
    src_set = {str(f) for f in ordered}
    items, seen_dst = [], {}
    for i, src in enumerate(ordered):
        new_name = batch_rename_name(prefix, separator, int(start) + i,
                                     digits, suffix, src.suffix)
        if mode == "copy":
            base = Path(output_dir) if output_dir else src.parent
            dst = base / new_name
        else:
            dst = src.parent / new_name
        conflict = None
        unchanged = (dst == src)
        if str(dst) in seen_dst:
            conflict = "duplicate new name in this batch"
        elif dst.exists() and str(dst) not in src_set and not unchanged:
            conflict = "a file with this name already exists"
        seen_dst[str(dst)] = src
        items.append({"src": src, "dst": dst, "new_name": new_name,
                      "conflict": conflict, "unchanged": unchanged})
    return {"items": items, "skipped": skipped}


def _two_phase_move(pairs):
    """Move [(src, dst), ...] safely via temp names in the same folders.

    Never overwrites: every dst must be free (or a src in the batch)
    before we start. Rolls back on failure.
    """
    pairs = [(Path(a), Path(b)) for a, b in pairs if Path(a) != Path(b)]
    if not pairs:
        return []
    src_set = {str(a) for a, _ in pairs}
    for _src, dst in pairs:
        if dst.exists() and str(dst) not in src_set:
            raise FileExistsError(f"Refusing to overwrite {dst}")
    temps = []
    try:
        for src, dst in pairs:  # phase 1: everything to temp names
            tmp = src.parent / f".hk-rename-{uuid.uuid4().hex}{src.suffix}"
            src.rename(tmp)
            temps.append((tmp, src, dst))
        for tmp, _src, dst in temps:  # phase 2: temp -> final name
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp.rename(dst)
    except Exception:
        for tmp, src, dst in temps:  # best-effort rollback
            try:
                if tmp.exists() and not src.exists():
                    tmp.rename(src)
                elif dst.exists() and not src.exists() \
                        and str(dst) not in src_set:
                    dst.rename(src)
            except OSError:
                pass
        raise
    return [(src, dst) for _tmp, src, dst in temps]


def execute_batch_rename(plan, mode="inplace"):
    """Run a plan from plan_batch_rename. Conflicts/unchanged are skipped.

    Returns {"done": [(old_path, new_path), ...],
             "skipped": [(path, reason), ...]}.
    The done mapping is exactly what undo_batch_rename needs.
    """
    done, skipped = [], []
    ready = []
    for item in plan["items"]:
        if item["conflict"]:
            skipped.append((item["src"], item["conflict"]))
        elif item["unchanged"]:
            skipped.append((item["src"], "already has this name"))
        else:
            ready.append(item)
    for f in plan.get("skipped", []):
        skipped.append((Path(f), "not a photo — left untouched"))
    if mode == "copy":
        for item in ready:
            dst = item["dst"]
            if dst.exists():
                skipped.append((item["src"],
                                "a file with this name already exists"))
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item["src"], dst)
            done.append((item["src"], dst))
    else:
        done = _two_phase_move([(i["src"], i["dst"]) for i in ready])
    return {"done": done, "skipped": skipped}


def undo_batch_rename(mapping):
    """Undo an in-place rename: [(old, new), ...] -> names restored.

    Two-phase, never overwrites a file that is not part of the mapping.
    Returns the restored [(new, old), ...] pairs.
    """
    pairs = [(Path(new), Path(old)) for old, new in mapping]
    return _two_phase_move(pairs)


RECIPES = {
    "Web Ready": {"format": "webp", "quality": 82, "resize_mode": "max",
                  "resize_w": 1920, "resize_h": 1920,
                  "strip_metadata": True, "watermark_mode": "text",
                  "watermark_opacity": 30},
    "Instagram": {"format": "jpg", "quality": 90, "crop_ratio": "1:1",
                  "resize_mode": "exact", "resize_w": 1080,
                  "resize_h": 1080, "strip_metadata": True},
    "Print": {"format": "tiff", "dpi": 300, "quality": 100},
    "Thumbnail": {"format": "jpg", "quality": 80, "resize_mode": "max",
                  "resize_w": 400, "resize_h": 400,
                  "strip_metadata": True},
}


# ---------------------------------------------------------------- encryption
# .hkencrypt format v2 (envelope encryption; .hkc = v1.0 name):
#   MAGIC "HKC2" | header_len(4 BE) | header JSON | content nonce(12) | ct
# Each file gets a random AES-256 data key. It is wrapped TWICE:
#   1. by a password-derived KEK (PBKDF2-HMAC-SHA256, 300k iterations)
#   2. optionally for a Master Key: ephemeral X25519 + HKDF + AES-GCM
#      wrap to the master PUBLIC key. The app stores only the public key,
#      so the app alone can never decrypt via the master path — the
#      .hkkey file (private key) must be presented.
# Plaintext payload: header_len(4 BE) | JSON {name,size} | file bytes.
# v1 files ("HKC1", password-only) remain decryptable.
# Master key only unlocks files encrypted AFTER it was enabled.
# Losing both password and master key = lost forever.
import base64

HKC_MAGIC = b"HKC2"
HKC_MAGIC_V1 = b"HKC1"
ENCRYPTED_EXT = ".hkencrypt"
LEGACY_ENCRYPTED_EXT = ".hkc"  # v1.0 files; still decryptable


def is_encrypted_file(path):
    return Path(path).suffix.lower() in (ENCRYPTED_EXT,
                                          LEGACY_ENCRYPTED_EXT)
PBKDF2_ITERS = 300_000


class WrongPassword(Exception):
    pass


class MasterKeyError(Exception):
    pass


def _b64(b):
    return base64.b64encode(b).decode()


def _unb64(s):
    return base64.b64decode(s)


def _derive_key(password, salt):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                     iterations=PBKDF2_ITERS)
    return kdf.derive(password.encode("utf-8"))


def master_fingerprint(public_bytes):
    """Short human-checkable fingerprint of a master public key."""
    digest = hashlib.sha256(public_bytes).hexdigest().upper()
    return "-".join(digest[i:i + 4] for i in range(0, 16, 4))


def generate_master_key(dst, passphrase=None):
    """Create hk-master-key.hkkey. Returns (path, public_bytes, fingerprint).

    The private key lives ONLY in this file. Optionally passphrase-wrapped
    (AES-GCM under a PBKDF2-derived key). Guard it like a house key.
    """
    from cryptography.hazmat.primitives.asymmetric.x25519 import \
        X25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives import serialization
    priv = X25519PrivateKey.generate()
    priv_raw = priv.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
        serialization.NoEncryption())
    pub_raw = priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if passphrase:
        salt, nonce = os.urandom(16), os.urandom(12)
        ct = AESGCM(_derive_key(passphrase, salt)).encrypt(
            nonce, priv_raw, b"HKKEY1")
        private = {"protected": True, "salt": _b64(salt),
                   "nonce": _b64(nonce), "ct": _b64(ct)}
    else:
        private = {"protected": False, "raw": _b64(priv_raw)}
    doc = {"type": "hk-master-key", "version": 1,
           "created": date.today().isoformat(),
           "public_key": _b64(pub_raw),
           "fingerprint": master_fingerprint(pub_raw),
           "private": private,
           "warning": "Anyone holding this file (plus its passphrase, "
                      "if set) can unlock every photo encrypted with "
                      "this Master Key. Keep it somewhere safe, like "
                      "a USB stick away from the computer."}
    dst = Path(dst)
    if dst.suffix != ".hkkey":
        dst = dst.with_suffix(".hkkey")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst = unique_path(dst)
    dst.write_text(json.dumps(doc, indent=2))
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass
    return dst, pub_raw, doc["fingerprint"]


def read_master_public(key_path):
    """Public key + fingerprint from a .hkkey file (no passphrase needed)."""
    doc = json.loads(Path(key_path).read_text())
    if doc.get("type") != "hk-master-key":
        raise MasterKeyError("Not an HK Master Key file (.hkkey)")
    pub = _unb64(doc["public_key"])
    return pub, master_fingerprint(pub), bool(
        doc.get("private", {}).get("protected"))


def _load_master_private(key_path, passphrase=None):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.asymmetric.x25519 import \
        X25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    doc = json.loads(Path(key_path).read_text())
    if doc.get("type") != "hk-master-key":
        raise MasterKeyError("Not an HK Master Key file (.hkkey)")
    private = doc["private"]
    if private.get("protected"):
        if not passphrase:
            raise MasterKeyError(
                "This Master Key file is passphrase-protected — "
                "enter its passphrase.")
        try:
            raw = AESGCM(_derive_key(
                passphrase, _unb64(private["salt"]))).decrypt(
                _unb64(private["nonce"]), _unb64(private["ct"]), b"HKKEY1")
        except InvalidTag:
            raise MasterKeyError("Wrong Master Key passphrase.")
    else:
        raw = _unb64(private["raw"])
    return X25519PrivateKey.from_private_bytes(raw)


def _master_wrap(data_key, master_pub_raw):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import \
        X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    eph = X25519PrivateKey.generate()
    shared = eph.exchange(
        X25519PublicKey.from_public_bytes(master_pub_raw))
    wrap_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=b"hk-master-wrap-v1").derive(shared)
    nonce = os.urandom(12)
    ct = AESGCM(wrap_key).encrypt(nonce, data_key, b"HKC2-master")
    eph_pub = eph.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {"eph_pub": _b64(eph_pub), "nonce": _b64(nonce), "ct": _b64(ct),
            "fingerprint": master_fingerprint(master_pub_raw)}


def _master_unwrap(wrap, priv):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import \
        X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    shared = priv.exchange(
        X25519PublicKey.from_public_bytes(_unb64(wrap["eph_pub"])))
    wrap_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=b"hk-master-wrap-v1").derive(shared)
    try:
        return AESGCM(wrap_key).decrypt(
            _unb64(wrap["nonce"]), _unb64(wrap["ct"]), b"HKC2-master")
    except InvalidTag:
        raise MasterKeyError(
            "This Master Key does not unlock this file. It may be the "
            "wrong key, or the file was encrypted before this Master "
            "Key was enabled.")


def encrypt_file(src, dst, password, master_pub=None):
    """Encrypt with password; if master_pub given, also master-unlockable."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    src, dst = Path(src), Path(dst)
    data = src.read_bytes()
    header = json.dumps({"name": src.name, "size": len(data)}).encode()
    payload = struct.pack(">I", len(header)) + header + data
    data_key = os.urandom(32)
    salt, wrap_nonce = os.urandom(16), os.urandom(12)
    pw_ct = AESGCM(_derive_key(password, salt)).encrypt(
        wrap_nonce, data_key, b"HKC2-password")
    doc = {"version": 2, "salt": _b64(salt),
           "pw_wrap": {"nonce": _b64(wrap_nonce), "ct": _b64(pw_ct)},
           "master_wrap": _master_wrap(data_key, master_pub)
           if master_pub else None}
    header_bytes = json.dumps(doc).encode()
    nonce = os.urandom(12)
    ct = AESGCM(data_key).encrypt(nonce, payload, HKC_MAGIC)
    if dst.suffix.lower() != ENCRYPTED_EXT:
        dst = dst.with_name(dst.name + ENCRYPTED_EXT) \
            if dst.suffix.lower() != LEGACY_ENCRYPTED_EXT \
            else dst.with_suffix(ENCRYPTED_EXT)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst = unique_path(dst)
    dst.write_bytes(HKC_MAGIC + struct.pack(">I", len(header_bytes))
                    + header_bytes + nonce + ct)
    return dst


def hkc_info(src):
    """What unlock methods does this .hkc file support?"""
    blob = Path(src).read_bytes()[:8192]
    if blob[:4] == HKC_MAGIC_V1:
        return {"version": 1, "password": True, "master": False,
                "master_fingerprint": None}
    if blob[:4] != HKC_MAGIC:
        raise ValueError("Not an HK Image Converter encrypted "
                         "file (.hkencrypt)")
    hlen = struct.unpack(">I", blob[4:8])[0]
    doc = json.loads(blob[8:8 + hlen])
    mw = doc.get("master_wrap")
    return {"version": 2, "password": True, "master": bool(mw),
            "master_fingerprint": mw["fingerprint"] if mw else None}


def decrypt_file(src, out_dir, password=None, master_key_path=None,
                 master_passphrase=None):
    """Unlock via password OR Master Key file; restores original name."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    blob = Path(src).read_bytes()
    if blob[:4] == HKC_MAGIC_V1:  # legacy password-only
        if not password:
            raise WrongPassword("This file needs its password "
                                "(encrypted before Master Key existed).")
        salt, nonce, ct = blob[4:20], blob[20:32], blob[32:]
        try:
            payload = AESGCM(_derive_key(password, salt)).decrypt(
                nonce, ct, HKC_MAGIC_V1)
        except InvalidTag:
            raise WrongPassword("Wrong password — file not decrypted.")
    elif blob[:4] == HKC_MAGIC:
        hlen = struct.unpack(">I", blob[4:8])[0]
        doc = json.loads(blob[8:8 + hlen])
        nonce, ct = blob[8 + hlen:20 + hlen], blob[20 + hlen:]
        data_key = None
        if master_key_path:
            if not doc.get("master_wrap"):
                raise MasterKeyError(
                    "This file was encrypted without a Master Key, so "
                    "no Master Key can unlock it — use its password.")
            priv = _load_master_private(master_key_path, master_passphrase)
            data_key = _master_unwrap(doc["master_wrap"], priv)
        elif password:
            try:
                data_key = AESGCM(_derive_key(
                    password, _unb64(doc["salt"]))).decrypt(
                    _unb64(doc["pw_wrap"]["nonce"]),
                    _unb64(doc["pw_wrap"]["ct"]), b"HKC2-password")
            except InvalidTag:
                raise WrongPassword("Wrong password — file not decrypted.")
        else:
            raise WrongPassword("Enter the password or choose a "
                                "Master Key file.")
        try:
            payload = AESGCM(data_key).decrypt(nonce, ct, HKC_MAGIC)
        except InvalidTag:
            raise WrongPassword("File is damaged or tampered with.")
    else:
        raise ValueError("Not an HK Image Converter encrypted "
                         "file (.hkencrypt)")
    hlen = struct.unpack(">I", payload[:4])[0]
    header = json.loads(payload[4:4 + hlen])
    data = payload[4 + hlen:]
    name = Path(header.get("name", "decrypted")).name or "decrypted"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = unique_path(out_dir / name)
    dst.write_bytes(data)
    return dst


# ---------------------------------------------------------------- stego (LSB)
STEGO_MAGIC = b"HKSTEGO1"


def stego_hide(src, dst, message):
    """Hide text in the LSBs of a PNG. Lossless formats only."""
    img = load_image(src).convert("RGB")
    payload = STEGO_MAGIC + struct.pack(">I", len(message.encode())) \
        + message.encode("utf-8")
    bits = "".join(f"{b:08b}" for b in payload)
    px = list(img.getdata())
    if len(bits) > len(px) * 3:
        raise ValueError("Image too small for this message "
                         f"(max ~{len(px) * 3 // 8} bytes).")
    out, i = [], 0
    for r, g, b in px:
        chans = [r, g, b]
        for c in range(3):
            if i < len(bits):
                chans[c] = (chans[c] & 0xFE) | int(bits[i])
                i += 1
        out.append(tuple(chans))
    img.putdata(out)
    dst = unique_path(Path(dst).with_suffix(".png"))
    dst.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst, "PNG")
    return dst


def stego_extract(src):
    img = load_image(src).convert("RGB")
    bits = "".join(str(c & 1) for px in img.getdata() for c in px)
    raw = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits) - 7, 8))
    if not raw.startswith(STEGO_MAGIC):
        raise ValueError("No hidden message found in this image.")
    n = struct.unpack(">I", raw[len(STEGO_MAGIC):len(STEGO_MAGIC) + 4])[0]
    start = len(STEGO_MAGIC) + 4
    return raw[start:start + n].decode("utf-8")


# ---------------------------------------------------------------- tools
def make_favicon(src, out_dir):
    """ICO (multi-size) + PNG favicon set from one image."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    img = load_image(src).convert("RGBA")
    side = min(img.size)
    img = img.crop(((img.width - side) // 2, (img.height - side) // 2,
                    (img.width + side) // 2, (img.height + side) // 2))
    made = []
    ico = unique_path(out_dir / "favicon.ico")
    img.save(ico, "ICO", sizes=[(s, s) for s in
                                (16, 24, 32, 48, 64, 128, 256)])
    made.append(ico)
    for s in (16, 32, 48, 180, 192, 512):
        p = unique_path(out_dir / f"favicon-{s}.png")
        img.resize((s, s), Image.LANCZOS).save(p, "PNG")
        made.append(p)
    return made


def contact_sheet(files, dst, cols=4, thumb=300, label=True):
    files = list(files)
    if not files:
        raise ValueError("No images selected.")
    rows = (len(files) + cols - 1) // cols
    label_h = 28 if label else 0
    sheet = Image.new("RGB", (cols * thumb, rows * (thumb + label_h)),
                      (24, 24, 30))
    d = ImageDraw.Draw(sheet)
    font = _font(16)
    for i, f in enumerate(files):
        x, y = (i % cols) * thumb, (i // cols) * (thumb + label_h)
        try:
            t = load_image(f).convert("RGB")
            t.thumbnail((thumb, thumb), Image.LANCZOS)
            sheet.paste(t, (x + (thumb - t.width) // 2,
                            y + (thumb - t.height) // 2))
        except Exception:
            pass
        if label:
            d.text((x + 6, y + thumb + 5), Path(f).name[:38],
                   font=font, fill=(230, 230, 235))
    dst = unique_path(Path(dst))
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst)
    return dst


def _dhash(img, size=8):
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for row in range(size):
        for col in range(size):
            bits = (bits << 1) | (px[row * (size + 1) + col]
                                   > px[row * (size + 1) + col + 1])
    return bits


def find_duplicates(files, near=True, threshold=5):
    """Groups of exact (sha256) and near (dHash) duplicates. Read-only."""
    by_hash, hashes = {}, []
    for f in files:
        f = Path(f)
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        by_hash.setdefault(digest, []).append(f)
        if near:
            try:
                hashes.append((f, _dhash(load_image(f))))
            except Exception:
                pass
    groups = [sorted(g) for g in by_hash.values() if len(g) > 1]
    if near:
        used = {str(f) for g in groups for f in g}
        for i, (f1, h1) in enumerate(hashes):
            if str(f1) in used:
                continue
            group = [f1]
            for f2, h2 in hashes[i + 1:]:
                if str(f2) not in used and \
                        bin(h1 ^ h2).count("1") <= threshold:
                    group.append(f2)
            if len(group) > 1:
                groups.append(sorted(group))
                used.update(str(f) for f in group)
    return groups
