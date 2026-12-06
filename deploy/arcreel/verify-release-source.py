#!/usr/bin/env python3
"""Compare a release source directory to the tracked contents of one ArcReel commit."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path


def manifest(repo: Path, commit: str) -> dict[str, str]:
    with subprocess.Popen(["git", "-C", str(repo), "archive", commit], stdout=subprocess.PIPE) as process:
        assert process.stdout is not None
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            hashes = {}
            for item in archive:
                if item.isfile():
                    stream = archive.extractfile(item)
                    assert stream is not None
                    with stream:
                        hashes[item.name] = hashlib.file_digest(stream, "sha256").hexdigest()
                elif item.issym():
                    hashes[item.name] = "link:" + item.linkname
        if process.wait():
            raise RuntimeError("could not archive the requested commit")
        return hashes


def check(tree: Path, expected: dict[str, str]) -> list[str]:
    changed = []
    for name, digest in expected.items():
        path = tree / name
        if path.is_symlink():
            actual = "link:" + os.readlink(path)
        elif path.is_file():
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            actual = "missing"
        if actual != digest:
            changed.append(f"{name} ({'missing' if actual == 'missing' else 'changed'})")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--repo", type=Path, default=Path("ArcReel"))
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--host", help="Read the release directory over SSH")
    args = parser.parse_args()
    commit = subprocess.check_output(
        ["git", "-C", str(args.repo), "rev-parse", "--verify", f"{args.commit}^{{commit}}"], text=True
    ).strip()
    tracked = manifest(args.repo, commit)
    if args.host:
        import inspect

        program = (
            "import hashlib, json, os, sys\nfrom pathlib import Path\n"
            + inspect.getsource(check)
            + "\nprint(json.dumps(check(Path(sys.argv[1]), json.load(sys.stdin))))"
        )
        response = subprocess.check_output(
            ["ssh", "-o", "BatchMode=yes", "--", args.host, shlex.join(["python3", "-c", program, str(args.tree)])],
            input=json.dumps(tracked),
            text=True,
        )
        changed = json.loads(response)
    else:
        changed = check(args.tree, tracked)
    print(f"{commit} · {len(tracked)} tracked paths · {len(changed)} differences")
    for item in changed:
        print(item)
    return int(bool(changed))


if __name__ == "__main__":
    sys.exit(main())
