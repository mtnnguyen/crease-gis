"""Download the SPL goalie tracking data into data/raw/.

Usage:  python -m creasegis.fetch_data

Does a shallow, sparse clone of Sport-Performance-Lab/SPL-Open-Data so only
hockey/goalie/data is downloaded (~50 MB), then copies it into data/raw/.
Requires git.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .load import RAW_DIR

REPO_URL = "https://github.com/Sport-Performance-Lab/SPL-Open-Data.git"
SUBDIR = "hockey/goalie/data"


def fetch(dest: Path = RAW_DIR) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "spl"
        subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", REPO_URL, str(clone)],
                       check=True)
        subprocess.run(["git", "-C", str(clone), "sparse-checkout", "set", SUBDIR], check=True)
        shutil.copytree(clone / SUBDIR, dest, dirs_exist_ok=True)
    n = len(list(dest.glob("*/*/HK_GL_*.json")))
    print(f"{n} shot files in {dest}")
    return n


if __name__ == "__main__":
    fetch()
