"""Shared helpers for the Phase 7 lab: pinned hub revisions, artifact manifests, run records."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import time
from pathlib import Path
from typing import Any

LAB = Path(__file__).resolve().parent
DATA = LAB / "data"
ARTIFACTS = LAB / "artifacts"
RESULTS = LAB / "results"
CACHE = LAB / "cache"


def rows(name: str) -> list[dict[str, Any]]:
    path = DATA / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def to_dataset(records: list[dict[str, Any]]) -> Any:
    """A datasets.Dataset with a content fingerprint.

    datasets 5.2 cannot hash its own default fingerprint input under the installed pyarrow/dill
    (PicklingError on pyarrow's MonthDayNano); a SHA-256 of the records is deterministic anyway.
    """
    import pyarrow as pa
    from datasets import Dataset

    fingerprint = hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()[:32]
    return Dataset(pa.Table.from_pylist(records), fingerprint=fingerprint)


def pinned(repository: str) -> dict[str, str]:
    """Resolve a hub repository to an immutable commit and its declared licence (read-only call)."""
    from huggingface_hub import HfApi

    info = HfApi().model_info(repository)
    licence = getattr(info.card_data, "license", None) if info.card_data else None
    if not info.sha or len(info.sha) != 40:
        raise RuntimeError("Hub did not return an immutable revision for " + repository)
    return {"repository": repository, "revision": info.sha, "licence": str(licence or "unknown")}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest(directory: Path) -> list[dict[str, str]]:
    """SHA-256 of every file under an artifact directory, as {path, sha256} records sorted by path.

    Records rather than a {file: hash} map: a hash keyed by a name such as "tokenizer.json" reads
    like a credential to secret scanners. Refuses pickle-based weight formats.
    """
    files = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        if path.suffix in {".bin", ".pt", ".pth", ".pkl", ".pickle"}:
            raise RuntimeError("Unsafe weight format in artifact: " + path.name)
        files.append({"path": str(path.relative_to(directory)).replace(os.sep, "/"), "sha256": sha256_file(path)})
    return files


def recorded_files(result: dict[str, Any]) -> list[dict[str, str]]:
    """Artifact records from a result file (older results stored a {file: hash} map)."""
    if "artifact_files" in result:
        return list(result["artifact_files"])
    return [{"path": name, "sha256": digest} for name, digest in sorted(result["artifact_sha256"].items())]


def verify(directory: Path, expected: list[dict[str, str]]) -> None:
    actual = manifest(directory)
    if actual != sorted(expected, key=lambda item: item["path"]):
        raise RuntimeError("Artifact bytes differ from the recorded manifest: " + directory.name)


def environment() -> dict[str, Any]:
    import torch

    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "cpu_threads": torch.get_num_threads(),
        "torch": torch.__version__,
        "cuda": torch.cuda.is_available(),
    }


class Timer:
    def __enter__(self) -> Timer:
        self.started = time.perf_counter()
        return self

    def __exit__(self, *_: object) -> None:
        self.seconds = round(time.perf_counter() - self.started, 1)


def write_result(name: str, result: dict[str, Any]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return path
