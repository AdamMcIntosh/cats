import os
import sys

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, SRC_DIR)

from win32_layered import get_desktop_metrics
from sprites import CAT_CATALOG, SpriteBank, ROW_WALK, ROW_RUN, ROW_JUMP, ROW_SLEEP, ROW_STRETCH, ROW_PLAY
from cat_ai import (
    CursorTracker,
    DesktopCat,
    STATE_WALK,
    STATE_RUN,
    STATE_JUMP,
    STATE_SLEEP,
    STATE_STRETCH,
    STATE_PLAY,
    STATE_CHASE_CURSOR,
)


def test_all_behaviors():
    metrics = get_desktop_metrics()
    bank = SpriteBank(152)
    assert len(CAT_CATALOG) == 4

    cats = [DesktopCat(spec, bank, 800 + i * 160, 700) for i, spec in enumerate(CAT_CATALOG)]
    cursor = CursorTracker((1200, 600))

    c0 = cats[0]

    # 1. Free 2D screen walk
    c0.command_walk(metrics)
    assert c0.state == STATE_WALK
    start_pos = (c0.x, c0.y)
    for _ in range(30):
        c0.update(1 / 60.0, cursor, metrics, cats)
    assert (c0.x, c0.y) != start_pos and c0.row == ROW_WALK

    # 2. Run / Zoomies
    c0.command_run(metrics)
    assert c0.state == STATE_RUN
    c0.update(1 / 60.0, cursor, metrics, cats)
    assert c0.row in (ROW_RUN, ROW_JUMP)

    # 3. Parabolic Jump
    c0.command_jump(metrics, target=(c0.x + 180, c0.y))
    assert c0.state == STATE_JUMP
    saw_airborne = False
    for _ in range(75):
        c0.update(1 / 60.0, cursor, metrics, cats)
        if c0._visual_y_offset < -20.0:
            saw_airborne = True
    assert saw_airborne, "Cat should lift smoothly along parabolic jump arc"

    # 4. Stretch & Play
    c0.command_stretch()
    assert c0.state == STATE_STRETCH
    c0.update(0.1, cursor, metrics, cats)
    assert c0.row == ROW_STRETCH

    c0.command_play()
    assert c0.state == STATE_PLAY
    c0.update(0.25, cursor, metrics, cats)
    assert c0.row == ROW_PLAY

    # 5. Navigate, jump onto, and sleep right on the Windows Taskbar!
    c2 = cats[2]
    c2.x, c2.y = 1000.0, float(metrics["taskbar_y"] - 140)
    c2.command_sleep_on_taskbar(metrics, cats)
    for _ in range(360):
        c2.update(1 / 60.0, cursor, metrics, cats)
        if c2.state == STATE_SLEEP:
            break
    assert c2.state == STATE_SLEEP, f"Expected STATE_SLEEP on taskbar, got {c2.state}"
    assert c2.state_duration >= 300.0, f"Expected >= 300s (5 min) nap duration, got {c2.state_duration}"
    assert abs(c2.y - metrics["taskbar_y"]) < 1.0, f"Expected cat on taskbar_y={metrics['taskbar_y']}, got {c2.y}"
    assert c2.row == ROW_SLEEP

    # 5b. Infinite Sleep toggle: never wakes up until toggled off!
    c2.command_toggle_infinite_sleep(metrics, cats, enable=True)
    assert c2.lock_infinite_sleep is True
    for _ in range(100):
        c2.update(20.0, cursor, metrics, cats)  # 2000 seconds (> 33 minutes!)
    assert c2.state == STATE_SLEEP, "Cat with Infinite Sleep toggled ON should remain asleep indefinitely"
    c2.command_toggle_infinite_sleep(metrics, cats, enable=False)
    assert c2.lock_infinite_sleep is False
    assert c2.state != STATE_SLEEP, "Toggling Infinite Sleep OFF should begin waking the cat"

    # 6. Chase mouse cursor & bat paws upon catching it!
    c1 = cats[1]
    c1.x, c1.y = 500.0, 500.0
    c1.command_toggle_chase_cursor(True)
    assert c1.state == STATE_CHASE_CURSOR
    for _ in range(180):
        cursor.update((900, 600), 1 / 60.0)
        c1.update(1 / 60.0, cursor, metrics, cats)
    assert abs(c1.x - 900) < 95.0, "Cat should chase and reach the mouse cursor"
    assert c1.row == ROW_PLAY, "Cat should bat paws playfully once it catches the cursor"

    # 7. Scale resizing
    bank.set_scale(184)
    frame_bytes = bank.render_frame("white", ROW_SLEEP, 6, False, c2.particles)
    assert len(frame_bytes) == bank.canvas_w * bank.canvas_h * 4

    # 8. App-level Single-Awake Random Rotation, Relay Handoff, All-Cats Override & Minimized Menu Actions
    from app import DesktopCatSanctuaryApp
    app = DesktopCatSanctuaryApp(start_minimized=True)
    try:
        # Enable all 4 cats for deterministic rotation test
        for c in app.cats:
            app.set_cat_enabled(c, True)
            c.lock_infinite_sleep = False
        app.resume_single_cat_rotation()

        awake_initial = [c for c in app.cats if not c.is_sleeping_or_heading_to_sleep]
        assert len(awake_initial) == 1, f"Expected exactly 1 awake cat by default, got {[c.id for c in awake_initial]}"
        first_id = awake_initial[0].id

        # Put the active cat to sleep and advance ticks until it reaches STATE_SLEEP -> next random cat MUST wake up!
        awake_initial[0].waiting_for_turn = True
        awake_initial[0].command_sleep_on_taskbar(app.metrics, app.cats)
        for _ in range(420):
            app._update_rotation(1 / 60.0)
            for c in app.cats:
                c.update(1 / 60.0, cursor, app.metrics, app.cats)
            awake_now = [c for c in app.cats if not c.is_sleeping_or_heading_to_sleep]
            if len(awake_now) == 1 and awake_now[0].id != first_id:
                break

        awake_after = [c for c in app.cats if not c.is_sleeping_or_heading_to_sleep]
        assert len(awake_after) == 1, f"Expected 1 cat awake after handoff, got {[c.id for c in awake_after]}"
        assert awake_after[0].id != first_id, "Expected a DIFFERENT random cat to wake up on handoff!"

        # Manually awakening a particular cat must sleep the current one AND NOT affect _random_queue!
        by_id = {c.id: c for c in app.cats}
        # Set up deterministic test state: ginger awake, others sleeping, queue = ['grey', 'brown', 'white']
        for cid, c in by_id.items():
            if cid == "ginger":
                c.wake_up_for_turn()
                c.command_walk(app.metrics)
            else:
                c.place_sleeping_on_taskbar(app.metrics, app.cats, waiting_turn=True)
        app._active_cat_id = "ginger"
        app._prev_active_cat_id = "ginger"
        app._random_queue = ["grey", "brown", "white"]
        queue_snapshot = list(app._random_queue)

        # Manually awaken 'white' (who is NOT at the front of the queue)
        app.wake_specific_cat(by_id["white"])
        assert by_id["ginger"].is_sleeping_or_heading_to_sleep, "Current awake cat (ginger) must go to sleep"
        assert not by_id["white"].is_sleeping_or_heading_to_sleep, "Manually selected cat (white) must wake up"
        assert app._random_queue == queue_snapshot, f"Random queue must remain untouched! Expected {queue_snapshot}, got {app._random_queue}"

        # Now let ginger finish curling to sleep and then put 'white' to sleep -> 'grey' (front of untouched queue) must wake next!
        by_id["ginger"].place_sleeping_on_taskbar(app.metrics, app.cats, waiting_turn=True)
        by_id["white"].place_sleeping_on_taskbar(app.metrics, app.cats, waiting_turn=True)
        app._update_rotation(1 / 60.0)
        assert not by_id["grey"].is_sleeping_or_heading_to_sleep, "Next cat from preserved random queue ('grey') must wake up!"
        assert app._random_queue[:2] == ["brown", "white"], f"Expected remaining queue ['brown', 'white'], got {app._random_queue}"

        # Manual All-Cats command wakes all 4 cats simultaneously
        app.command_all("walk")
        assert app.all_cats_mode is True
        awake_all = [c for c in app.cats if not c.is_sleeping_or_heading_to_sleep]
        assert len(awake_all) == 4, f"Expected all 4 cats awake on manual All-Cats command, got {len(awake_all)}"

        # Test tray/context menu commands while minimized to system tray
        app._dispatch_menu_cmd(208, None)  # All Sleep on Taskbar while withdrawn
        app._dispatch_menu_cmd(210, None)  # Resume 1-Cat Turn Mode while withdrawn
    finally:
        app.quit_app()

    print("ALL BEHAVIOR, ROTATION & MINIMIZED MENU TESTS PASSED!")


if __name__ == "__main__":
    test_all_behaviors()
