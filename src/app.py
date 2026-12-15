import io
import random
import time
import tkinter as tk
from PIL import Image

from win32_layered import (
    LayeredCatWindow,
    SystemTrayIcon,
    get_cursor_pos,
    get_desktop_metrics,
    show_native_popup_menu,
)
from sprites import CAT_CATALOG, SpriteBank
from cat_ai import (
    CursorTracker,
    DesktopCat,
    STATE_CHASE_CURSOR,
    STATE_GO_TASKBAR,
    STATE_SLEEP,
    STATE_SLEEP_ENTER,
)
from settings import load_settings, save_settings


SIZE_PRESETS = [
    (112, "Small (112px)"),
    (152, "Medium (152px)"),
    (184, "Large (184px)"),
    (216, "Chonky (216px)"),
]

DEFAULT_NAMES = {spec["id"]: spec["name"] for spec in CAT_CATALOG}


def pil_to_tk_photo(pil_img: Image.Image, size: tuple[int, int]) -> tk.PhotoImage:
    """Convert a PIL RGBA image to tk.PhotoImage via in-memory PNG (works in Tk 8.6+ with full alpha)."""
    im = pil_img.resize(size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return tk.PhotoImage(data=buf.getvalue())


class DesktopCatSanctuaryApp:
    """Coordinates all 4 layered cat windows, 60 FPS update loop, system tray icon, persistent settings, and UI."""

    def __init__(self, start_minimized: bool = False):
        self._running = True
        self.root = tk.Tk()
        self.root.title("Desktop Cat Sanctuary")
        self.root.configure(bg="#121621")
        # Allow free horizontal and vertical resizing & maximizing!
        self.root.resizable(True, True)

        self.settings = load_settings()
        initial_scale = int(self.settings.get("scale_px", 152))
        if not any(px == initial_scale for px, _ in SIZE_PRESETS):
            initial_scale = 152

        self.metrics = get_desktop_metrics()
        self.bank = SpriteBank(scale_px=initial_scale)
        self.cursor_tracker = CursorTracker(get_cursor_pos())

        try:
            self._app_icon_photo = pil_to_tk_photo(self.bank.portraits["ginger"], (64, 64))
            self.root.iconphoto(True, self._app_icon_photo)
        except Exception:
            pass

        self.cats: list[DesktopCat] = []
        self.windows: dict[str, LayeredCatWindow] = {}
        self._rename_dialog: tk.Toplevel | None = None
        self._resize_save_after_id = None

        # Single-awake random turn rotation state (default: False = 1 random cat awake at a time)
        self.all_cats_mode = False
        self._group_nap_remaining = 0.0
        self._active_cat_id: str | None = None
        self._prev_active_cat_id: str | None = None
        self._random_queue: list[str] = []

        # Create hidden message window for the native Win32 System Tray icon (allow foreground for clean menu dismiss)
        self.tray_msg_wnd = LayeredCatWindow(16, 16, title="DesktopCatTrayMsg", no_activate=False)
        self.tray_msg_wnd.on_tray_left_click = self.toggle_control_panel
        self.tray_msg_wnd.on_tray_right_click = self._show_tray_menu
        self.tray_icon = SystemTrayIcon(
            self.tray_msg_wnd,
            self.bank.portraits["ginger"],
            tooltip="Desktop Cat Sanctuary (Click for Controls)",
        )

        self._spawn_initial_cats()
        self._build_control_panel()

        # Measure true DPI-scaled natural size of all widgets so nothing is ever clipped!
        self.root.update_idletasks()
        req_w = self.root.winfo_reqwidth() + 24
        req_h = self.root.winfo_reqheight() + 18

        # Sensible minimum size while allowing user to resize freely larger (or modestly smaller)
        min_w = max(480, int(req_w * 0.88))
        min_h = max(420, int(req_h * 0.90))
        self.root.minsize(min_w, min_h)

        saved_w = int(self.settings.get("window_w", 0))
        saved_h = int(self.settings.get("window_h", 0))
        pw = min(self.metrics["work_right"] - self.metrics["work_left"] - 60, max(req_w, saved_w))
        ph = min(self.metrics["work_bottom"] - self.metrics["work_top"] - 60, max(req_h, saved_h))

        px = max(self.metrics["work_left"] + 30, self.metrics["work_right"] - pw - 40)
        py = max(self.metrics["work_top"] + 30, self.metrics["work_top"] + 40)
        self.root.geometry(f"{pw}x{ph}+{px}+{py}")

        self.root.bind("<Configure>", self._on_root_configure)
        self.root.bind("<Unmap>", self._on_root_unmap)

        # Closing panel minimizes cleanly to tray so pets keep roaming
        self.root.protocol("WM_DELETE_WINDOW", self.hide_control_panel)

        if start_minimized:
            self.root.withdraw()

        self._running = True
        self._last_tick = time.perf_counter()
        self._metrics_timer = 0.0
        self._topmost_timer = 0.0
        self._ui_refresh_timer = 0.0

        self.root.after(16, self._tick)

    def _on_root_unmap(self, event):
        # If user clicks the [-] Minimize button on the window titlebar, hide cleanly to System Tray
        if event.widget is self.root and self.root.state() == "iconic":
            self.root.after(10, self.hide_control_panel)

    def _on_root_configure(self, event):
        if event.widget is self.root and self.root.state() == "normal":
            w, h = event.width, event.height
            if w > 300 and h > 300:
                self.settings["window_w"] = w
                self.settings["window_h"] = h
                if self._resize_save_after_id is not None:
                    self.root.after_cancel(self._resize_save_after_id)
                self._resize_save_after_id = self.root.after(500, lambda: save_settings(self.settings))

    def _persist_settings(self):
        self.settings["names"] = {c.id: c.name for c in self.cats}
        self.settings["enabled"] = {c.id: c.enabled for c in self.cats}
        self.settings["scale_px"] = self.bank.scale_px
        save_settings(self.settings)

    def _spawn_initial_cats(self):
        """Spawn all 4 distinct cats across the screen, applying saved custom names & visibility."""
        w_left = self.metrics["work_left"]
        w_right = self.metrics["work_right"]
        w_top = self.metrics["work_top"]
        tb_y = float(self.metrics["taskbar_y"])
        span_w = max(600, w_right - w_left)
        span_h = max(400, int(tb_y - w_top))

        start_positions = [
            (w_left + span_w * 0.45, w_top + span_h * 0.58),
            (w_left + span_w * 0.24, w_top + span_h * 0.46),
            (w_left + span_w * 0.68, tb_y - 140.0),
            (w_left + span_w * 0.56, w_top + span_h * 0.72),
        ]

        saved_names = self.settings.get("names", {})
        saved_enabled = self.settings.get("enabled", {})

        for idx, base_spec in enumerate(CAT_CATALOG):
            spec = dict(base_spec)
            cid = spec["id"]
            custom_name = str(saved_names.get(cid, "")).strip()
            if custom_name:
                spec["name"] = custom_name

            sx, sy = start_positions[idx]
            cat = DesktopCat(spec, self.bank, sx, sy)
            cat.enabled = bool(saved_enabled.get(cid, True))

            wnd = LayeredCatWindow(self.bank.canvas_w, self.bank.canvas_h, title=f"Pet_{cat.name}")
            wnd.on_mouse_down = lambda gx, gy, c=cat: c.handle_mouse_down(gx, gy)
            wnd.on_mouse_move = lambda gx, gy, c=cat: c.handle_mouse_move(gx, gy, self.metrics)
            wnd.on_mouse_up = lambda gx, gy, c=cat: c.handle_mouse_up(gx, gy, self.metrics)
            wnd.on_double_click = lambda gx, gy, c=cat: self._handle_cat_double_click(c)
            wnd.on_right_click = lambda gx, gy, c=cat, w=wnd: self._show_cat_context_menu(c, w, gx, gy)

            if cat.enabled:
                wnd.show()
            self.cats.append(cat)
            self.windows[cat.id] = wnd

        if not any(c.enabled for c in self.cats):
            self.cats[0].enabled = True
            self.windows[self.cats[0].id].show()

        # Default startup: build shuffled random turn queue, pop 1st cat to start awake, sleep the rest on taskbar!
        enabled_cats = [c for c in self.cats if c.enabled]
        self._random_queue.clear()
        self._refill_random_queue()
        first_id = self._random_queue.pop(0) if self._random_queue else enabled_cats[0].id
        if not self._random_queue:
            self._refill_random_queue(exclude_first_id=first_id)

        awake_cat = next((c for c in enabled_cats if c.id == first_id), enabled_cats[0])
        self._active_cat_id = awake_cat.id
        self._prev_active_cat_id = awake_cat.id
        awake_cat.waiting_for_turn = False
        awake_cat.energy = random.uniform(0.75, 0.95)

        placed_sleepers: list[DesktopCat] = []
        for c in self.cats:
            if c is not awake_cat:
                c.place_sleeping_on_taskbar(self.metrics, placed_sleepers, waiting_turn=(len(enabled_cats) >= 2))
                placed_sleepers.append(c)

        # Give the chosen random awake cat a lively opening action
        opening = random.choice(["chase_greet", "run", "stretch", "walk"])
        if opening == "chase_greet":
            awake_cat._temp_chase_remaining = 10.0
            awake_cat.spawn_particle("alert", offset_y=-0.68, vy=-18.0, size_ratio=0.19, life=0.95)
            awake_cat._enter_state(STATE_CHASE_CURSOR)
        elif opening == "run":
            awake_cat.command_run(self.metrics)
        elif opening == "stretch":
            awake_cat.command_stretch()
        else:
            awake_cat.command_walk(self.metrics)

    def _refill_random_queue(self, exclude_first_id: str | None = None):
        """Append a fresh randomly shuffled cycle of enabled, non-infinite-sleeping cat IDs."""
        ids = [c.id for c in self.cats if c.enabled and not c.lock_infinite_sleep]
        if not ids:
            return
        random.shuffle(ids)
        if exclude_first_id and len(ids) >= 2 and ids[0] == exclude_first_id:
            swap_idx = random.randint(1, len(ids) - 1)
            ids[0], ids[swap_idx] = ids[swap_idx], ids[0]
        self._random_queue.extend(ids)

    def _pop_next_from_random_queue(self, sleeping_ready: list[DesktopCat]) -> DesktopCat:
        """
        Pull the next cat in order from `self._random_queue` without disturbing other queued entries.
        If the front entry happens to be the cat that literally just went to sleep, skip over it
        while leaving it in place so it keeps its upcoming queued turn right after!
        """
        ready_map = {c.id: c for c in sleeping_ready}

        for _ in range(2):
            for idx, cid in enumerate(self._random_queue):
                if cid in ready_map and (cid != self._prev_active_cat_id or len(ready_map) == 1):
                    self._random_queue.pop(idx)
                    if not self._random_queue:
                        self._refill_random_queue(exclude_first_id=cid)
                    return ready_map[cid]
            # No eligible ready entry currently in queue -> append a fresh shuffled round
            tail_exclude = self._random_queue[-1] if self._random_queue else self._prev_active_cat_id
            self._refill_random_queue(exclude_first_id=tail_exclude)

        # Fallback if only _prev_active_cat_id was in queue
        pool = [c for c in sleeping_ready if c.id != self._prev_active_cat_id] or sleeping_ready
        chosen = pool[0]
        if not self._random_queue:
            self._refill_random_queue(exclude_first_id=chosen.id)
        return chosen

    def wake_specific_cat(self, cat: DesktopCat):
        """
        Manually awaken a particular cat: puts the currently awake cat to sleep on the taskbar,
        wakes `cat`, and does NOT modify `self._random_queue` at all!
        """
        if not cat.enabled:
            self.set_cat_enabled(cat, True)
        self.all_cats_mode = False
        self._activate_single_cat(cat)
        if cat.is_sleeping_or_heading_to_sleep or cat.lock_infinite_sleep:
            cat.wake_up_for_turn()
        self._refresh_panel_labels()

    def _activate_single_cat(self, cat: DesktopCat):
        """
        Ensure waking a single specific cat puts any currently awake cat to sleep
        without modifying `self._random_queue`.
        """
        self._group_nap_remaining = 0.0
        cat.waiting_for_turn = False
        if not self.all_cats_mode:
            self._active_cat_id = cat.id
            self._prev_active_cat_id = cat.id
            for other in self.cats:
                if other is not cat and other.enabled and not other.is_sleeping_or_heading_to_sleep:
                    other.waiting_for_turn = True
                    other.command_sleep_on_taskbar(self.metrics, self.cats, infinite=False)

    def resume_single_cat_rotation(self):
        """Return from manual All-Cats mode back to 1 random cat awake at a time."""
        self.all_cats_mode = False
        self._group_nap_remaining = 0.0
        unlocked = [c for c in self.cats if c.enabled and not c.lock_infinite_sleep]
        if not unlocked:
            self._refresh_panel_labels()
            return
        awake_now = [c for c in unlocked if not c.is_sleeping_or_heading_to_sleep]
        keep = random.choice(awake_now) if awake_now else random.choice(unlocked)
        self._active_cat_id = keep.id
        self._prev_active_cat_id = keep.id
        if keep.is_sleeping_or_heading_to_sleep:
            keep.wake_up_for_turn()
        else:
            keep.waiting_for_turn = False
        for other in unlocked:
            if other is not keep:
                other.waiting_for_turn = True
                if not other.is_sleeping_or_heading_to_sleep:
                    other.command_sleep_on_taskbar(self.metrics, self.cats, infinite=False)
        self._refresh_panel_labels()

    def _update_rotation(self, dt: float):
        """
        Enforce single-awake random turn rotation unless `self.all_cats_mode` was manually triggered:
        when the active cat goes to sleep on the taskbar, wake the next random sleeping cat!
        """
        if self._group_nap_remaining > 0.0:
            self._group_nap_remaining = max(0.0, self._group_nap_remaining - dt)
            if self._group_nap_remaining > 0.0:
                return

        unlocked = [c for c in self.cats if c.enabled and not c.lock_infinite_sleep]
        if not unlocked:
            return

        if self.all_cats_mode:
            for c in unlocked:
                c.waiting_for_turn = False
            awake_or_heading = [c for c in unlocked if c.state != STATE_SLEEP]
            # Once cats naturally tire out down to <= 1 awake, seamlessly resume 1-cat turn rotation
            if len(awake_or_heading) <= 1 and len(unlocked) >= 2:
                self.all_cats_mode = False
                if awake_or_heading:
                    self._active_cat_id = awake_or_heading[0].id
                    self._prev_active_cat_id = awake_or_heading[0].id
            else:
                return

        # 1-cat-at-a-time mode
        if len(unlocked) == 1:
            unlocked[0].waiting_for_turn = False
            self._active_cat_id = unlocked[0].id
            return

        for c in unlocked:
            if c.state == STATE_SLEEP:
                c.waiting_for_turn = True

        awake_now = [c for c in unlocked if not c.is_sleeping_or_heading_to_sleep]
        heading_to_sleep = [c for c in unlocked if c.state in (STATE_GO_TASKBAR, STATE_SLEEP_ENTER)]

        if len(awake_now) > 1:
            keep = next((c for c in awake_now if c.id == self._active_cat_id), None) or random.choice(awake_now)
            self._active_cat_id = keep.id
            self._prev_active_cat_id = keep.id
            keep.waiting_for_turn = False
            for extra in awake_now:
                if extra is not keep:
                    extra.waiting_for_turn = True
                    extra.command_sleep_on_taskbar(self.metrics, self.cats, infinite=False)
        elif len(awake_now) == 1:
            self._active_cat_id = awake_now[0].id
            self._prev_active_cat_id = awake_now[0].id
            awake_now[0].waiting_for_turn = False
        elif len(heading_to_sleep) == 0:
            # Active cat has curled up asleep on the taskbar! Pull the next cat from the preserved random queue!
            sleeping_ready = [c for c in unlocked if c.state == STATE_SLEEP]
            if sleeping_ready:
                next_cat = self._pop_next_from_random_queue(sleeping_ready)
                self._active_cat_id = next_cat.id
                self._prev_active_cat_id = next_cat.id
                next_cat.wake_up_for_turn()

    def _handle_cat_double_click(self, cat: DesktopCat):
        self._activate_single_cat(cat)
        cat.spawn_particle("heart", offset_y=-0.64, vy=-32.0, size_ratio=0.18, life=1.2)
        action = random.choice(["jump", "stretch", "play", "run"])
        if action == "jump":
            cat.command_jump(self.metrics)
        elif action == "stretch":
            cat.command_stretch()
        elif action == "play":
            cat.command_play()
        else:
            cat.command_run(self.metrics)

    # ---------------- Cat Renaming Dialog (DPI Auto-Sized & Resizable) ----------------

    def rename_cat(self, cat: DesktopCat, new_name: str):
        cleaned = new_name.strip()[:28]
        if not cleaned:
            return
        cat.name = cleaned
        cat.spec["name"] = cleaned
        if cat.id in self._name_labels:
            self._name_labels[cat.id].configure(text=cat.name)
        self._persist_settings()
        self._refresh_panel_labels()

    def open_rename_dialog(self, cat: DesktopCat, near_pos: tuple[int, int] | None = None):
        if self._rename_dialog is not None and self._rename_dialog.winfo_exists():
            self._rename_dialog.destroy()

        dlg = tk.Toplevel(self.root)
        self._rename_dialog = dlg
        dlg.title(f"Rename {cat.name}")
        dlg.configure(bg="#161C2C")
        dlg.resizable(True, True)
        dlg.attributes("-topmost", True)

        body = tk.Frame(dlg, bg="#161C2C", padx=18, pady=16)
        body.pack(fill="both", expand=True)

        top = tk.Frame(body, bg="#161C2C")
        top.pack(fill="x", pady=(0, 12))

        photo = self._tk_photos.get(cat.id) or pil_to_tk_photo(self.bank.portraits[cat.id], (52, 52))
        tk.Label(top, image=photo, bg="#161C2C").pack(side="left", padx=(0, 12))

        title_col = tk.Frame(top, bg="#161C2C")
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col,
            text=f"Rename {cat.breed}",
            font=("Segoe UI Semibold", 11),
            fg=cat.accent,
            bg="#161C2C",
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            title_col,
            text="Saved automatically across restarts",
            font=("Segoe UI", 9),
            fg="#94A3B8",
            bg="#161C2C",
            anchor="w",
        ).pack(fill="x")

        name_var = tk.StringVar(value=cat.name)
        entry = tk.Entry(
            body,
            textvariable=name_var,
            font=("Segoe UI", 11),
            width=26,
            fg="#F8FAFC",
            bg="#0F1420",
            insertbackground="#F8FAFC",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#334155",
            highlightcolor=cat.accent,
        )
        entry.pack(fill="x", ipady=6, pady=(0, 14))

        def _commit(*_):
            val = name_var.get().strip()
            if val:
                self.rename_cat(cat, val)
            dlg.destroy()

        def _reset_default():
            default_n = DEFAULT_NAMES.get(cat.id, cat.name)
            name_var.set(default_n)
            self.rename_cat(cat, default_n)
            dlg.destroy()

        entry.bind("<Return>", _commit)
        dlg.bind("<Escape>", lambda *_: dlg.destroy())

        btns = tk.Frame(body, bg="#161C2C")
        btns.pack(fill="x")

        self._make_small_btn(btns, "Reset Default", _reset_default, bg="#28344F").pack(side="left")
        self._make_small_btn(btns, "Cancel", dlg.destroy, bg="#334155").pack(side="right", padx=(8, 0))
        self._make_small_btn(btns, "Save Name", _commit, bg="#2563EB").pack(side="right")

        dlg.update_idletasks()
        dw = max(380, dlg.winfo_reqwidth() + 16)
        dh = dlg.winfo_reqheight() + 12
        dlg.minsize(dw, dh)

        if near_pos is not None:
            dx = max(20, min(self.metrics["work_right"] - dw - 20, near_pos[0] - dw // 2))
            dy = max(20, min(self.metrics["work_bottom"] - dh - 20, near_pos[1] - dh - 20))
        elif self.root.state() != "withdrawn":
            dx = max(20, self.root.winfo_x() + (self.root.winfo_width() - dw) // 2)
            dy = max(20, self.root.winfo_y() + (self.root.winfo_height() - dh) // 2)
        else:
            cx, cy = get_cursor_pos()
            dx = max(20, min(self.metrics["work_right"] - dw - 20, cx - dw // 2))
            dy = max(20, min(self.metrics["work_bottom"] - dh - 20, cy - dh // 2))
        dlg.geometry(f"{dw}x{dh}+{dx}+{dy}")

        entry.selection_range(0, "end")
        entry.focus_force()

    # ---------------- Native Context Menus ----------------

    def _show_cat_context_menu(self, cat: DesktopCat, wnd: LayeredCatWindow, gx: int, gy: int):
        all_actions = [
            ("item", 201, "All Chase Mouse Cursor", all(c.lock_chase_cursor for c in self.cats if c.enabled), True),
            ("item", 202, "All Stop Chasing Cursor", False, True),
            ("separator",),
            ("item", 203, "All Walk Freely", False, True),
            ("item", 204, "All Run (Zoomies!)", False, True),
            ("item", 205, "All Jump!", False, True),
            ("item", 206, "All Big Stretch", False, True),
            ("item", 207, "All Play & Bat", False, True),
            ("item", 208, "All Sleep on Taskbar (5+ min)", False, True),
            ("item", 209, "All Infinite Sleep (Toggle)", all(c.lock_infinite_sleep for c in self.cats if c.enabled), True),
            ("separator",),
            ("item", 210, "1-Cat Random Turn Mode", not self.all_cats_mode, True),
        ]
        active_count = sum(1 for c in self.cats if c.enabled)
        cats_submenu = [
            ("item", 300 + i, f"{c.name} ({c.breed})", c.enabled, True)
            for i, c in enumerate(self.cats)
        ] + [
            ("separator",),
            ("item", 310, "Summon All 4 Cats", all(c.enabled for c in self.cats), True),
        ]
        size_submenu = [
            ("item", 400 + px, label, self.bank.scale_px == px, True)
            for px, label in SIZE_PRESETS
        ]

        menu_items = [
            ("item", 1, f"{cat.name} ({cat.breed}) — {cat.status_text}", False, False),
            ("item", 108, f"Rename {cat.name}...", False, True),
            ("separator",),
            ("item", 110, f"Wake {cat.name} (Sleeps Current)", not cat.is_sleeping_or_heading_to_sleep, True),
            ("item", 101, "Chase Mouse Cursor", cat.lock_chase_cursor, True),
            ("item", 102, "Walk Around Screen", False, True),
            ("item", 103, "Run / Zoomies!", False, True),
            ("item", 104, "Jump!", False, True),
            ("item", 105, "Big Stretch", False, True),
            ("item", 106, "Play & Bat Paws", False, True),
            ("item", 107, "Sleep on Taskbar (5+ min)", False, True),
            ("item", 109, "Infinite Sleep (Toggle)", cat.lock_infinite_sleep, True),
            ("separator",),
            ("submenu", "Command All Cats", all_actions),
            ("submenu", f"Active Cats ({active_count}/4)", cats_submenu),
            ("submenu", "Cat Size", size_submenu),
            ("separator",),
            ("item", 501, "Open Cat Sanctuary Panel", False, True),
            ("item", 502, f"Hide {cat.name}", False, active_count > 1),
            ("item", 999, "Quit Desktop Cats", False, True),
        ]

        cmd = show_native_popup_menu(wnd.hwnd, gx, gy, menu_items)
        self._dispatch_menu_cmd(cmd, target_cat=cat, menu_pos=(gx, gy))

    def _show_tray_menu(self, gx: int, gy: int):
        cats_submenu = [
            ("item", 300 + i, f"{c.name} ({c.breed})", c.enabled, True)
            for i, c in enumerate(self.cats)
        ] + [
            ("separator",),
            ("item", 310, "Summon All 4 Cats", all(c.enabled for c in self.cats), True),
        ]
        wake_submenu = [
            ("item", 370 + i, f"Wake {c.name} ({c.breed})", c.enabled and not c.is_sleeping_or_heading_to_sleep, True)
            for i, c in enumerate(self.cats)
        ]
        rename_submenu = [
            ("item", 350 + i, f"Rename {c.name} ({c.breed})...", False, True)
            for i, c in enumerate(self.cats)
        ]
        size_submenu = [
            ("item", 400 + px, label, self.bank.scale_px == px, True)
            for px, label in SIZE_PRESETS
        ]
        menu_items = [
            ("item", 501, "Show Cat Sanctuary Panel", False, True),
            ("separator",),
            ("item", 201, "All Chase Mouse Cursor", all(c.lock_chase_cursor for c in self.cats if c.enabled), True),
            ("item", 202, "All Stop Chasing Cursor", False, True),
            ("item", 203, "All Walk Freely", False, True),
            ("item", 204, "All Run (Zoomies!)", False, True),
            ("item", 205, "All Jump!", False, True),
            ("item", 206, "All Big Stretch", False, True),
            ("item", 207, "All Play & Bat", False, True),
            ("item", 208, "All Sleep on Taskbar (5+ min)", False, True),
            ("item", 209, "All Infinite Sleep (Toggle)", all(c.lock_infinite_sleep for c in self.cats if c.enabled), True),
            ("item", 210, "1-Cat Random Turn Mode", not self.all_cats_mode, True),
            ("separator",),
            ("submenu", "Wake Specific Cat", wake_submenu),
            ("submenu", "Active Cats", cats_submenu),
            ("submenu", "Rename Cats", rename_submenu),
            ("submenu", "Cat Size", size_submenu),
            ("separator",),
            ("item", 999, "Quit Desktop Cats", False, True),
        ]
        cmd = show_native_popup_menu(self.tray_msg_wnd.hwnd, gx, gy, menu_items)
        self._dispatch_menu_cmd(cmd, target_cat=None, menu_pos=(gx, gy))

    def _dispatch_menu_cmd(self, cmd: int, target_cat: DesktopCat | None, menu_pos: tuple[int, int] | None = None):
        if cmd == 0:
            return
        if target_cat is not None:
            if cmd == 101:
                target_cat.command_toggle_chase_cursor()
                if target_cat.lock_chase_cursor:
                    self._activate_single_cat(target_cat)
            elif cmd == 102:
                self._activate_single_cat(target_cat)
                target_cat.command_walk(self.metrics)
            elif cmd == 103:
                self._activate_single_cat(target_cat)
                target_cat.command_run(self.metrics)
            elif cmd == 104:
                self._activate_single_cat(target_cat)
                target_cat.command_jump(self.metrics)
            elif cmd == 105:
                self._activate_single_cat(target_cat)
                target_cat.command_stretch()
            elif cmd == 106:
                self._activate_single_cat(target_cat)
                target_cat.command_play()
            elif cmd == 107:
                target_cat.waiting_for_turn = True
                target_cat.command_sleep_on_taskbar(self.metrics, self.cats)
            elif cmd == 108:
                self.open_rename_dialog(target_cat, near_pos=menu_pos)
            elif cmd == 109:
                was_inf = target_cat.lock_infinite_sleep
                target_cat.command_toggle_infinite_sleep(self.metrics, self.cats)
                if was_inf and not target_cat.lock_infinite_sleep:
                    self._activate_single_cat(target_cat)
            elif cmd == 110:
                self.wake_specific_cat(target_cat)
            elif cmd == 502:
                self.set_cat_enabled(target_cat, False)

        if cmd == 201:
            self.command_all("chase_on")
        elif cmd == 202:
            self.command_all("chase_off")
        elif cmd == 203:
            self.command_all("walk")
        elif cmd == 204:
            self.command_all("run")
        elif cmd == 205:
            self.command_all("jump")
        elif cmd == 206:
            self.command_all("stretch")
        elif cmd == 207:
            self.command_all("play")
        elif cmd == 208:
            self.command_all("sleep")
        elif cmd == 209:
            self.command_all("infinite_sleep_toggle")
        elif cmd == 210:
            self.resume_single_cat_rotation()
        elif 300 <= cmd < 304:
            c = self.cats[cmd - 300]
            self.set_cat_enabled(c, not c.enabled)
        elif cmd == 310:
            for c in self.cats:
                self.set_cat_enabled(c, True)
        elif 350 <= cmd < 354:
            self.open_rename_dialog(self.cats[cmd - 350], near_pos=menu_pos)
        elif 370 <= cmd < 374:
            self.wake_specific_cat(self.cats[cmd - 370])
        elif 400 <= cmd <= 700:
            new_size = cmd - 400
            if any(px == new_size for px, _ in SIZE_PRESETS):
                self.change_scale(new_size)
        elif cmd == 501:
            self.show_control_panel()
        elif cmd == 999:
            self.quit_app()

        self._refresh_panel_labels()

    # ---------------- Global Multi-Cat Actions ----------------

    def set_cat_enabled(self, cat: DesktopCat, enabled: bool):
        cat.enabled = bool(enabled)
        wnd = self.windows[cat.id]
        if cat.enabled:
            wnd.show()
        else:
            wnd.hide()
        if cat.id in self._cat_vars:
            self._cat_vars[cat.id].set(cat.enabled)
        self._persist_settings()
        self._refresh_panel_labels()

    def change_scale(self, new_px: int):
        self.bank.set_scale(new_px)
        for wnd in self.windows.values():
            wnd.resize_canvas(self.bank.canvas_w, self.bank.canvas_h)
        if hasattr(self, "_size_var"):
            self._size_var.set(new_px)
        self._persist_settings()

    def command_all(self, action: str):
        active = [c for c in self.cats if c.enabled]
        if not active:
            for c in self.cats:
                self.set_cat_enabled(c, True)
            active = self.cats

        if action == "chase_toggle":
            any_not_locked = any(not c.lock_chase_cursor for c in active)
            if any_not_locked:
                self.all_cats_mode = True
                self._group_nap_remaining = 0.0
            for c in active:
                c.command_toggle_chase_cursor(any_not_locked)
        elif action == "chase_on":
            self.all_cats_mode = True
            self._group_nap_remaining = 0.0
            for c in active:
                c.command_toggle_chase_cursor(True)
        elif action == "chase_off":
            for c in active:
                c.command_toggle_chase_cursor(False)
        elif action in ("walk", "run", "jump", "stretch", "play"):
            # Manually specified with ALL cats -> wake all active cats together!
            self.all_cats_mode = True
            self._group_nap_remaining = 0.0
            for c in active:
                c.waiting_for_turn = False
                if action == "walk":
                    c.command_walk(self.metrics)
                elif action == "run":
                    c.command_run(self.metrics)
                elif action == "jump":
                    c.command_jump(self.metrics)
                elif action == "stretch":
                    c.command_stretch()
                elif action == "play":
                    c.command_play()
        elif action == "sleep":
            # Group 5-minute nap on taskbar; afterwards 1 random cat wakes up into turn rotation
            self.all_cats_mode = False
            self._group_nap_remaining = 300.0
            for c in active:
                c.waiting_for_turn = True
                c.command_sleep_on_taskbar(self.metrics, self.cats, infinite=False)
        elif action == "infinite_sleep_toggle":
            any_not_inf = any(not c.lock_infinite_sleep for c in active)
            if any_not_inf:
                self.all_cats_mode = False
                self._group_nap_remaining = 0.0
                for c in active:
                    c.command_toggle_infinite_sleep(self.metrics, self.cats, enable=True)
            else:
                for c in active:
                    c.lock_infinite_sleep = False
                # Resume default 1-random-cat-awake rotation when waking from infinite sleep
                self.resume_single_cat_rotation()
                return
        self._refresh_panel_labels()

    # ---------------- Sleek DPI-Responsive & Resizable Control Panel UI ----------------

    def _build_control_panel(self):
        self._tk_photos: dict[str, tk.PhotoImage] = {}
        self._cat_vars: dict[str, tk.BooleanVar] = {}
        self._name_labels: dict[str, tk.Label] = {}
        self._status_labels: dict[str, tk.Label] = {}
        self._wake_btn_refs: dict[str, tk.Button] = {}
        self._chase_btn_refs: dict[str, tk.Button] = {}
        self._inf_sleep_btn_refs: dict[str, tk.Button] = {}

        # Configure root grid so resizing expands content smoothly while keeping header & footer anchored
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        # 1. Header Bar (Stacked title + subtitle so they NEVER collide at any DPI!)
        hdr = tk.Frame(self.root, bg="#181E2E", padx=18, pady=12)
        hdr.grid(row=0, column=0, sticky="ew")

        tk.Label(
            hdr,
            text="🐾 Desktop Cat Sanctuary",
            font=("Segoe UI Semibold", 13),
            fg="#F8FAFC",
            bg="#181E2E",
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            hdr,
            text="Click a cat's name or ✏️ to rename  •  Drag cats to toss  •  Click/stroke to pet  •  Right-click any cat",
            font=("Segoe UI", 8),
            fg="#94A3B8",
            bg="#181E2E",
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        # 2. Main Center Area (4 Cat Cards + Command All Grid)
        main_area = tk.Frame(self.root, bg="#121621", padx=16, pady=10)
        main_area.grid(row=1, column=0, sticky="nsew")
        main_area.grid_columnconfigure(0, weight=1)

        cards_wrap = tk.Frame(main_area, bg="#121621")
        cards_wrap.grid(row=0, column=0, sticky="nsew")
        main_area.grid_rowconfigure(0, weight=1)

        for idx, cat in enumerate(self.cats):
            cards_wrap.grid_rowconfigure(idx, weight=1)
            cards_wrap.grid_columnconfigure(0, weight=1)

            card = tk.Frame(
                cards_wrap,
                bg="#1B2234",
                highlightbackground="#2A344D",
                highlightthickness=1,
                padx=12,
                pady=7,
            )
            card.grid(row=idx, column=0, sticky="nsew", pady=4)
            card.grid_columnconfigure(1, weight=1)

            photo = pil_to_tk_photo(self.bank.portraits[cat.id], (50, 50))
            self._tk_photos[cat.id] = photo

            tk.Label(card, image=photo, bg="#1B2234").grid(row=0, column=0, padx=(0, 10), sticky="w")

            info = tk.Frame(card, bg="#1B2234")
            info.grid(row=0, column=1, sticky="ew", padx=(0, 12))

            top_row = tk.Frame(info, bg="#1B2234")
            top_row.pack(fill="x")

            name_lbl = tk.Label(
                top_row,
                text=cat.name,
                font=("Segoe UI Semibold", 10),
                fg=cat.accent,
                bg="#1B2234",
                cursor="hand2",
            )
            name_lbl.pack(side="left")
            name_lbl.bind("<Button-1>", lambda _e, c=cat: self.open_rename_dialog(c))
            self._name_labels[cat.id] = name_lbl

            edit_btn = tk.Button(
                top_row,
                text="✏️",
                command=lambda c=cat: self.open_rename_dialog(c),
                font=("Segoe UI", 8),
                fg="#94A3B8",
                bg="#1B2234",
                activebackground="#28344F",
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=4,
                pady=0,
                cursor="hand2",
            )
            edit_btn.pack(side="left", padx=(3, 0))

            tk.Label(
                top_row,
                text=f"•  {cat.breed}",
                font=("Segoe UI", 9),
                fg="#94A3B8",
                bg="#1B2234",
            ).pack(side="left", padx=(4, 0))

            st_lbl = tk.Label(
                info,
                text=cat.status_text,
                font=("Segoe UI", 9),
                fg="#CBD5E1",
                bg="#1B2234",
                anchor="w",
            )
            st_lbl.pack(fill="x", pady=(2, 0))
            self._status_labels[cat.id] = st_lbl

            ctrls = tk.Frame(card, bg="#1B2234")
            ctrls.grid(row=0, column=2, sticky="e")

            wake_b = self._make_small_btn(
                ctrls,
                "☀️ Wake",
                lambda c=cat: self.wake_specific_cat(c),
            )
            wake_b.pack(side="left", padx=3)
            self._wake_btn_refs[cat.id] = wake_b

            chase_b = self._make_small_btn(
                ctrls,
                "🎯 Chase",
                lambda c=cat: (
                    c.command_toggle_chase_cursor(),
                    self._activate_single_cat(c) if c.lock_chase_cursor else None,
                    self._refresh_panel_labels(),
                ),
            )
            chase_b.pack(side="left", padx=3)
            self._chase_btn_refs[cat.id] = chase_b

            self._make_small_btn(
                ctrls,
                "🦘 Jump",
                lambda c=cat: (self._activate_single_cat(c), c.command_jump(self.metrics), self._refresh_panel_labels()),
            ).pack(side="left", padx=3)

            self._make_small_btn(
                ctrls,
                "😴 Nap",
                lambda c=cat: (
                    setattr(c, "waiting_for_turn", True),
                    c.command_sleep_on_taskbar(self.metrics, self.cats, infinite=False),
                    self._refresh_panel_labels(),
                ),
            ).pack(side="left", padx=3)

            inf_b = self._make_small_btn(
                ctrls,
                "🌙 ∞ Sleep",
                lambda c=cat: (
                    c.command_toggle_infinite_sleep(self.metrics, self.cats),
                    self._activate_single_cat(c) if not c.lock_infinite_sleep else None,
                    self._refresh_panel_labels(),
                ),
            )
            inf_b.pack(side="left", padx=3)
            self._inf_sleep_btn_refs[cat.id] = inf_b

            var = tk.BooleanVar(value=cat.enabled)
            self._cat_vars[cat.id] = var
            cb = tk.Checkbutton(
                ctrls,
                text="On",
                variable=var,
                command=lambda c=cat, v=var: self.set_cat_enabled(c, v.get()),
                font=("Segoe UI", 9),
                fg="#E2E8F0",
                bg="#1B2234",
                selectcolor="#0F172A",
                activebackground="#1B2234",
                activeforeground="#FFFFFF",
            )
            cb.pack(side="left", padx=(8, 2))

        # Command All Cats Section (Responsive uniform grid!)
        cmd_box = tk.Frame(main_area, bg="#121621", pady=8)
        cmd_box.grid(row=1, column=0, sticky="ew")

        cmd_hdr = tk.Frame(cmd_box, bg="#121621")
        cmd_hdr.pack(fill="x", pady=(2, 6))

        tk.Label(
            cmd_hdr,
            text="COMMAND ALL CATS",
            font=("Segoe UI Semibold", 8),
            fg="#64748B",
            bg="#121621",
            anchor="w",
        ).pack(side="left")

        self._turn_mode_btn = self._make_small_btn(
            cmd_hdr,
            "🔄 Mode: 1 Random Cat Awake",
            self.resume_single_cat_rotation,
            bg="#1E293B",
            padx=8,
            pady=2,
        )
        self._turn_mode_btn.pack(side="right")

        grid_r1 = tk.Frame(cmd_box, bg="#121621")
        grid_r1.pack(fill="x", pady=2)
        for col_i, (label, act, bg_col) in enumerate([
            ("🚶 Walk Freely", "walk", "#243049"),
            ("⚡ Run / Zoomies", "run", "#243049"),
            ("🦘 Jump!", "jump", "#243049"),
            ("🧘 Stretch", "stretch", "#243049"),
        ]):
            grid_r1.grid_columnconfigure(col_i, weight=1, uniform="r1")
            self._make_action_btn(grid_r1, label, lambda a=act: self.command_all(a), bg=bg_col).grid(
                row=0, column=col_i, sticky="ew", padx=3
            )

        grid_r2 = tk.Frame(cmd_box, bg="#121621")
        grid_r2.pack(fill="x", pady=(5, 0))
        for col_i in range(4):
            grid_r2.grid_columnconfigure(col_i, weight=1, uniform="r2")

        self._all_chase_btn = self._make_action_btn(
            grid_r2, "🎯 Chase Mouse", lambda: self.command_all("chase_toggle"), bg="#7C3AED"
        )
        self._all_chase_btn.grid(row=0, column=0, sticky="ew", padx=3)

        self._make_action_btn(grid_r2, "🐾 Play & Bat", lambda: self.command_all("play"), bg="#243049").grid(
            row=0, column=1, sticky="ew", padx=3
        )
        self._make_action_btn(
            grid_r2, "😴 Sleep on Taskbar", lambda: self.command_all("sleep"), bg="#1E3A5F"
        ).grid(row=0, column=2, sticky="ew", padx=3)

        self._all_inf_sleep_btn = self._make_action_btn(
            grid_r2, "🌙 Infinite Sleep", lambda: self.command_all("infinite_sleep_toggle"), bg="#1E3A5F"
        )
        self._all_inf_sleep_btn.grid(row=0, column=3, sticky="ew", padx=3)

        # 3. Footer Bar (Always anchored cleanly at bottom!)
        footer = tk.Frame(self.root, bg="#181E2E", padx=16, pady=10)
        footer.grid(row=2, column=0, sticky="ew")

        tk.Label(footer, text="Cat Size:", font=("Segoe UI", 9), fg="#94A3B8", bg="#181E2E").pack(
            side="left", padx=(0, 4)
        )
        self._size_var = tk.IntVar(value=self.bank.scale_px)
        for px, short in [(112, "S"), (152, "M"), (184, "L"), (216, "XL")]:
            rb = tk.Radiobutton(
                footer,
                text=short,
                variable=self._size_var,
                value=px,
                command=lambda p=px: self.change_scale(p),
                font=("Segoe UI Semibold", 9),
                fg="#E2E8F0",
                bg="#181E2E",
                selectcolor="#0F172A",
                activebackground="#181E2E",
                activeforeground="#F59E42",
            )
            rb.pack(side="left", padx=3)

        self._make_small_btn(footer, "❌ Quit All", self.quit_app, bg="#7F1D1D", padx=10, pady=5).pack(
            side="right", padx=(8, 0)
        )
        self._make_small_btn(
            footer, "🔽 Hide to System Tray", self.hide_control_panel, bg="#334155", padx=10, pady=5
        ).pack(side="right")

        self._refresh_panel_labels()

    def _make_small_btn(self, parent, text: str, cmd, bg: str = "#28344F", padx: int = 8, pady: int = 4) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            font=("Segoe UI", 8),
            fg="#F1F5F9",
            bg=bg,
            activebackground="#3B4D75",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )

    def _make_action_btn(self, parent, text: str, cmd, bg: str = "#243049") -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            font=("Segoe UI Semibold", 9),
            fg="#F8FAFC",
            bg=bg,
            activebackground="#384B73",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=10,
            pady=7,
            cursor="hand2",
        )

    def _refresh_panel_labels(self):
        if not self._running:
            return
        for cat in self.cats:
            nlbl = self._name_labels.get(cat.id)
            if nlbl is not None and nlbl.cget("text") != cat.name:
                nlbl.configure(text=cat.name)
            lbl = self._status_labels.get(cat.id)
            if lbl is not None:
                txt = cat.status_text if cat.enabled else "Resting off-screen (Hidden)"
                lbl.configure(text=txt)
            wbtn = self._wake_btn_refs.get(cat.id)
            if wbtn is not None:
                is_awake = cat.enabled and not cat.is_sleeping_or_heading_to_sleep
                wbtn.configure(
                    text="☀️ Awake" if is_awake else "☀️ Wake",
                    bg="#15803D" if is_awake else "#28344F",
                )
            cbtn = self._chase_btn_refs.get(cat.id)
            if cbtn is not None:
                cbtn.configure(bg="#7C3AED" if cat.lock_chase_cursor else "#28344F")
            ibtn = self._inf_sleep_btn_refs.get(cat.id)
            if ibtn is not None:
                ibtn.configure(bg="#0284C7" if cat.lock_infinite_sleep else "#28344F")

        if hasattr(self, "_all_chase_btn"):
            any_locked = any(c.lock_chase_cursor and c.enabled for c in self.cats)
            self._all_chase_btn.configure(
                text="🎯 Stop Chasing" if any_locked else "🎯 Chase Mouse",
                bg="#9333EA" if any_locked else "#2D3B59",
            )

        if hasattr(self, "_turn_mode_btn"):
            if self.all_cats_mode:
                self._turn_mode_btn.configure(
                    text="🔄 Resume 1-Cat Turn Mode (All Awake)",
                    bg="#0F766E",
                )
            else:
                self._turn_mode_btn.configure(
                    text="🔄 Mode: 1 Random Cat Awake",
                    bg="#1E293B",
                )

        if hasattr(self, "_all_inf_sleep_btn"):
            any_inf = any(c.lock_infinite_sleep and c.enabled for c in self.cats)
            self._all_inf_sleep_btn.configure(
                text="☀️ Wake ∞ Sleep" if any_inf else "🌙 Infinite Sleep",
                bg="#0284C7" if any_inf else "#1E3A5F",
            )

    def show_control_panel(self):
        self.root.deiconify()
        self.root.lift()

    def hide_control_panel(self):
        self.root.withdraw()

    def toggle_control_panel(self):
        if self.root.state() == "withdrawn":
            self.show_control_panel()
        else:
            self.hide_control_panel()

    # ---------------- 60 FPS Main Simulation Loop ----------------

    def _tick(self):
        if not self._running:
            return

        # Process queued Win32 tray & cat window input events safely outside WndProc!
        self.tray_msg_wnd.process_events()
        if not self._running:
            return
        for wnd in list(self.windows.values()):
            wnd.process_events()
            if not self._running:
                return

        now = time.perf_counter()
        raw_dt = now - self._last_tick
        self._last_tick = now
        dt = 0.016 if raw_dt > 0.1 else max(0.001, raw_dt)

        self._metrics_timer += dt
        if self._metrics_timer >= 2.0:
            self._metrics_timer = 0.0
            self.metrics = get_desktop_metrics()

        self._topmost_timer += dt
        reassert_top = False
        if self._topmost_timer >= 1.2:
            self._topmost_timer = 0.0
            reassert_top = True

        self.cursor_tracker.update(get_cursor_pos(), dt)
        self._update_rotation(dt)

        for cat in self.cats:
            wnd = self.windows[cat.id]
            if not cat.enabled:
                continue

            cat.update(dt, self.cursor_tracker, self.metrics, self.cats)
            bgra_bytes = self.bank.render_frame(
                cat.id,
                cat.row,
                cat.col,
                cat.facing_right,
                cat.particles if cat.particles else None,
            )
            rx, ry = cat.render_pos
            wnd.update_frame(bgra_bytes, rx, ry)
            if reassert_top:
                wnd.raise_topmost()

        self._ui_refresh_timer += dt
        if self._ui_refresh_timer >= 0.25:
            self._ui_refresh_timer = 0.0
            if self.root.state() != "withdrawn":
                self._refresh_panel_labels()

        self.root.after(16, self._tick)

    def quit_app(self):
        if not self._running:
            return
        self._running = False
        try:
            self.tray_icon.destroy()
        except Exception:
            pass
        try:
            self.tray_msg_wnd.destroy()
        except Exception:
            pass
        for wnd in self.windows.values():
            try:
                wnd.destroy()
            except Exception:
                pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.mainloop()
