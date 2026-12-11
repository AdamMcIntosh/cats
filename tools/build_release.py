import os
import shutil
import subprocess
import sys
import zipfile

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RELEASE_DIR = os.path.join(ROOT_DIR, "release")
BUILD_WORK_DIR = os.path.join(ROOT_DIR, "build_tmp")
ICON_PATH = os.path.join(ROOT_DIR, "assets", "app_icon.ico")
CSC_PATH = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

EXCLUDES = [
    "scipy", "sklearn", "pygame", "pytest", "fastapi", "uvicorn",
    "starlette", "pydantic", "httpx", "requests", "bs4", "soupsieve",
    "dulwich", "poetry", "virtualenv", "zmq", "matplotlib", "pandas",
    "PIL.ImageQt",
]


def run_cmd(cmd: list[str], cwd: str = ROOT_DIR):
    print(">>", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def stage_clean_assets(stage_dir: str) -> str:
    """Copy only runtime PNG sprites + metadata + icon (skip raw JPG originals) to keep installer slim."""
    dst = os.path.join(stage_dir, "assets")
    os.makedirs(dst, exist_ok=True)
    for fname in ["ginger.png", "grey.png", "white.png", "brown.png", "sprites_meta.json", "app_icon.ico"]:
        shutil.copy2(os.path.join(ROOT_DIR, "assets", fname), os.path.join(dst, fname))
    return dst


def main():
    if os.path.exists(BUILD_WORK_DIR):
        shutil.rmtree(BUILD_WORK_DIR)
    os.makedirs(BUILD_WORK_DIR, exist_ok=True)
    os.makedirs(RELEASE_DIR, exist_ok=True)

    clean_assets = stage_clean_assets(BUILD_WORK_DIR)
    dist_onedir = os.path.join(BUILD_WORK_DIR, "dist_onedir")

    # Explicitly locate Tcl/Tk data directories on Python 3.13 so standalone EXEs work on any PC
    import tkinter as _tk
    _r = _tk.Tk()
    _r.withdraw()
    tcl_lib = os.path.normpath(_r.tk.eval("set tcl_library"))
    tk_lib = os.path.normpath(_r.tk.eval("set tk_library"))
    _r.destroy()
    tcl_parent = os.path.dirname(tcl_lib)
    tcl8_dir = os.path.join(tcl_parent, "tcl8")

    common_args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--noconsole",
        "--icon", ICON_PATH,
        "--paths", os.path.join(ROOT_DIR, "src"),
        "--add-data", f"{clean_assets};assets",
        "--add-data", f"{tcl_lib};_tcl_data",
        "--add-data", f"{tk_lib};_tk_data",
    ]
    if os.path.isdir(tcl8_dir):
        common_args.extend(["--add-data", f"{tcl8_dir};tcl8"])
    for ex in EXCLUDES:
        common_args.extend(["--exclude-module", ex])

    # 1. Build fast-startup --onedir bundle for the Windows Setup Installer
    print("\n=== [1/4] Building Standalone App Bundle (PyInstaller --onedir) ===")
    run_cmd(
        common_args + [
            "--onedir",
            "--name", "DesktopCatSanctuary",
            "--distpath", dist_onedir,
            "--workpath", os.path.join(BUILD_WORK_DIR, "work_onedir"),
            "--specpath", BUILD_WORK_DIR,
            os.path.join(ROOT_DIR, "main.py"),
        ]
    )

    bundle_dir = os.path.join(dist_onedir, "DesktopCatSanctuary")

    # 2. Compile Uninstaller.exe into bundle_dir
    print("\n=== [2/4] Compiling Native Uninstaller.exe ===")
    uninst_exe = os.path.join(bundle_dir, "Uninstall.exe")
    run_cmd([
        CSC_PATH,
        "/nologo",
        "/optimize+",
        "/target:winexe",
        f"/win32icon:{ICON_PATH}",
        f"/out:{uninst_exe}",
        os.path.join(ROOT_DIR, "tools", "uninstaller.cs"),
    ])

    # Zip bundle_dir into payload.zip for Setup.exe
    payload_zip = os.path.join(BUILD_WORK_DIR, "payload.zip")
    print(f"Creating compressed payload {payload_zip} ...")
    with zipfile.ZipFile(payload_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for folder, _, files in os.walk(bundle_dir):
            for f in files:
                full = os.path.join(folder, f)
                rel = os.path.relpath(full, bundle_dir)
                zf.write(full, rel)

    # 3. Compile single-file Windows GUI Installer: DesktopCatSanctuary-Setup.exe
    print("\n=== [3/4] Compiling DesktopCatSanctuary-Setup.exe Windows Installer ===")
    setup_exe = os.path.join(RELEASE_DIR, "DesktopCatSanctuary-Setup.exe")
    run_cmd([
        CSC_PATH,
        "/nologo",
        "/optimize+",
        "/target:winexe",
        f"/win32icon:{ICON_PATH}",
        "/r:System.dll",
        "/r:System.Drawing.dll",
        "/r:System.Windows.Forms.dll",
        "/r:System.IO.Compression.dll",
        "/r:System.IO.Compression.FileSystem.dll",
        f"/res:{payload_zip},PayloadZip",
        f"/res:{ICON_PATH},AppIcon",
        f"/out:{setup_exe}",
        os.path.join(ROOT_DIR, "tools", "installer_gui.cs"),
    ])

    # 4. Also build single-file Portable .exe (zero-install option!)
    print("\n=== [4/4] Building Single-File Portable Executable ===")
    run_cmd(
        common_args + [
            "--onefile",
            "--name", "DesktopCatSanctuary-Portable",
            "--distpath", RELEASE_DIR,
            "--workpath", os.path.join(BUILD_WORK_DIR, "work_onefile"),
            "--specpath", BUILD_WORK_DIR,
            os.path.join(ROOT_DIR, "main.py"),
        ]
    )

    # If an installed copy already exists in %LOCALAPPDATA%\Programs\DesktopCatSanctuary, sync it in-place
    installed_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "DesktopCatSanctuary")
    if os.path.isdir(installed_dir):
        import time
        print(f"\nUpdating installed copy at {installed_dir} ...")
        subprocess.run(["taskkill", "/F", "/IM", "DesktopCatSanctuary.exe"], capture_output=True)
        time.sleep(1.2)
        shutil.copytree(bundle_dir, installed_dir, dirs_exist_ok=True)

    # Clean up temporary build artifacts
    shutil.rmtree(BUILD_WORK_DIR, ignore_errors=True)

    setup_mb = os.path.getsize(setup_exe) / (1024 * 1024)
    port_exe = os.path.join(RELEASE_DIR, "DesktopCatSanctuary-Portable.exe")
    port_mb = os.path.getsize(port_exe) / (1024 * 1024)
    print(f"\nSUCCESS!")
    print(f"  Installer : {setup_exe} ({setup_mb:.1f} MB)")
    print(f"  Portable  : {port_exe} ({port_mb:.1f} MB)")


if __name__ == "__main__":
    main()
