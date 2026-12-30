"""Regenerate just the checked-in project agents from config/crew.json."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vfx_skills.crew import profiles

if __name__ == "__main__":
    for path, content in profiles():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        print(path.name)
