"""Install a fresh checkout using only Python's standard library to get started."""

import argparse
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def environment_python(root):
    folder = "Scripts" if os.name == "nt" else "bin"
    executable = "python.exe" if os.name == "nt" else "python"
    return root / ".venv" / folder / executable


def initialize_files(root):
    """Create operator configuration only when it does not already exist."""
    try:
        with (root / ".env").open("x", encoding="utf-8") as target:
            target.write((root / ".env.example").read_text(encoding="utf-8"))
    except FileExistsError:
        pass
    for folder in ("music/inbox", "secrets", "projects/live"):
        (root / folder).mkdir(parents=True, exist_ok=True)


def check_installation():
    # Imported only after pip has installed the application into its environment.
    import resvg_py

    from autonomous_studio.config import Settings, telegram_environment
    from autonomous_studio.providers.music_catalog import load_catalog
    from autonomous_studio.rendering.ffmpeg import FFmpeg
    from autonomous_studio.rendering.semantic_assets import AssetCatalog
    from autonomous_studio.rendering.short_captions import caption_font
    from autonomous_studio.workflow.presentation import local_input

    failures = []
    pending = []

    def checked(label, action):
        try:
            action()
        except Exception as exc:
            # Configuration exceptions may contain supplied secrets in their details.
            print(f"[FAILED] {label} ({type(exc).__name__})")
            failures.append(label)
        else:
            print(f"[OK] {label}")

    def check_ffmpeg():
        media = FFmpeg()
        media.run(["-version"])
        filters = media.run(["-filters"]).stdout
        encoders = media.run(["-encoders"]).stdout
        missing = [name for name in ("subtitles", "loudnorm", "sidechaincompress")
                   if name not in filters]
        missing.extend(name for name in ("libx264", "aac") if name not in encoders)
        if missing:
            print("  Missing FFmpeg features: " + ", ".join(missing))
            raise RuntimeError("FFmpeg features missing")

    checked("FFmpeg encoding, captions and audio filters", check_ffmpeg)
    checked("Bundled SVG catalog", AssetCatalog.load)
    checked("SVG rasterizer", lambda: resvg_py.svg_to_bytes(
        svg_string='<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">'
        '<rect width="8" height="8" fill="red"/></svg>'
    ))
    checked("Caption font", caption_font)

    def check_resources():
        from autonomous_studio.rendering import semantic_diagrams

        if not semantic_diagrams.CHANNEL_LOGO.is_file():
            raise FileNotFoundError("channel logo")

    checked("Bundled channel logo", check_resources)
    try:
        settings = Settings.environment()
    except Exception:
        print("[ACTION] Correct invalid settings in .env or the process environment")
        return 1

    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
        if name == "GEMINI_API_KEY" and settings.tts_provider != "gemini":
            continue
        if os.getenv(name):
            print(f"[SET] {name} (provider access still requires a live project)")
        else:
            pending.append(f"Set {name} in .env")
    try:
        telegram_environment()
    except Exception:
        pending.append("Set the Telegram bot token, numeric chat ID and allowed user IDs in .env")
    else:
        print("[SET] Telegram configuration (connection not tested)")
    try:
        catalog_path = Path(settings.music_catalog).resolve()
        catalog = load_catalog(catalog_path)
        if not catalog.tracks:
            raise ValueError("empty music catalog")
        for track in catalog.tracks:
            local_input(catalog_path.parent, track.file)
            local_input(catalog_path.parent, track.license_evidence_file)
    except Exception:
        pending.append("Import downloaded music using studio music-import-batch (see README)")
    else:
        print(f"[OK] Music catalog and license files ({len(catalog.tracks)} tracks)")

    print("\nRemaining operator actions")
    for item in pending:
        print(f"[ACTION] {item}")
    print("[OPTIONAL] Configure YouTube Desktop OAuth and authorize your channel for uploads")
    print("[REVIEW] Confirm models, voice, budgets and channel branding before a paid project")
    print("\nStart the worker from this checkout after completing required actions")
    executable = ROOT / ".venv" / ("Scripts/studio.exe" if os.name == "nt" else "bin/studio")
    prefix = "& " if os.name == "nt" else ""
    print(f'  {prefix}"{executable}" --root projects/live worker')
    print("  Run one worker per bot. Verify /settings, then test a new topic.")
    print("\nLocal prerequisite checks failed." if failures else
          "\nLocal setup checks passed. Verify account access with your first live project.")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check the existing .venv installation"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        print("Python 3.12 or newer is required. Python 3.12 is the documented baseline.")
        return 1
    os.chdir(ROOT)
    python = environment_python(ROOT)
    if args.check:
        if not python.is_file():
            print("No .venv installation found. Run this command without --check first.")
            return 1
        if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
            return subprocess.run([str(python), str(Path(__file__).resolve()), "--check"],
                                  cwd=ROOT).returncode
        # Includes STUDIO_FFMPEG for checks that read the process environment directly.
        from autonomous_studio.config import load_local_env

        load_local_env()
        return check_installation()

    print("Preparing the local Python environment", flush=True)
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    subprocess.run([str(python), "-m", "pip", "install", "--upgrade", "pip"],
                   cwd=ROOT, check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-e", "."], cwd=ROOT, check=True)
    initialize_files(ROOT)
    print("\nApplication installed. Existing .env values preserved.", flush=True)
    return subprocess.run([str(python), str(Path(__file__).resolve()), "--check"],
                          cwd=ROOT).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Setup stopped ({type(exc).__name__}). Review the command output above.")
        sys.exit(1)
