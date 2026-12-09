# PyInstaller spec for the Windows build. Run from the repo root:
#   pyinstaller packaging/reelcut.spec --noconfirm
# Put ffmpeg.exe and ffprobe.exe in packaging/ffmpeg/ first (the release workflow does this).
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

root = Path(SPECPATH).parent
datas = [(str(root / "app" / "static"), "app/static")]
binaries = []
hiddenimports = collect_submodules("app") + collect_submodules("uvicorn") + ["multipart", "python_multipart"]

for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "cv2", "yt_dlp", "tokenizers", "av"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
datas += collect_data_files("googleapiclient")

ffmpeg_dir = root / "packaging" / "ffmpeg"
if ffmpeg_dir.is_dir():
    for exe in ffmpeg_dir.glob("*.exe"):
        binaries.append((str(exe), "ffmpeg"))

icon = root / "packaging" / "reelcut.ico"

a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "pytest", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ReelCut",
    console=True,  # the window shows the local address and closing it stops ReelCut
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ReelCut")
