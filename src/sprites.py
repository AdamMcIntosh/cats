import json
import math
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def get_assets_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "assets")
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets"))


ASSETS_DIR = get_assets_dir()

# Sprite sheet row indices
ROW_IDLE = 0      # Sitting alert + blinking (0..2 open, 3..5 blink, 6..7 open)
ROW_WALK = 1      # 8-frame walk cycle
ROW_RUN = 2       # 8-frame bounding run / sprint cycle
ROW_SIT_LOOK = 3  # Sitting tail/head curiosity look
ROW_SLEEP = 4     # 0->5 curl down to sleep; 5..7 sleeping breath; 5->0 wake up
ROW_JUMP = 5      # 0..1 crouch, 2..3 launch, 4 apex, 5 descend, 6..7 land
ROW_PLAY = 6      # Sitting & raising paws to bat/play (2..5 rapid paw batting)
ROW_STRETCH = 7   # Big arch-back downward-dog cat stretch

CAT_CATALOG = [
    {
        "id": "ginger",
        "name": "Marmalade",
        "breed": "Ginger Tabby",
        "personality": "Playful & Cursor-Obsessed",
        "accent": "#F59E42",
        "walk_speed": 118.0,
        "run_speed": 310.0,
        "playfulness": 1.35,
        "sleepiness": 0.85,
    },
    {
        "id": "grey",
        "name": "Smokey",
        "breed": "Russian Blue",
        "personality": "Agile Jumper & Sprinter",
        "accent": "#8EA4C8",
        "walk_speed": 128.0,
        "run_speed": 340.0,
        "playfulness": 1.15,
        "sleepiness": 0.90,
    },
    {
        "id": "white",
        "name": "Snowball",
        "breed": "White Persian",
        "personality": "Cozy Taskbar Napper",
        "accent": "#F3E8EE",
        "walk_speed": 102.0,
        "run_speed": 275.0,
        "playfulness": 0.95,
        "sleepiness": 1.35,
    },
    {
        "id": "brown",
        "name": "Chestnut",
        "breed": "Maine Coon",
        "personality": "Curious Screen Explorer",
        "accent": "#C48A5A",
        "walk_speed": 115.0,
        "run_speed": 295.0,
        "playfulness": 1.10,
        "sleepiness": 1.00,
    },
]


def rgba_to_premul_bgra_array(rgba_arr: np.ndarray) -> np.ndarray:
    """Convert HxWx4 uint8 RGBA numpy array into premultiplied BGRA uint8 array for UpdateLayeredWindow."""
    arr = rgba_arr.astype(np.uint16)
    a = arr[:, :, 3:4]
    # Premultiply R, G, B by alpha: (c * a + 127) // 255
    rgb_premul = ((arr[:, :, :3] * a + 127) // 255).astype(np.uint8)
    bgra = np.empty_like(rgba_arr, dtype=np.uint8)
    bgra[:, :, 0] = rgb_premul[:, :, 2]  # B
    bgra[:, :, 1] = rgb_premul[:, :, 1]  # G
    bgra[:, :, 2] = rgb_premul[:, :, 0]  # R
    bgra[:, :, 3] = rgba_arr[:, :, 3]    # A
    return bgra


class SpriteBank:
    """
    Loads the 4 cleaned 8x8 RGBA cat sprite sheets, centers each row's horizontal pivot,
    and caches scaled right- and left-facing premultiplied BGRA frames + portraits.
    """

    def __init__(self, scale_px: int = 152):
        meta_path = os.path.join(ASSETS_DIR, "sprites_meta.json")
        with open(meta_path, "r", encoding="utf-8") as f:
            self.meta = json.load(f)

        self.native_size = int(self.meta.get("cell_size", 128))
        self.native_floor_y = int(self.meta.get("floor_y", 122))

        # Load raw 128x128 PIL frames [cat_id][row][col] centered horizontally around x=64
        self.raw_frames: dict[str, list[list[Image.Image]]] = {}
        self.portraits: dict[str, Image.Image] = {}
        # Baked vertical lift (in native 128px units) for jump frames so physics parabola doesn't double-lift
        self.jump_baked_lift: dict[str, list[float]] = {}

        for cat in CAT_CATALOG:
            cid = cat["id"]
            sheet_path = os.path.join(ASSETS_DIR, f"{cid}.png")
            sheet = Image.open(sheet_path).convert("RGBA")
            sheet_arr = np.array(sheet)
            cat_metrics = self.meta["cats"][cid]["metrics"]

            rows = []
            jump_lifts = [0.0] * 8
            for r in range(8):
                # Compute median horizontal center across the row so turning left/right pivots smoothly
                median_cx = float(np.median([cat_metrics[r][c]["cx"] for c in range(8)]))
                shift_x = int(round(64.0 - median_cx))
                row_imgs = []
                for c in range(8):
                    cell = sheet_arr[r * 128:(r + 1) * 128, c * 128:(c + 1) * 128]
                    if shift_x != 0:
                        shifted = np.zeros_like(cell)
                        if shift_x > 0:
                            shifted[:, shift_x:, :] = cell[:, :128 - shift_x, :]
                        else:
                            shifted[:, :128 + shift_x, :] = cell[:, -shift_x:, :]
                        cell = shifted
                    row_imgs.append(Image.fromarray(cell, "RGBA"))

                    if r == ROW_JUMP:
                        by = cat_metrics[r][c]["bottom_y"]
                        jump_lifts[c] = max(0.0, float(self.native_floor_y - by))
                rows.append(row_imgs)

            self.raw_frames[cid] = rows
            self.jump_baked_lift[cid] = jump_lifts

            # Create a crisp cropped head/body portrait for Tray & Control Panel UI
            idle0 = rows[ROW_IDLE][0]
            self.portraits[cid] = idle0

        # Pre-render crisp particle stamps (heart, Z, z, sparkle/!)
        self._particle_cache: dict[tuple, np.ndarray] = {}

        self.scale_px = 0
        self.top_pad = 0
        self.canvas_w = 0
        self.canvas_h = 0
        self.foot_x = 0
        self.foot_y = 0
        # _cache[cat_id][(row, col, facing_right)] -> premultiplied BGRA numpy array (canvas_h, canvas_w, 4)
        self._cache: dict[str, dict[tuple[int, int, bool], np.ndarray]] = {}
        self.set_scale(scale_px)

    def set_scale(self, scale_px: int):
        scale_px = max(80, min(256, int(scale_px)))
        if scale_px == self.scale_px and self._cache:
            return

        self.scale_px = scale_px
        self.top_pad = max(32, int(round(scale_px * 0.28)))
        self.canvas_w = scale_px
        self.canvas_h = scale_px + self.top_pad
        self.foot_x = scale_px // 2
        self.foot_y = self.top_pad + int(round(self.native_floor_y * (scale_px / float(self.native_size))))

        self._cache.clear()
        for cid, rows in self.raw_frames.items():
            cat_dict: dict[tuple[int, int, bool], np.ndarray] = {}
            for r in range(8):
                for c in range(8):
                    scaled = rows[r][c].resize((scale_px, scale_px), Image.Resampling.LANCZOS)
                    arr_r = np.zeros((self.canvas_h, self.canvas_w, 4), dtype=np.uint8)
                    arr_r[self.top_pad:self.top_pad + scale_px, :, :] = np.array(scaled)
                    arr_l = arr_r[:, ::-1, :].copy()

                    cat_dict[(r, c, True)] = rgba_to_premul_bgra_array(arr_r)
                    cat_dict[(r, c, False)] = rgba_to_premul_bgra_array(arr_l)
            self._cache[cid] = cat_dict

    def get_jump_baked_lift_px(self, cat_id: str, col: int) -> float:
        return self.jump_baked_lift[cat_id][col] * (self.scale_px / float(self.native_size))

    def _get_particle_stamp(self, kind: str, size: int) -> np.ndarray:
        key = (kind, size)
        if key in self._particle_cache:
            return self._particle_cache[key]

        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)

        if kind == "heart":
            # Crisp vector-style heart with soft dark outline
            cx, cy = size * 0.5, size * 0.52
            r = size * 0.23
            # Draw filled heart polygon
            pts = []
            for i in range(40):
                t = (i / 40.0) * 2.0 * math.pi
                hx = 16 * (math.sin(t) ** 3)
                hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
                pts.append((cx + hx * (size / 42.0), cy + hy * (size / 42.0)))
            d.polygon(pts, fill=(255, 94, 138, 245), outline=(140, 25, 60, 230))
        elif kind == "zzz":
            # Dreamy blue-lavender "Z" with dark halo for visibility over any wallpaper
            try:
                font = ImageFont.truetype("segoeui.ttf", max(10, int(size * 0.78)))
            except Exception:
                font = ImageFont.load_default()
            for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                d.text((size * 0.2 + ox, oy), "Z", font=font, fill=(25, 32, 58, 210))
            d.text((size * 0.2, 0), "Z", font=font, fill=(175, 215, 255, 245))
        elif kind == "alert":
            # Playful amber-gold "!" perk-up badge when spotting mouse cursor!
            try:
                font = ImageFont.truetype("segoeuib.ttf", max(12, int(size * 0.82)))
            except Exception:
                font = ImageFont.load_default()
            for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                d.text((size * 0.32 + ox, oy), "!", font=font, fill=(65, 30, 10, 230))
            d.text((size * 0.32, 0), "!", font=font, fill=(255, 214, 70, 255))
        elif kind == "note":
            # Playful sparkle star when two cats play together!
            cx, cy = size * 0.5, size * 0.5
            outer = size * 0.40
            inner = size * 0.16
            pts = []
            for i in range(8):
                ang = i * math.pi / 4.0
                rad = outer if i % 2 == 0 else inner
                pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
            d.polygon(pts, fill=(255, 224, 102, 245), outline=(120, 80, 15, 215))

        premul = rgba_to_premul_bgra_array(np.array(im))
        self._particle_cache[key] = premul
        return premul

    def render_frame(self, cat_id: str, row: int, col: int, facing_right: bool, particles: list | None = None) -> bytes:
        """
        Return premultiplied BGRA bytes ready for UpdateLayeredWindow.
        Fast path: zero allocations when no particles are active!
        """
        base = self._cache[cat_id][(row, col, facing_right)]
        if not particles:
            return base.tobytes()

        frame = base.copy()
        H, W, _ = frame.shape
        for p in particles:
            stamp = self._get_particle_stamp(p["kind"], p["size"])
            sh, sw, _ = stamp.shape
            px = int(round(p["x"] - sw * 0.5))
            py = int(round(p["y"] - sh * 0.5))
            alpha_mul = max(0.0, min(1.0, float(p.get("alpha", 1.0))))
            if alpha_mul <= 0.02:
                continue

            x0 = max(0, px)
            y0 = max(0, py)
            x1 = min(W, px + sw)
            y1 = min(H, py + sh)
            if x1 <= x0 or y1 <= y0:
                continue

            sub_src = stamp[y0 - py:y1 - py, x0 - px:x1 - px].astype(np.uint16)
            if alpha_mul < 0.99:
                sub_src = ((sub_src * int(alpha_mul * 255)) // 255).astype(np.uint16)

            sub_dst = frame[y0:y1, x0:x1].astype(np.uint16)
            inv_a = 255 - sub_src[:, :, 3:4]
            out = sub_src + ((sub_dst * inv_a + 127) // 255)
            frame[y0:y1, x0:x1] = np.clip(out, 0, 255).astype(np.uint8)

        return frame.tobytes()
