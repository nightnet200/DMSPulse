import tomllib
from pathlib import Path

import dmspulse


def test_package_version_matches_project_metadata():
    project_root = Path(__file__).resolve().parents[1]
    metadata = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["project"]["version"] == dmspulse.__version__ == "2.0.0"