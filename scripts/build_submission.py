#!/usr/bin/env python3
"""Compose a policy prompt and package the single-model, adapter-free agent."""
import argparse
from pathlib import Path
import shutil
import tempfile
import time
import zipfile


def build(policy, output):
    source = Path(__file__).resolve().parents[1] / "submission"
    if source.resolve() == output.resolve():
        raise ValueError("Build to a distinct output directory")
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise ValueError('Output must be a regular directory')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.bear_build_', dir=output.parent) as temporary:
        stage = Path(temporary) / 'submission'
        shutil.copytree(source, stage, symlinks=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        common = (source / "prompts/common.md").read_text()
        specific = (source / f"prompts/{policy}_policy.md").read_text()
        (stage / "prompts/system.md").write_text(common + "\n\n" + specific)
        archive_path = output.with_suffix(".zip")
        staged_archive = Path(temporary) / 'submission.zip'
        with zipfile.ZipFile(staged_archive, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(stage.rglob("*")):
                if path.is_symlink():
                    raise ValueError("Symlinks are not allowed")
                if path.is_file() and "__pycache__" not in path.parts:
                    archive.write(path, path.relative_to(stage))
        # Preserve old generated output while publishing a clean directory, so a
        # renamed skill never leaves an obsolete directory inside the new ZIP.
        if output.exists():
            output.rename(output.with_name(output.name + '.previous.' + str(time.time_ns())))
        stage.rename(output)
        staged_archive.replace(archive_path)
    return archive_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", choices=["fixed", "bear"], default="bear")
    parser.add_argument("--output", type=Path, default=Path("artifacts/submission"))
    args = parser.parse_args()
    print(build(args.policy, args.output))
