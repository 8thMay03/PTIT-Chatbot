"""Ghép ảnh chụp Chương 3 thành Hình 3.1-3.5 (quyet-dinh-viet-quyen.md mục 4c).

Dùng: python ghep-anh.py <thư mục ảnh chụp> <thư mục ra>
Mọi ảnh con đưa về 2 px ảnh / 1 px CSS để chữ giao diện (14 px CSS) bằng nhau giữa các ảnh;
khổ in chọn sao cho chữ giao diện ≈ 8 pt, quá 16 cm thì báo cần trang ngang.
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

PX_PER_CSS = 2
CM_PER_CSS = 8 / 14 / 28.35  # chữ 14 px CSS in ra 8 pt
GAP = 24 * PX_PER_CSS
LABEL_H = 34 * PX_PER_CSS

MAX_CSS_H = 1050  # ảnh trang quản trị cắt phần trên, ≈ 21 cm khi in

# Mỗi hình gồm các phần; mỗi phần một hàng, tối đa 2 ảnh. Nhãn (a), (b)... đánh liên tục giữa các phần.
FIGURES = {
    "hinh-3-1": [[("vo-01.png", 3), ("3-1b-hoi-thoai-moi.png", 3)]],
    "hinh-3-2": [[("3-2a-cau-tra-loi-co-trich-dan.png", 3), ("3-2b-danh-sach-nguon.png", 3)],
                 [("3-2c-doan-goc.png", 3), ("3-2d-khong-du-can-cu.png", 3)]],
    "hinh-3-3": [[("3-3a-form-tai-len.png", 2)], [("3-3b-cac-doan.png", 2)]],
    "hinh-3-4": [[("3-4a-hop-thoai-phien-ban.png", 2)], [("3-4b-danh-sach-phien-ban.png", 2)]],
    "hinh-3-5": [[("3-5-cau-hinh.png", 2)]],
}


def font(size):
    for name in ("C:/Windows/Fonts/times.ttf", "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman.ttf"):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def trim(img):
    bg = Image.new(img.mode, img.size, img.getpixel((img.width - 1, img.height - 1)))
    box = ImageChops.difference(img, bg).getbbox()
    if not box:
        return img
    pad = 8 * PX_PER_CSS
    return img.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, img.width), min(box[3] + pad, img.height)))


def load(src, name, dpr):
    path = src / name
    if not path.exists():
        return None
    img = Image.open(path).convert("RGB")
    if dpr != PX_PER_CSS:
        img = img.resize((round(img.width * PX_PER_CSS / dpr), round(img.height * PX_PER_CSS / dpr)), Image.LANCZOS)
    if dpr != 2:
        return img
    img = trim(img)
    return img.crop((0, 0, img.width, min(img.height, MAX_CSS_H * PX_PER_CSS)))


def compose(src, items, first_label, labelled):
    cols = len(items)
    panels = []
    for i, (name, dpr) in enumerate(items, start=first_label):
        img = load(src, name, dpr)
        if img is None:
            img = Image.new("RGB", (390 * PX_PER_CSS, 844 * PX_PER_CSS), "white")
            d = ImageDraw.Draw(img)
            d.rectangle((0, 0, img.width - 1, img.height - 1), outline="black", width=4)
            d.text((40, img.height // 2), f"THIẾU ẢNH\n{name}", fill="red", font=font(40))
        panels.append((img, f"({chr(97 + i)})" if labelled else ""))
    rows = [panels[i:i + cols] for i in range(0, len(panels), cols)]
    col_w = [max(r[c][0].width for r in rows if c < len(r)) for c in range(cols)]
    row_h = [max(p[0].height for p in r) + (LABEL_H if r[0][1] else 0) for r in rows]
    W = sum(col_w) + GAP * (cols - 1)
    H = sum(row_h) + GAP * (len(rows) - 1)
    out = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(out)
    f = font(int(13 / 8 * 14 * PX_PER_CSS * 0.75))
    y = 0
    for r, h in zip(rows, row_h):
        x = 0
        for c, (img, label) in enumerate(r):
            ox = x + (col_w[c] - img.width) // 2
            out.paste(img, (ox, y))
            if img.width > 200:
                draw.rectangle((ox, y, ox + img.width - 1, y + img.height - 1), outline=(200, 200, 200), width=2)
            if label:
                tw = draw.textlength(label, font=f)
                draw.text((x + (col_w[c] - tw) / 2, y + img.height + 8), label, fill="black", font=f)
            x += col_w[c] + GAP
        y += h + GAP
    return out


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.mkdir(parents=True, exist_ok=True)
    for key, parts in FIGURES.items():
        labelled = sum(len(p) for p in parts) > 1
        first = 0
        for n, items in enumerate(parts, start=1):
            img = compose(src, items, first, labelled)
            first += len(items)
            scale = min(1, 3000 / img.width)
            if scale < 1:
                img = img.resize((3000, round(img.height * scale)), Image.LANCZOS)
            w_cm = img.width / scale / PX_PER_CSS * CM_PER_CSS
            h_cm = img.height / scale / PX_PER_CSS * CM_PER_CSS
            fits = {"dọc": min(16 / w_cm, 22 / h_cm, 1), "ngang": min(24.5 / w_cm, 15.5 / h_cm, 1)}
            page = max(fits, key=fits.get)
            fit = fits[page]
            name = f"{key}-phan-{n}" if len(parts) > 1 else key
            img.save(dst / f"{name}.png", dpi=(300, 300))
            print(f"{name}.png  {img.width}x{img.height}px  trang {page}  in {w_cm * fit:.1f} x {h_cm * fit:.1f} cm  "
                  f"chữ 14px ≈ {8 * fit:.1f} pt")


if __name__ == "__main__":
    main()
