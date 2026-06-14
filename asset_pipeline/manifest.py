from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import re

from asset_pipeline.classifier import classify_source, fingerprint_file


DEFAULT_MANIFEST = {
    "schema_version": 1,
    "policy": {
        "allowed_use": "self-owned-private",
        "distribution": "Do not distribute APKs, ROMs, extracted assets, or derived copyrighted assets.",
        "content_rule": "Manifest entries store metadata only, never original file content.",
    },
    "sources": [],
}


def create_manifest_entry(
    source_path: str | Path,
    *,
    project_root: str | Path,
    declared_use: str,
    notes: str = "",
) -> dict[str, object]:
    source = Path(source_path).resolve()
    root = Path(project_root).resolve()
    fingerprint = fingerprint_file(source)
    classification = classify_source(source)
    relative_path = _relative_posix(source, root)
    source_id = _source_id(source.stem, fingerprint.sha256)

    return {
        "id": source_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "declared_use": declared_use,
        "source": {
            "path": relative_path,
            "size_bytes": fingerprint.size_bytes,
            "sha256": fingerprint.sha256,
            "detected_kind": classification.kind,
            "emulator_shell_candidate": classification.emulator_shell_candidate,
            "evidence": list(classification.evidence),
        },
        "processing": {
            "crop": None,
            "scale": None,
            "model": None,
            "outputs": [],
        },
        "notes": notes,
    }


def load_manifest(path: str | Path) -> dict[str, object]:
    manifest_path = Path(path)
    if not manifest_path.exists():
        return json.loads(json.dumps(DEFAULT_MANIFEST))
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def save_manifest(path: str | Path, manifest: dict[str, object]) -> None:
    Path(path).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def add_manifest_entry(
    manifest: dict[str, object],
    entry: dict[str, object],
) -> dict[str, object]:
    existing_sources = manifest.get("sources", [])
    if not isinstance(existing_sources, list):
        raise ValueError("manifest.sources must be a list")
    return {
        **manifest,
        "sources": [*existing_sources, entry],
    }


def _relative_posix(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _source_id(stem: str, digest: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "-", stem).strip("-").lower() or "source"
    return f"{normalized}-{digest[:12]}"

