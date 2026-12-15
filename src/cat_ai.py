import math
import random
import time
from sprites import (
    ROW_IDLE,
    ROW_WALK,
    ROW_RUN,
    ROW_SIT_LOOK,
    ROW_SLEEP,
    ROW_JUMP,
    ROW_PLAY,
    ROW_STRETCH,
    SpriteBank,
)

# Cat behavior states
STATE_IDLE = "idle"
STATE_SIT_LOOK = "sit_look"
STATE_WALK = "walk"
STATE_RUN = "run"
STATE_JUMP = "jump"
STATE_STRETCH = "stretch"
STATE_PLAY = "play"
STATE_GO_TASKBAR = "go_taskbar"
STATE_SLEEP_ENTER = "sleep_enter"
STATE_SLEEP = "sleep"
STATE_SLEEP_WAKE = "sleep_wake"
STATE_CHASE_CURSOR = "chase_cursor"
STATE_DRAGGED = "dragged"
STATE_FALLING = "falling"

FRIENDLY_STATE_LABELS = {
    STATE_IDLE: "Sitting & Blinking",
    STATE_SIT_LOOK: "Looking Around",
    STATE_WALK: "Walking Freely",
    STATE_RUN: "Running (Zoomies!)",
    STATE_JUMP: "Jumping!",
    STATE_STRETCH: "Stretching",
    STATE_PLAY: "Playing & Batting",
    STATE_GO_TASKBAR: "Heading to Taskbar",
    STATE_SLEEP_ENTER: "Curling Up on Taskbar",
    STATE_SLEEP: "Sleeping on Taskbar",
    STATE_SLEEP_WAKE: "Waking Up",
    STATE_CHASE_CURSOR: "Chasing Cursor!",
    STATE_DRAGGED: "Picked Up!",
    STATE_FALLING: "Landing...",
}


class CursorTracker:
    """Tracks live mouse cursor position, velocity, and playful mouse-wiggle gestures."""

    def __init__(self, initial_pos: tuple[int, int]):
        self.x, self.y = initial_pos
        self.vx = 0.0
        self.vy = 0.0
        self.speed = 0.0
        self._prev_vx = 0.0
        self.wiggle_score = 0.0
        self.idle_time = 0.0

    def update(self, pos: tuple[int, int], dt: float):
        if dt <= 1e-4:
            return
        nx, ny = pos
        dx = nx - self.x
        dy = ny - self.y
        self.vx = dx / dt
        self.vy = dy / dt
        self.speed = math.hypot(self.vx, self.vy)

        if self.speed < 25.0:
            self.idle_time += dt
        else:
            self.idle_time = 0.0

        # Detect rapid horizontal/vertical mouse shake ("pspsps / laser wiggle")
        reversal = (self.vx * self._prev_vx < -40000.0) and (abs(dx) > 8)
        if reversal or self.speed > 1400.0:
            self.wiggle_score = min(4.0, self.wiggle_score + (1.35 if reversal else 0.35))
        else:
            self.wiggle_score = max(0.0, self.wiggle_score - dt * 1.8)

        if abs(self.vx) > 60.0:
            self._prev_vx = self.vx
        self.x, self.y = nx, ny


class DesktopCat:
    """Autonomous & interactive desktop cat entity with 2D screen roaming, taskbar napping, physics, and cursor chase."""

    def __init__(self, spec: dict, bank: SpriteBank, start_x: float, start_y: float):
        self.spec = spec
        self.id = spec["id"]
        self.name = spec["name"]
        self.breed = spec["breed"]
        self.accent = spec["accent"]
        self.bank = bank

        self.enabled = True
        self.x = float(start_x)
        self.y = float(start_y)
        self.facing_right = random.choice([True, False])

        # Persistent mode flags
        self.lock_chase_cursor = False    # Continuous cursor-chase toggle
        self.lock_infinite_sleep = False  # Indefinite sleep toggle
        self.waiting_for_turn = False     # Asleep on taskbar waiting for active cat's shift to end

        # State & animation fields
        self.state = STATE_IDLE
        self.state_timer = 0.0
        self.state_duration = 3.0
        self.row = ROW_IDLE
        self.col = 0
        self.anim_acc = 0.0

        # Blink sub-timer during idle
        self._blink_cooldown = random.uniform(2.0, 4.5)
        self._blinking = False
        self._blink_step = 0

        # Movement target
        self.target_x = self.x
        self.target_y = self.y
        self.vx = 0.0
        self.vy = 0.0

        # Parabolic jump state
        self.jump_start_x = self.x
        self.jump_start_y = self.y
        self.jump_end_x = self.x
        self.jump_end_y = self.y
        self.jump_arc_h = 110.0
        self.jump_duration = 0.75
        self.jump_next_state = STATE_IDLE
        self._visual_y_offset = 0.0

        # Play batting loops
        self._play_cycles_left = 2
        self._play_forward = True

        # Cursor chase temporary burst timer (when triggered by mouse wiggle)
        self._temp_chase_remaining = 0.0
        self._chase_bat_timer = 0.0
        self._pounce_cooldown = 1.5

        # Energy / nap rhythm
        self.energy = random.uniform(0.45, 0.95)
        self._social_cooldown = 4.0

        # Dragging & petting tracking
        self.is_mouse_down = False
        self._drag_started = False
        self._down_mouse_x = 0
        self._down_mouse_y = 0
        self._grab_offset_x = 0.0
        self._grab_offset_y = 0.0
        self._drag_history: list[tuple[float, float, float]] = []
        self._fall_floor_y = self.y
        self._pet_stroke_acc = 0.0
        self._last_hover_x = None
        self._heart_cooldown = 0.0

        # Floating visual particles (local window coordinates)
        self.particles: list[dict] = []
        self._zzz_timer = 0.0

    @property
    def is_sleeping_or_heading_to_sleep(self) -> bool:
        return self.state in (STATE_SLEEP, STATE_SLEEP_ENTER, STATE_GO_TASKBAR)

    @property
    def status_text(self) -> str:
        if self.lock_infinite_sleep and self.state in (STATE_SLEEP, STATE_SLEEP_ENTER, STATE_GO_TASKBAR):
            if self.state == STATE_GO_TASKBAR:
                return "Heading to Taskbar (∞ Sleep)"
            return "Sleeping Indefinitely (∞)"
        if self.waiting_for_turn and self.state == STATE_SLEEP:
            return "Sleeping on Taskbar (Next Turn)"
        return FRIENDLY_STATE_LABELS.get(self.state, self.state.title())

    @property
    def render_pos(self) -> tuple[int, int]:
        """Top-left screen pixel coordinate for LayeredCatWindow."""
        wx = int(round(self.x - self.bank.foot_x))
        wy = int(round((self.y + self._visual_y_offset) - self.bank.foot_y))
        return wx, wy

    def spawn_particle(self, kind: str, offset_x: float = 0.0, offset_y: float = -0.58, vx: float = 0.0, vy: float = -26.0, size_ratio: float = 0.16, life: float = 1.25):
        s = self.bank.scale_px
        px = self.bank.foot_x + offset_x * s + (12 if self.facing_right else -12)
        py = self.bank.foot_y + offset_y * s
        self.particles.append({
            "kind": kind,
            "x": px,
            "y": py,
            "vx": vx,
            "vy": vy,
            "size": max(14, int(round(s * size_ratio))),
            "age": 0.0,
            "life": life,
            "alpha": 1.0,
        })

    def _update_particles(self, dt: float):
        if not self.particles:
            return
        alive = []
        for p in self.particles:
            p["age"] += dt
            if p["age"] >= p["life"]:
                continue
            u = p["age"] / p["life"]
            p["x"] += p["vx"] * dt + math.sin(p["age"] * 5.0) * 8.0 * dt
            p["y"] += p["vy"] * dt
            # Fade in fast, fade out smoothly
            if u < 0.15:
                p["alpha"] = u / 0.15
            elif u > 0.6:
                p["alpha"] = max(0.0, 1.0 - (u - 0.6) / 0.4)
            else:
                p["alpha"] = 1.0
            alive.append(p)
        self.particles = alive

    # ---------------- Interactive Mouse Handlers ----------------

    def handle_mouse_down(self, gx: int, gy: int):
        self.is_mouse_down = True
        self._drag_started = False
        self._down_mouse_x = gx
        self._down_mouse_y = gy
        self._grab_offset_x = self.x - gx
        self._grab_offset_y = self.y - gy
        self._drag_history = [(time.perf_counter(), float(gx), float(gy))]

    def handle_mouse_move(self, gx: int, gy: int, metrics: dict):
        if self.is_mouse_down:
            dist = math.hypot(gx - self._down_mouse_x, gy - self._down_mouse_y)
            if not self._drag_started and dist > 7.0:
                self._drag_started = True
                self._enter_state(STATE_DRAGGED)

            if self._drag_started:
                now = time.perf_counter()
                self.x = float(gx + self._grab_offset_x)
                self.y = float(gy + self._grab_offset_y)
                self._visual_y_offset = 0.0
                self._drag_history.append((now, float(gx), float(gy)))
                if len(self._drag_history) > 8:
                    self._drag_history.pop(0)
                if len(self._drag_history) >= 2:
                    dx = self._drag_history[-1][1] - self._drag_history[-2][1]
                    if abs(dx) > 2.5:
                        self.facing_right = dx > 0
            return

        # Hover petting detection (gentle strokes across the cat!)
        if self._last_hover_x is not None:
            step = abs(gx - self._last_hover_x)
            if 2 <= step <= 45:
                self._pet_stroke_acc += step
                if self._pet_stroke_acc >= 95.0:
                    self._pet_stroke_acc = 0.0
                    self.pet()
        self._last_hover_x = gx

    def handle_mouse_up(self, gx: int, gy: int, metrics: dict):
        was_dragging = self._drag_started
        self.is_mouse_down = False
        self._drag_started = False

        if was_dragging:
            # Compute release throw velocity from recent drag history
            now = time.perf_counter()
            vx, vy = 0.0, 0.0
            recent = [h for h in self._drag_history if now - h[0] <= 0.14]
            if len(recent) >= 2:
                dt = max(0.016, recent[-1][0] - recent[0][0])
                vx = (recent[-1][1] - recent[0][1]) / dt
                vy = (recent[-1][2] - recent[0][2]) / dt
                vx = max(-1100.0, min(1100.0, vx * 0.65))
                vy = max(-950.0, min(900.0, vy * 0.65))

            tb_y = float(metrics["taskbar_y"])
            # Decide landing floor: if dropped near taskbar or thrown downward toward bottom, land on taskbar;
            # otherwise land cleanly on the 2D desktop plane near release spot (with subtle gravity settle)!
            if self.y >= tb_y - 110 or (vy > 320.0 and self.y >= tb_y - 320):
                self._fall_floor_y = tb_y
            else:
                min_y = float(metrics["work_top"] + int(self.bank.scale_px * 0.75))
                land_y = min(tb_y, max(min_y, self.y + max(18.0, min(95.0, vy * 0.12 + 28.0))))
                self._fall_floor_y = land_y

            self.vx = vx
            self.vy = min(vy, -90.0) if abs(vx) > 180.0 else vy
            self._enter_state(STATE_FALLING)
        else:
            # Simple gentle click on the cat -> Pet & affectionate reaction!
            self.pet()

    def pet(self):
        """Pet the cat: emit floating hearts and react affectionately."""
        if self._heart_cooldown <= 0.0:
            self.spawn_particle("heart", offset_x=random.uniform(-0.12, 0.12), offset_y=-0.62, vx=random.uniform(-14, 14), vy=-34.0, size_ratio=0.17, life=1.35)
            self._heart_cooldown = 0.28

        self.energy = min(1.0, self.energy + 0.08)
        if self.state in (STATE_SLEEP, STATE_SLEEP_ENTER):
            # Purr peacefully in sleep with a floating heart without cutting the nap short
            return
        elif self.state in (STATE_IDLE, STATE_SIT_LOOK, STATE_WALK):
            if random.random() < 0.55:
                self.command_play()
            else:
                self.command_stretch()

    # ---------------- Explicit User / Menu Commands ----------------

    def place_sleeping_on_taskbar(self, metrics: dict, other_cats: list["DesktopCat"] | None = None, waiting_turn: bool = True):
        """Immediately place the cat peacefully curled up asleep on an open taskbar spot (used at startup)."""
        self.lock_chase_cursor = False
        self._temp_chase_remaining = 0.0
        self._visual_y_offset = 0.0
        self.waiting_for_turn = waiting_turn
        tb_y = float(metrics["taskbar_y"])
        self.x = self._choose_taskbar_spot(metrics, other_cats or [])
        self.y = tb_y
        self.target_x = self.x
        self.target_y = tb_y
        self._enter_state(STATE_SLEEP)
        self.col = random.choice([5, 6, 7])

    def wake_up_for_turn(self):
        """Wake this sleeping cat up to take the active shift on screen."""
        self.waiting_for_turn = False
        self.lock_infinite_sleep = False
        self.energy = random.uniform(0.72, 0.96)
        if self.state == STATE_SLEEP:
            self._enter_state(STATE_SLEEP_WAKE)
        elif self.state in (STATE_SLEEP_ENTER, STATE_GO_TASKBAR):
            self._enter_state(STATE_STRETCH)

    def command_walk(self, metrics: dict):
        self.lock_chase_cursor = False
        self.lock_infinite_sleep = False
        self.waiting_for_turn = False
        self._temp_chase_remaining = 0.0
        self._pick_roam_target(metrics, prefer_far=False)
        self._enter_state(STATE_WALK)

    def command_run(self, metrics: dict):
        self.lock_chase_cursor = False
        self.lock_infinite_sleep = False
        self.waiting_for_turn = False
        self._temp_chase_remaining = 0.0
        self._pick_roam_target(metrics, prefer_far=True)
        self._enter_state(STATE_RUN)

    def command_jump(self, metrics: dict, target: tuple[float, float] | None = None, next_state: str = STATE_IDLE):
        self.lock_infinite_sleep = False
        self.waiting_for_turn = False
        if self.state in (STATE_SLEEP, STATE_SLEEP_ENTER):
            self._visual_y_offset = 0.0
        if target is None:
             step_x = random.uniform(140, 260) * (1.0 if self.facing_right else -1.0)
             tx = max(metrics["work_left"] + 70, min(metrics["work_right"] - 70, self.x + step_x))
             if abs(tx - self.x) < 60:
                 self.facing_right = not self.facing_right
                 tx = max(metrics["work_left"] + 70, min(metrics["work_right"] - 70, self.x - step_x))
             ty = max(metrics["work_top"] + 120, min(float(metrics["taskbar_y"]), self.y + random.uniform(-45, 45)))
        else:
            tx, ty = target

        self._start_jump(tx, ty, arc_h=random.uniform(95.0, 155.0), next_state=next_state)

    def command_stretch(self):
        self.lock_infinite_sleep = False
        self.waiting_for_turn = False
        self._visual_y_offset = 0.0
        self._enter_state(STATE_STRETCH)

    def command_play(self):
        self.lock_infinite_sleep = False
        self.waiting_for_turn = False
        self._visual_y_offset = 0.0
        self._play_cycles_left = random.randint(2, 3)
        self._enter_state(STATE_PLAY)

    def command_sleep_on_taskbar(self, metrics: dict, other_cats: list["DesktopCat"] | None = None, infinite: bool = False):
        self.lock_chase_cursor = False
        self.lock_infinite_sleep = bool(infinite)
        self._temp_chase_remaining = 0.0
        self._visual_y_offset = 0.0
        tb_y = float(metrics["taskbar_y"])

        # If already peacefully asleep on taskbar, just update the infinite lock without restarting curl animation
        if self.state in (STATE_SLEEP, STATE_SLEEP_ENTER) and abs(self.y - tb_y) <= 12.0:
            self.y = tb_y
            return

        # Pick a cozy spot on the taskbar not crowded by another sleeping cat
        spot_x = self._choose_taskbar_spot(metrics, other_cats or [])
        if abs(self.y - tb_y) <= 6.0 and abs(self.x - spot_x) <= 60.0:
            self.y = tb_y
            self._enter_state(STATE_SLEEP_ENTER)
        else:
            self.target_x = spot_x
            self.target_y = tb_y
            self._enter_state(STATE_GO_TASKBAR)

    def command_toggle_infinite_sleep(self, metrics: dict, other_cats: list["DesktopCat"] | None = None, enable: bool | None = None):
        if enable is None:
            new_val = not self.lock_infinite_sleep
        else:
            new_val = bool(enable)

        if new_val:
            self.command_sleep_on_taskbar(metrics, other_cats, infinite=True)
        else:
            self.lock_infinite_sleep = False
            if self.state == STATE_SLEEP:
                self._enter_state(STATE_SLEEP_WAKE)
            elif self.state in (STATE_SLEEP_ENTER, STATE_GO_TASKBAR):
                self._enter_state(STATE_IDLE)

    def command_toggle_chase_cursor(self, enable: bool | None = None):
        if enable is None:
            self.lock_chase_cursor = not self.lock_chase_cursor
        else:
            self.lock_chase_cursor = bool(enable)

        if self.lock_chase_cursor:
            self.lock_infinite_sleep = False
            self.waiting_for_turn = False
            self._visual_y_offset = 0.0
            self.spawn_particle("alert", offset_y=-0.68, vy=-18.0, size_ratio=0.19, life=0.85)
            self._enter_state(STATE_CHASE_CURSOR)
        else:
            self._temp_chase_remaining = 0.0
            if self.state == STATE_CHASE_CURSOR:
                self._enter_state(STATE_IDLE)

    # ---------------- Internal AI Helpers ----------------

    def _choose_taskbar_spot(self, metrics: dict, other_cats: list["DesktopCat"]) -> float:
        left = float(metrics["taskbar_left"] + 110)
        right = float(metrics["taskbar_right"] - 180)
        if right <= left:
            return (left + right) * 0.5

        # Prefer near current X if unobstructed, else sample candidates
        candidates = [max(left, min(right, self.x + random.uniform(-120, 120)))]
        candidates.extend(random.uniform(left, right) for _ in range(10))

        occupied_xs = [
            c.x for c in other_cats
            if c is not self and c.enabled and (abs(c.y - metrics["taskbar_y"]) < 30 or c.state == STATE_GO_TASKBAR)
        ]
        if not occupied_xs:
            return candidates[0]

        best_x = candidates[0]
        best_clearance = -1.0
        for cx in candidates:
            clearance = min(abs(cx - ox) for ox in occupied_xs)
            if clearance > best_clearance:
                best_clearance = clearance
                best_x = cx
                if clearance >= self.bank.scale_px * 1.15:
                    break
        return best_x

    def _pick_roam_target(self, metrics: dict, prefer_far: bool = False):
        pad_x = max(75, int(self.bank.scale_px * 0.55))
        min_x = float(metrics["work_left"] + pad_x)
        max_x = float(metrics["work_right"] - pad_x)
        min_y = float(metrics["work_top"] + int(self.bank.scale_px * 0.85))
        tb_y = float(metrics["taskbar_y"])

        # 30% chance to stroll along the taskbar ledge, 70% chance to roam freely across the 2D screen!
        if not prefer_far and random.random() < 0.28:
            self.target_y = tb_y
            dist = random.uniform(180, 620) * random.choice([-1.0, 1.0])
            self.target_x = max(min_x, min(max_x, self.x + dist))
            if abs(self.target_x - self.x) < 100:
                self.target_x = random.uniform(min_x, max_x)
        else:
            for _ in range(6):
                tx = random.uniform(min_x, max_x)
                ty = random.uniform(min_y, tb_y)
                d = math.hypot(tx - self.x, ty - self.y)
                if (prefer_far and d >= 420.0) or (not prefer_far and 160.0 <= d <= 780.0):
                    self.target_x, self.target_y = tx, ty
                    return
            self.target_x = random.uniform(min_x, max_x)
            self.target_y = random.uniform(min_y, tb_y)

    def _start_jump(self, tx: float, ty: float, arc_h: float = 120.0, next_state: str = STATE_IDLE):
        self.jump_start_x = self.x
        self.jump_start_y = self.y
        self.jump_end_x = tx
        self.jump_end_y = ty
        dist = math.hypot(tx - self.x, ty - self.y)
        self.jump_arc_h = max(75.0, min(220.0, arc_h + dist * 0.12))
        self.jump_duration = max(0.62, min(0.98, 0.58 + dist / 1100.0))
        self.jump_next_state = next_state
        if abs(tx - self.x) > 6.0:
            self.facing_right = (tx > self.x)
        self._enter_state(STATE_JUMP)

    def _enter_state(self, new_state: str):
        self.state = new_state
        self.state_timer = 0.0
        self.anim_acc = 0.0
        self._visual_y_offset = 0.0

        if new_state == STATE_IDLE:
            self.row = ROW_IDLE
            self.col = 0
            self.state_duration = random.uniform(2.8, 6.2)
            self._blinking = False
            self._blink_cooldown = random.uniform(1.4, 3.5)
        elif new_state == STATE_SIT_LOOK:
            self.row = ROW_SIT_LOOK
            self.col = 0
            self.state_duration = random.uniform(2.2, 4.2)
        elif new_state == STATE_WALK:
            self.row = ROW_WALK
            self.col = 0
            self.state_duration = 14.0
        elif new_state == STATE_RUN:
            self.row = ROW_RUN
            self.col = 0
            self.state_duration = 10.0
        elif new_state == STATE_JUMP:
            self.row = ROW_JUMP
            self.col = 0
            self.state_duration = self.jump_duration
        elif new_state == STATE_STRETCH:
            self.row = ROW_STRETCH
            self.col = 0
        elif new_state == STATE_PLAY:
            self.row = ROW_PLAY
            self.col = 0
            self._play_forward = True
        elif new_state == STATE_GO_TASKBAR:
            self.row = ROW_WALK
            self.col = 0
            self.state_duration = 18.0
        elif new_state == STATE_SLEEP_ENTER:
            self.row = ROW_SLEEP
            self.col = 0
        elif new_state == STATE_SLEEP:
            self.row = ROW_SLEEP
            self.col = 5
            # Minimum 5-minute (300s) nap, up to ~8-10 minutes for extra sleepy cats
            self.state_duration = max(300.0, random.uniform(300.0, 480.0) * max(1.0, self.spec["sleepiness"]))
            self._zzz_timer = 0.4
        elif new_state == STATE_SLEEP_WAKE:
            self.row = ROW_SLEEP
            self.col = 5
        elif new_state == STATE_CHASE_CURSOR:
            self.row = ROW_RUN
            self.col = 0
            self._chase_bat_timer = 0.0
        elif new_state == STATE_DRAGGED:
            self.row = ROW_JUMP
            self.col = 3
        elif new_state == STATE_FALLING:
            self.row = ROW_JUMP
            self.col = 4

    # ---------------- Main 60 FPS Update Tick ----------------

    def update(self, dt: float, cursor: CursorTracker, metrics: dict, other_cats: list["DesktopCat"]):
        if not self.enabled:
            return

        self.state_timer += dt
        self._heart_cooldown = max(0.0, self._heart_cooldown - dt)
        self._pounce_cooldown = max(0.0, self._pounce_cooldown - dt)
        self._social_cooldown = max(0.0, self._social_cooldown - dt)
        self._update_particles(dt)

        # Clamp within virtual desktop bounds if monitor layout changes
        min_vx = float(metrics["virtual_left"] + 40)
        max_vx = float(metrics["virtual_right"] - 40)
        max_vy = float(metrics["virtual_bottom"] - 4)
        if self.state not in (STATE_DRAGGED, STATE_JUMP, STATE_FALLING):
            self.x = max(min_vx, min(max_vx, self.x))
            self.y = min(max_vy, self.y)

        # Check spontaneous mouse-wiggle cursor attraction during normal free-roam states!
        if (
            not self.lock_chase_cursor
            and self.state in (STATE_IDLE, STATE_SIT_LOOK, STATE_WALK, STATE_RUN)
            and cursor.wiggle_score >= 2.1
        ):
            dist_to_cursor = math.hypot(cursor.x - self.x, cursor.y - (self.y - self.bank.scale_px * 0.35))
            if dist_to_cursor <= 420.0 * self.spec["playfulness"]:
                self._temp_chase_remaining = random.uniform(9.0, 14.0)
                self.spawn_particle("alert", offset_y=-0.68, vy=-18.0, size_ratio=0.19, life=0.85)
                self._enter_state(STATE_CHASE_CURSOR)

        # Dispatch active state behavior
        if self.state == STATE_DRAGGED:
            self._tick_dragged(dt)
        elif self.state == STATE_FALLING:
            self._tick_falling(dt)
        elif self.state == STATE_JUMP:
            self._tick_jump(dt, metrics)
        elif self.state == STATE_CHASE_CURSOR:
            self._tick_chase_cursor(dt, cursor, metrics)
        elif self.state == STATE_GO_TASKBAR:
            self._tick_go_taskbar(dt, metrics)
        elif self.state == STATE_SLEEP_ENTER:
            self._tick_sleep_enter(dt)
        elif self.state == STATE_SLEEP:
            self._tick_sleep(dt, metrics)
        elif self.state == STATE_SLEEP_WAKE:
            self._tick_sleep_wake(dt)
        elif self.state == STATE_STRETCH:
            self._tick_stretch(dt, metrics)
        elif self.state == STATE_PLAY:
            self._tick_play(dt, metrics)
        elif self.state == STATE_WALK:
            self._tick_move(dt, metrics, other_cats, running=False)
        elif self.state == STATE_RUN:
            self._tick_move(dt, metrics, other_cats, running=True)
        elif self.state == STATE_SIT_LOOK:
            self._tick_sit_look(dt, cursor, metrics, other_cats)
        else:
            self._tick_idle(dt, cursor, metrics, other_cats)

    def _tick_dragged(self, dt: float):
        # Cute mid-air paw kick while held
        self.row = ROW_JUMP
        self.anim_acc += dt * 7.5
        frames = [2, 3, 4, 3]
        self.col = frames[int(self.anim_acc) % len(frames)]

    def _tick_falling(self, dt: float):
        gravity = 1850.0
        self.vy += gravity * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= (1.0 - min(0.9, 1.4 * dt))

        self.row = ROW_JUMP
        self.col = 3 if self.vy < -60 else (4 if self.vy < 180 else 5)
        # Compensate baked sprite lift
        self._visual_y_offset = self.bank.get_jump_baked_lift_px(self.id, self.col)

        if self.y >= self._fall_floor_y:
            self.y = self._fall_floor_y
            self._visual_y_offset = 0.0
            self.vx = 0.0
            self.vy = 0.0
            if self.lock_infinite_sleep or self.waiting_for_turn:
                self._enter_state(STATE_SLEEP_ENTER)
            else:
                self._enter_state(STATE_IDLE)
                self.row = ROW_JUMP
                self.col = 6

    def _tick_jump(self, dt: float, metrics: dict):
        # Phases:
        # 0.00..0.18 -> crouch frames 0, 1 on ground
        # 0.18..0.84 -> airborne parabola frames 2, 3, 4, 5
        # 0.84..1.00 -> landing frames 6, 7 on destination ground
        u = min(1.0, self.state_timer / max(0.2, self.jump_duration))
        self.row = ROW_JUMP

        if u < 0.17:
            self.col = 0 if u < 0.085 else 1
            self._visual_y_offset = 0.0
        elif u < 0.85:
            air_u = (u - 0.17) / (0.85 - 0.17)
            self.x = self.jump_start_x + (self.jump_end_x - self.jump_start_x) * air_u
            base_y = self.jump_start_y + (self.jump_end_y - self.jump_start_y) * air_u
            parabola = -4.0 * self.jump_arc_h * air_u * (1.0 - air_u)
            self.y = base_y

            if air_u < 0.25:
                self.col = 2
            elif air_u < 0.50:
                self.col = 3
            elif air_u < 0.78:
                self.col = 4
            else:
                self.col = 5

            # Add back baked sprite lift so visual height = exact parabola!
            baked = self.bank.get_jump_baked_lift_px(self.id, self.col)
            self._visual_y_offset = parabola + baked
        else:
            self.x = self.jump_end_x
            self.y = self.jump_end_y
            self.col = 6 if u < 0.92 else 7
            self._visual_y_offset = 0.0

        if u >= 1.0:
            self.x = self.jump_end_x
            self.y = self.jump_end_y
            self._visual_y_offset = 0.0
            self.energy = max(0.05, self.energy - 0.06)
            nxt = self.jump_next_state
            self.jump_next_state = STATE_IDLE
            self._enter_state(nxt)

    def _tick_chase_cursor(self, dt: float, cursor: CursorTracker, metrics: dict):
        if not self.lock_chase_cursor:
            self._temp_chase_remaining -= dt
            if self._temp_chase_remaining <= 0.0:
                self._enter_state(STATE_IDLE)
                return

        # Aim paws right near the cursor tip (cursor_x, cursor_y + slight offset so paws bat the arrow!)
        pad_x = 48.0
        aim_y = max(
            float(metrics["virtual_top"] + int(self.bank.scale_px * 0.65)),
            min(float(metrics["taskbar_y"]), float(cursor.y + self.bank.scale_px * 0.22)),
        )
        aim_x = max(
            float(metrics["virtual_left"] + pad_x),
            min(float(metrics["virtual_right"] - pad_x), float(cursor.x)),
        )

        dx = cursor.x - self.x
        if abs(dx) > 10.0:
            self.facing_right = (dx > 0)

        # Keep slight horizontal standoff (~38px) so cat sits right beside cursor and swats it with paws!
        standoff = -40.0 if self.facing_right else 40.0
        goal_x = aim_x + standoff
        goal_y = aim_y
        dist = math.hypot(goal_x - self.x, goal_y - self.y)

        # Mid-chase pounce jump if cursor is medium-far and pounce cooldown ready!
        if 170.0 <= dist <= 380.0 and self._pounce_cooldown <= 0.0 and random.random() < dt * 2.2:
            self._pounce_cooldown = random.uniform(2.4, 4.2)
            self._start_jump(goal_x, goal_y, arc_h=115.0, next_state=STATE_CHASE_CURSOR)
            return

        if dist > 48.0:
            # Sprint or brisk walk depending on distance
            running = dist > 105.0
            speed = self.spec["run_speed"] * 1.12 if running else self.spec["walk_speed"] * 1.35
            step = min(dist, speed * dt)
            self.x += ((goal_x - self.x) / dist) * step
            self.y += ((goal_y - self.y) / dist) * step

            self.row = ROW_RUN if running else ROW_WALK
            fps = 16.5 if running else 12.5
            self.anim_acc += dt * fps
            self.col = int(self.anim_acc) % 8
        else:
            # Caught the cursor! Bat playfully at it with paws (ROW_PLAY), or watch intently if cursor has been parked long
            if cursor.idle_time > 5.5:
                self.row = ROW_IDLE
                self._tick_blink_frames(dt)
            else:
                self.row = ROW_PLAY
                self.anim_acc += dt * 11.5
                bat_seq = [2, 3, 4, 5, 4, 3]
                self.col = bat_seq[int(self.anim_acc) % len(bat_seq)]

    def _tick_go_taskbar(self, dt: float, metrics: dict):
        tb_y = float(metrics["taskbar_y"])
        self.target_y = tb_y
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = math.hypot(dx, dy)

        if abs(dx) > 8.0:
            self.facing_right = dx > 0

        # When within jumping range (~190px) and above the taskbar, hop cleanly onto the taskbar!
        if dist <= 195.0 and abs(self.y - tb_y) > 14.0:
            self._start_jump(self.target_x, tb_y, arc_h=95.0, next_state=STATE_SLEEP_ENTER)
            return

        if dist <= 12.0:
            self.x = self.target_x
            self.y = tb_y
            # Cute pre-nap stretch 45% of the time, else curl straight into sleep
            if random.random() < 0.45:
                self._enter_state(STATE_STRETCH)
                self._next_after_stretch = STATE_SLEEP_ENTER
            else:
                self._enter_state(STATE_SLEEP_ENTER)
            return

        running = dist > 380.0
        speed = self.spec["run_speed"] * 0.85 if running else self.spec["walk_speed"] * 1.1
        step = min(dist, speed * dt)
        self.x += (dx / dist) * step
        self.y += (dy / dist) * step
        self.row = ROW_RUN if running else ROW_WALK
        self.anim_acc += dt * (15.0 if running else 11.5)
        self.col = int(self.anim_acc) % 8

    def _tick_sleep_enter(self, dt: float):
        self.row = ROW_SLEEP
        self.anim_acc += dt * 6.5
        idx = min(5, int(self.anim_acc))
        self.col = idx
        if self.anim_acc >= 6.0:
            self._enter_state(STATE_SLEEP)

    def _tick_sleep(self, dt: float, metrics: dict):
        # Stay anchored cleanly to taskbar top if sleeping on taskbar
        tb_y = float(metrics["taskbar_y"])
        if abs(self.y - tb_y) < 35.0:
            self.y = tb_y

        self.row = ROW_SLEEP
        self.anim_acc += dt * 1.35
        breath_seq = [5, 6, 7, 6]
        self.col = breath_seq[int(self.anim_acc) % len(breath_seq)]
        self.energy = min(1.0, self.energy + dt * 0.045)

        # Emit peaceful floating "Zzz" bubbles
        self._zzz_timer -= dt
        if self._zzz_timer <= 0.0:
            self._zzz_timer = random.uniform(1.5, 2.3)
            self.spawn_particle(
                "zzz",
                offset_x=0.10 if self.facing_right else -0.10,
                offset_y=-0.36,
                vx=8.0 if self.facing_right else -8.0,
                vy=-20.0,
                size_ratio=random.uniform(0.13, 0.17),
                life=1.9,
            )

        if not self.lock_infinite_sleep and not self.waiting_for_turn and self.state_timer >= self.state_duration:
            self._enter_state(STATE_SLEEP_WAKE)

    def _tick_sleep_wake(self, dt: float):
        self.row = ROW_SLEEP
        self.anim_acc += dt * 6.5
        idx = max(0, 5 - int(self.anim_acc))
        self.col = idx
        if self.anim_acc >= 6.0:
            # Real cats almost always do a big stretch right after waking up!
            self._next_after_stretch = STATE_IDLE
            self._enter_state(STATE_STRETCH)

    def _tick_stretch(self, dt: float, metrics: dict):
        self.row = ROW_STRETCH
        # Hold the deep satisfying stretch frames (3, 4, 5) slightly longer
        schedule = [0, 1, 2, 3, 3, 4, 4, 4, 5, 5, 6, 7]
        self.anim_acc += dt * 6.5
        step = int(self.anim_acc)
        if step >= len(schedule):
            nxt = getattr(self, "_next_after_stretch", STATE_IDLE)
            self._next_after_stretch = STATE_IDLE
            self._enter_state(nxt)
        else:
            self.col = schedule[step]

    def _tick_play(self, dt: float, metrics: dict):
        self.row = ROW_PLAY
        # Sequence: 0, 1 -> [2, 3, 4, 5, 4, 3] * cycles -> 6, 7
        bat_loop = [2, 3, 4, 5, 4, 3]
        full_seq = [0, 1] + bat_loop * self._play_cycles_left + [6, 7]
        self.anim_acc += dt * 9.5
        step = int(self.anim_acc)
        if step >= len(full_seq):
            self.energy = max(0.05, self.energy - 0.05)
            self._enter_state(STATE_IDLE)
        else:
            self.col = full_seq[step]

    def _tick_move(self, dt: float, metrics: dict, other_cats: list["DesktopCat"], running: bool):
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = math.hypot(dx, dy)

        if abs(dx) > 10.0:
            self.facing_right = dx > 0

        speed = self.spec["run_speed"] if running else self.spec["walk_speed"]
        if dist <= 12.0 or self.state_timer >= self.state_duration:
            self.energy = max(0.0, self.energy - (0.09 if running else 0.04))
            # Occasionally chain right into a jump, play, or stretch at the end of a sprint/walk!
            r = random.random()
            if running and r < 0.32:
                self.command_jump(metrics)
            elif r < 0.16:
                self.command_stretch()
            elif r < 0.28:
                self.command_play()
            else:
                self._enter_state(STATE_IDLE)
            return

        # Spontaneous mid-run joyous leap!
        if running and dist > 200.0 and random.random() < dt * 0.45:
            ux, uy = dx / dist, dy / dist
            leap_d = min(dist, random.uniform(160.0, 250.0))
            self._start_jump(self.x + ux * leap_d, self.y + uy * leap_d, arc_h=110.0, next_state=STATE_RUN)
            return

        step = min(dist, speed * dt)
        self.x += (dx / dist) * step
        self.y += (dy / dist) * step

        self.row = ROW_RUN if running else ROW_WALK
        fps = 15.5 if running else 11.2
        self.anim_acc += dt * fps
        self.col = int(self.anim_acc) % 8

    def _tick_blink_frames(self, dt: float):
        if not self._blinking:
            self.col = 0
            self._blink_cooldown -= dt
            if self._blink_cooldown <= 0.0:
                self._blinking = True
                self.anim_acc = 0.0
        else:
            self.anim_acc += dt * 13.0
            seq = [2, 3, 4, 5, 6, 7]
            idx = int(self.anim_acc)
            if idx >= len(seq):
                self._blinking = False
                self.col = 0
                self._blink_cooldown = random.uniform(2.0, 4.8)
            else:
                self.col = seq[idx]

    def _tick_sit_look(self, dt: float, cursor: CursorTracker, metrics: dict, other_cats: list["DesktopCat"]):
        self.row = ROW_SIT_LOOK
        self.anim_acc += dt * 5.5
        seq = [0, 1, 2, 3, 4, 5, 6, 7, 6, 5]
        self.col = seq[int(self.anim_acc) % len(seq)]

        # Subtle head/facing awareness toward nearby cursor
        if math.hypot(cursor.x - self.x, cursor.y - self.y) < 280.0 and abs(cursor.x - self.x) > 25:
            self.facing_right = cursor.x > self.x

        if self.state_timer >= self.state_duration:
            self._choose_next_autonomous_action(cursor, metrics, other_cats)

    def _tick_idle(self, dt: float, cursor: CursorTracker, metrics: dict, other_cats: list["DesktopCat"]):
        self.row = ROW_IDLE
        self._tick_blink_frames(dt)

        # Social play check: if another active idle/walking cat comes close, face each other & play!
        if self._social_cooldown <= 0.0:
            for other in other_cats:
                if other is not self and other.enabled and other.state in (STATE_IDLE, STATE_SIT_LOOK, STATE_WALK):
                    d = math.hypot(other.x - self.x, other.y - self.y)
                    if 45.0 <= d <= 135.0 and random.random() < dt * 0.9:
                        self.facing_right = other.x > self.x
                        other.facing_right = self.x > other.x
                        self._social_cooldown = 16.0
                        other._social_cooldown = 16.0
                        self.spawn_particle("note", offset_y=-0.62, vy=-22.0, size_ratio=0.16, life=1.1)
                        self.command_play()
                        other.command_play()
                        return

        if self.state_timer >= self.state_duration:
            self._choose_next_autonomous_action(cursor, metrics, other_cats)

    def _choose_next_autonomous_action(self, cursor: CursorTracker, metrics: dict, other_cats: list["DesktopCat"]):
        if self.lock_chase_cursor:
            self._enter_state(STATE_CHASE_CURSOR)
            return

        # Sleepy check -> head to the Windows taskbar for a cozy nap!
        sleep_chance = (1.0 - self.energy) * 0.48 * self.spec["sleepiness"]
        if self.energy < 0.28 or random.random() < sleep_chance * 0.42:
            self.command_sleep_on_taskbar(metrics, other_cats)
            return

        # Check if mouse moved recently nearby -> spontaneous playful cursor chase!
        cursor_dist = math.hypot(cursor.x - self.x, cursor.y - self.y)
        if cursor.idle_time < 1.5 and cursor_dist < 550.0 and random.random() < 0.20 * self.spec["playfulness"]:
            self._temp_chase_remaining = random.uniform(7.0, 12.0)
            self.spawn_particle("alert", offset_y=-0.68, vy=-18.0, size_ratio=0.19, life=0.85)
            self._enter_state(STATE_CHASE_CURSOR)
            return

        roll = random.random()
        if roll < 0.36:
            self.command_walk(metrics)
        elif roll < 0.54:
            self.command_run(metrics)
        elif roll < 0.67:
            self.command_jump(metrics)
        elif roll < 0.78:
            self.command_play()
        elif roll < 0.88:
            self.command_stretch()
        else:
            self._enter_state(STATE_SIT_LOOK)
