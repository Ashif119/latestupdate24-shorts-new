import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def get_version(command):
    executable = shutil.which(command)
    if not executable:
        return None

    try:
        result = subprocess.run(
            [executable, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode == 0 and result.stdout:
            return result.stdout.splitlines()[0]
    except (OSError, subprocess.TimeoutExpired):
        pass

    return None


def run_health_check():
    required_dirs = ["config", "data", "src", "tests", "output"]
    directories = {
        name: (ROOT / name).is_dir()
        for name in required_dirs
    }

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")

    report = {
        "project": "LatestUpdate24 Shorts Automation",
        "python_version": sys.version.split()[0],
        "project_root": str(ROOT),
        "directories": directories,
        "ffmpeg_path": ffmpeg_path,
        "ffmpeg_version": get_version("ffmpeg"),
        "ffprobe_path": ffprobe_path,
        "ffprobe_version": get_version("ffprobe"),
    }

    ready = (
        all(directories.values())
        and report["ffmpeg_version"] is not None
        and report["ffprobe_version"] is not None
    )
    report["status"] = "ready" if ready else "needs_setup"
    return report


if __name__ == "__main__":
    report = run_health_check()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["status"] == "ready" else 1)
