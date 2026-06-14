from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

from asset_pipeline.classifier import APK_EXTENSIONS, OPAQUE_PRIVATE_EXTENSIONS, ROM_EXTENSIONS


PRIVATE_EXTENSIONS = frozenset(
    {
        *APK_EXTENSIONS,
        *ROM_EXTENSIONS,
        *OPAQUE_PRIVATE_EXTENSIONS,
        ".zip",
        ".dex",
        ".arsc",
        ".so",
    }
)
PROTECTED_ROOTS = (
    "source/",
    "extracted/",
    "assets/raw/",
    "assets/upscaled/",
    "artifacts/private/",
)


def scan_for_private_artifacts(project_root: str | Path) -> dict[str, list[dict[str, str]]]:
    root = Path(project_root).resolve()
    ignore_patterns = _read_basic_gitignore_patterns(root)
    findings = [_artifact_finding(root, path, ignore_patterns) for path in _private_files(root)]
    protected = [item for item in findings if item["status"] == "protected"]
    violations = [item for item in findings if item["status"] == "violation"]
    return {
        "violations": _strip_status(violations),
        "protected_artifacts": _strip_status(protected),
    }


def _private_files(root: Path) -> tuple[Path, ...]:
    return tuple(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in PRIVATE_EXTENSIONS
        and "__pycache__" not in path.parts
    )


def _artifact_finding(root: Path, path: Path, ignore_patterns: tuple[str, ...]) -> dict[str, str]:
    relative = path.relative_to(root).as_posix()
    protected = _is_protected_path(relative) or _matches_basic_gitignore(relative, ignore_patterns)
    return {
        "path": relative,
        "kind": path.suffix.lower().lstrip(".") or "unknown",
        "status": "protected" if protected else "violation",
    }


def _is_protected_path(relative_path: str) -> bool:
    return any(relative_path.startswith(root) for root in PROTECTED_ROOTS)


def _strip_status(items: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{key: value for key, value in item.items() if key != "status"} for item in items]


def _read_basic_gitignore_patterns(root: Path) -> tuple[str, ...]:
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return ()

    patterns: list[str] = []
    for raw_line in gitignore.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        patterns.append(line)
    return tuple(patterns)


def _matches_basic_gitignore(relative_path: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        normalized = pattern.replace("\\", "/").lstrip("/")
        if normalized.endswith("/") and relative_path.startswith(normalized):
            return True
        if "/" not in normalized and fnmatch(Path(relative_path).name, normalized):
            return True
        if fnmatch(relative_path, normalized):
            return True
    return False
