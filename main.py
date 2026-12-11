import argparse
import os
import sys

# Ensure frozen PyInstaller bundle always locates bundled Tcl/Tk libraries cleanly
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    tcl_dir = os.path.join(sys._MEIPASS, "_tcl_data")
    tk_dir = os.path.join(sys._MEIPASS, "_tk_data")
    if os.path.isdir(tcl_dir):
        os.environ["TCL_LIBRARY"] = tcl_dir
    if os.path.isdir(tk_dir):
        os.environ["TK_LIBRARY"] = tk_dir

# Ensure src/ is on sys.path
SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from app import DesktopCatSanctuaryApp


def main():
    parser = argparse.ArgumentParser(description="Interactive Windows Desktop Cat Pets")
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start with the Cat Sanctuary control panel hidden in the Windows system tray",
    )
    parser.add_argument(
        "--self-test",
        type=float,
        default=0.0,
        help="Run live for N seconds to verify rendering and AI transitions, then exit cleanly",
    )
    args = parser.parse_args()

    app = DesktopCatSanctuaryApp(start_minimized=args.minimized)
    if args.self_test > 0:
        ms = int(args.self_test * 1000)
        app.root.after(ms, app.quit_app)
    app.run()


if __name__ == "__main__":
    main()
