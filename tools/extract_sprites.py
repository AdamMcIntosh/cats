import json
import os
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
UPLOAD_DIR = os.path.join(ROOT_DIR, "assets", "originals")
OUT_DIR = os.path.join(ROOT_DIR, "assets")
PREVIEW_DIR = os.path.join(ROOT_DIR, "tools", "previews")

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

CAT_SPECS = [
    ("media_1796943320647_7263235a.jpg", "ginger", "Marmalade (Ginger Tabby)"),
    ("media_1796943320660_cc91250f.jpg", "grey", "Smokey (Russian Blue)"),
    ("media_1796943320681_f2f52904.jpg", "white", "Snowball (White Persian)"),
    ("media_1796943320700_be5e4ba3.jpg", "brown", "Chestnut (Maine Coon)"),
]

AIRBORNE_CELLS = {
    (2, 2), (2, 3), (2, 4), (2, 5),
    (5, 2), (5, 3), (5, 4), (5, 5),
}


def fill_small_pinholes(fg: np.ndarray, max_hole_size: int = 14) -> np.ndarray:
    """Fill only tiny enclosed pinholes without filling leg gaps."""
    inv = ~fg
    lbl, num = ndimage.label(inv)
    if num == 0:
        return fg
    border = np.zeros_like(fg)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    ext_labels = set(np.unique(lbl[border]))
    out = fg.copy()
    sizes = ndimage.sum(inv, lbl, range(1, num + 1))
    for i, sz in enumerate(sizes, start=1):
        if i not in ext_labels and sz <= max_hole_size:
            out[lbl == i] = True
    return out


def process_cell(cell_rgb: np.ndarray, row: int, col: int, cat_id: str) -> np.ndarray:
    """Convert a 128x128 RGB cell into clean 128x128 RGBA with leg-gap clearing and edge decontamination."""
    h, w, _ = cell_rgb.shape
    rgb = cell_rgb.astype(np.float32).copy()

    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:3, :] = True
    border_mask[-3:, :] = True
    border_mask[:, :3] = True
    border_mask[:, -3:] = True

    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    sat = max_c - min_c
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    grid_pixels = border_mask & (lum > 145) & (sat < 18)
    rgb[grid_pixels] = 255.0

    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    sat = max_c - min_c
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    yy, _ = np.indices((h, w))
    if cat_id in ("white", "ginger"):
        white_bg = (lum >= 244.0) & (sat <= 10.0)
    else:
        white_bg = (lum >= 240.0) & (sat <= 15.0)

    gb_diff = np.abs(rgb[:, :, 1] - rgb[:, :, 2])
    floor_shadow_bg = (yy >= 103) & (lum >= 146.0) & (sat <= 25.0) & (gb_diff <= 9.0)
    if (row, col) in AIRBORNE_CELLS:
        floor_shadow_bg = floor_shadow_bg | ((yy >= 85) & (lum >= 146.0) & (sat <= 25.0) & (gb_diff <= 9.0))

    passable_bg = white_bg | floor_shadow_bg

    seed = np.zeros((h, w), dtype=bool)
    seed[0, :] = passable_bg[0, :]
    seed[-1, :] = passable_bg[-1, :]
    seed[:, 0] = passable_bg[:, 0]
    seed[:, -1] = passable_bg[:, -1]

    labeled_bg, _ = ndimage.label(passable_bg)
    border_labels = np.unique(labeled_bg[seed])
    border_labels = border_labels[border_labels > 0]
    exterior_bg = np.isin(labeled_bg, border_labels)

    fg = ~exterior_bg
    if cat_id == "grey":
        pocket_white = fg & (lum >= 242.0) & (sat <= 12.0)
        p_lbl, p_num = ndimage.label(pocket_white)
        for idx in range(1, p_num + 1):
            comp = (p_lbl == idx)
            if int(comp.sum()) >= 6:
                fringe = ndimage.binary_dilation(comp, iterations=1) & fg & (lum >= 225.0) & (sat <= 14.0)
                fg[comp | fringe] = False
                exterior_bg[comp | fringe] = True

    fg = fill_small_pinholes(fg, max_hole_size=12)

    fg_labels, num_fg = ndimage.label(fg)
    if num_fg > 1:
        sizes = ndimage.sum(fg, fg_labels, range(1, num_fg + 1))
        largest_label = int(np.argmax(sizes)) + 1
        main_mask = (fg_labels == largest_label)
        if (row, col) in AIRBORNE_CELLS:
            fg = main_mask
        else:
            dilated = ndimage.binary_dilation(main_mask, iterations=2)
            cleaned = main_mask.copy()
            for lbl in range(1, num_fg + 1):
                if lbl != largest_label and sizes[lbl - 1] >= 20:
                    comp = (fg_labels == lbl)
                    if np.any(comp & dilated):
                        cleaned |= comp
            fg = cleaned

    alpha = fg.astype(np.float32)

    if (row, col) not in AIRBORNE_CELLS:
        near_paws = ndimage.binary_dilation(fg, iterations=3) & (~fg)
        contact_shadow = exterior_bg & floor_shadow_bg & near_paws & (lum < 236.0)
        shadow_a = np.clip((238.0 - lum) / 130.0, 0.0, 0.42)
        alpha[contact_shadow] = shadow_a[contact_shadow]
        rgb[contact_shadow] = 18.0

    near_ext_1 = fg & ndimage.binary_dilation(~fg, iterations=1)
    rim = near_ext_1 & (lum > 175.0)
    rim_cov = np.clip((251.0 - min_c) / 76.0, 0.04, 1.0)
    alpha[rim] = np.minimum(alpha[rim], rim_cov[rim])

    near_ext_2 = fg & ndimage.binary_dilation(~fg, iterations=2) & (~near_ext_1)
    rim2 = near_ext_2 & (lum > 228.0) & (sat < 16.0)
    rim2_cov = np.clip((252.0 - min_c) / 34.0, 0.30, 1.0)
    alpha[rim2] = np.minimum(alpha[rim2], rim2_cov[rim2])

    decontam = fg & (alpha > 0.04) & (alpha < 0.99) & (lum > 140.0)
    a_exp = alpha[:, :, None]
    cleaned_rgb = (rgb - 255.0 * (1.0 - a_exp)) / np.maximum(a_exp, 0.18)
    rgb = np.where(decontam[:, :, None], np.clip(cleaned_rgb, 0.0, 255.0), rgb)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba


def align_cell_to_floor(rgba: np.ndarray, row: int, col: int, row_ground_y: int, target_floor_y: int = 122) -> np.ndarray:
    a = rgba[:, :, 3]
    opaque = a > 35
    if not np.any(opaque):
        return rgba

    ys, _ = np.where(opaque)
    frame_bottom = int(ys.max())
    dy = (target_floor_y - row_ground_y) if row in (2, 5) else (target_floor_y - frame_bottom)
    if dy == 0:
        return rgba

    out = np.zeros_like(rgba)
    h = rgba.shape[0]
    if dy > 0:
        dy = min(dy, h - 1 - frame_bottom)
        if dy > 0:
            out[dy:, :, :] = rgba[:h - dy, :, :]
        else:
            return rgba
    else:
        top_y = int(ys.min())
        dy = max(dy, -top_y)
        if dy < 0:
            out[:h + dy, :, :] = rgba[-dy:, :, :]
        else:
            return rgba
    return out


def main():
    TARGET_FLOOR_Y = 122
    metadata = {"cell_size": 128, "rows": 8, "cols": 8, "floor_y": TARGET_FLOOR_Y, "cats": {}}

    for filename, cat_id, display_name in CAT_SPECS:
        src_path = os.path.join(UPLOAD_DIR, filename)
        im = Image.open(src_path).convert("RGB")
        arr = np.array(im)

        raw_cells = [[None] * 8 for _ in range(8)]
        raw_bottoms = [[118] * 8 for _ in range(8)]

        for r in range(8):
            for c in range(8):
                cell = arr[r * 128:(r + 1) * 128, c * 128:(c + 1) * 128]
                rgba = process_cell(cell, r, c, cat_id)
                raw_cells[r][c] = rgba
                opaque = rgba[:, :, 3] > 35
                if np.any(opaque):
                    ys, _ = np.where(opaque)
                    raw_bottoms[r][c] = int(ys.max())

        out_sheet = np.zeros((1024, 1024, 4), dtype=np.uint8)
        preview = np.zeros((1024, 1024, 3), dtype=np.uint8)
        yy, xx = np.indices((1024, 1024))
        checker = ((xx // 16) + (yy // 16)) % 2 == 0
        preview[checker] = [28, 34, 46]
        preview[~checker] = [48, 58, 76]

        frame_metrics = []
        for r in range(8):
            if r in (2, 5):
                row_ground_y = int(round(np.median([raw_bottoms[r][0], raw_bottoms[r][1], raw_bottoms[r][6], raw_bottoms[r][7]])))
            else:
                row_ground_y = int(round(np.median(raw_bottoms[r])))

            row_metrics = []
            for c in range(8):
                rgba = align_cell_to_floor(raw_cells[r][c], r, c, row_ground_y, TARGET_FLOOR_Y)
                out_sheet[r * 128:(r + 1) * 128, c * 128:(c + 1) * 128] = rgba

                opaque = rgba[:, :, 3] > 35
                area = int(opaque.sum())
                ys, xs = np.where(opaque)
                bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
                row_metrics.append({
                    "bbox": bbox,
                    "cx": round(float(xs.mean()), 1),
                    "bottom_y": int(ys.max()),
                    "area": area,
                })

                sub_bg = preview[r * 128:(r + 1) * 128, c * 128:(c + 1) * 128].astype(np.float32)
                sub_bg[TARGET_FLOOR_Y, :] = [70, 130, 110]
                af = (rgba[:, :, 3:4].astype(np.float32)) / 255.0
                comp = rgba[:, :, :3].astype(np.float32) * af + sub_bg * (1.0 - af)
                preview[r * 128:(r + 1) * 128, c * 128:(c + 1) * 128] = comp.astype(np.uint8)

            frame_metrics.append(row_metrics)

        Image.fromarray(out_sheet, "RGBA").save(os.path.join(OUT_DIR, f"{cat_id}.png"))
        Image.fromarray(preview, "RGB").save(os.path.join(PREVIEW_DIR, f"{cat_id}_preview.png"))
        print(f"Saved {cat_id}.png")

        metadata["cats"][cat_id] = {"name": display_name, "file": f"{cat_id}.png", "metrics": frame_metrics}

    with open(os.path.join(OUT_DIR, "sprites_meta.json"), "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)


if __name__ == "__main__":
    main()
