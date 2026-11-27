"""Acquire the fixed public SciFact retrieval release without running upstream code."""

import hashlib
import io
import json
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip"
MD5 = "5f7d1de60b170fc8027bb7898e2efca1"
MEMBERS = (
    "scifact/corpus.jsonl", "scifact/queries.jsonl",
    "scifact/qrels/train.tsv", "scifact/qrels/test.tsv",
)


def acquire():
    target = ROOT / "data"
    target.mkdir(exist_ok=True)
    archive = target / "scifact.zip"
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            content = response.read(10_000_001)
        if len(content) > 10_000_000:
            raise ValueError("Unexpectedly large SciFact release")
        archive.write_bytes(content)
    content = archive.read_bytes()
    if hashlib.md5(content).hexdigest() != MD5:
        raise ValueError("SciFact checksum differs from the official BEIR release")
    manifest = {"url": URL, "bytes": len(content), "md5": MD5,
                "sha256": hashlib.sha256(content).hexdigest(), "files": []}
    with zipfile.ZipFile(io.BytesIO(content)) as release:
        for member in MEMBERS:
            info = release.getinfo(member)
            if info.file_size > 30_000_000:
                raise ValueError("Unexpected member size")
            raw = release.read(member)
            destination = target / member
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
            manifest["files"].append({"path": member, "bytes": len(raw),
                                      "sha256": hashlib.sha256(raw).hexdigest(),
                                      "lines": len(raw.splitlines())})
    (ROOT / "results/source-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    acquire()
