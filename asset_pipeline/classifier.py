from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Iterable
import zipfile


ROM_EXTENSIONS = {".gba", ".gb", ".gbc", ".nds"}
APK_EXTENSIONS = {".apk", ".apks", ".xapk"}
OPAQUE_PRIVATE_EXTENSIONS = {".obb", ".sav", ".save"}
ZIP_EXTENSIONS = {".zip", *APK_EXTENSIONS}


@dataclass(frozen=True)
class Fingerprint:
    path: str
    size_bytes: int
    sha256: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class Classification:
    path: str
    kind: str
    emulator_shell_candidate: bool
    evidence: tuple[str, ...]
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["evidence"] = list(self.evidence)
        data["notes"] = list(self.notes)
        return data


def fingerprint_file(path: str | Path) -> Fingerprint:
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Not a file: {source}")

    digest = sha256()
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    return Fingerprint(
        path=source.as_posix(),
        size_bytes=source.stat().st_size,
        sha256=digest.hexdigest(),
    )


def classify_source(path: str | Path) -> Classification:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Path does not exist: {source}")
    if source.is_dir():
        return _classify_directory(source)
    return _classify_file(source)


def _classify_file(source: Path) -> Classification:
    extension = source.suffix.lower()
    if extension == ".gba":
        return _basic_file_classification(source, "gba_rom")
    if extension in {".gb", ".gbc"}:
        return _basic_file_classification(source, "gameboy_rom")
    if extension == ".nds":
        return _basic_file_classification(source, "nds_rom")
    if extension in ZIP_EXTENSIONS or zipfile.is_zipfile(source):
        return _classify_zip(source)
    if extension in OPAQUE_PRIVATE_EXTENSIONS:
        return _basic_file_classification(source, "opaque_private_payload")
    return _basic_file_classification(source, "unknown_file")


def _basic_file_classification(source: Path, kind: str) -> Classification:
    notes = ()
    if kind.endswith("_rom") and source.stat().st_size < 1024 * 32:
        notes = ("File extension looks like a ROM, but size is unusually small.",)
    return Classification(
        path=source.as_posix(),
        kind=kind,
        emulator_shell_candidate=False,
        evidence=(f"extension:{source.suffix.lower() or '<none>'}",),
        notes=notes,
    )


def _classify_zip(source: Path) -> Classification:
    if not zipfile.is_zipfile(source):
        return _basic_file_classification(source, "zip_like_file")

    with zipfile.ZipFile(source) as archive:
        names = tuple(_normalize_zip_name(name) for name in archive.namelist())

    android_evidence = _android_archive_evidence(names)
    shell_evidence = _emulator_shell_evidence(names)
    if android_evidence:
        return Classification(
            path=source.as_posix(),
            kind="android_apk",
            emulator_shell_candidate=bool(shell_evidence),
            evidence=tuple(sorted({*android_evidence, *shell_evidence})),
        )

    return Classification(
        path=source.as_posix(),
        kind="zip_archive",
        emulator_shell_candidate=bool(shell_evidence),
        evidence=tuple(sorted(shell_evidence or ("zip-structure",))),
    )


def _classify_directory(source: Path) -> Classification:
    relative_names = tuple(
        child.relative_to(source).as_posix()
        for child in source.rglob("*")
        if child.is_file()
    )
    lowered = tuple(name.lower() for name in relative_names)
    android_evidence = _android_archive_evidence(lowered)
    shell_evidence = _emulator_shell_evidence(lowered)
    if android_evidence:
        return Classification(
            path=source.as_posix(),
            kind="unpacked_apk",
            emulator_shell_candidate=bool(shell_evidence),
            evidence=tuple(sorted({*android_evidence, *shell_evidence})),
        )

    return Classification(
        path=source.as_posix(),
        kind="directory",
        emulator_shell_candidate=bool(shell_evidence),
        evidence=tuple(sorted(shell_evidence or ("directory-structure",))),
    )


def _android_archive_evidence(names: Iterable[str]) -> tuple[str, ...]:
    name_set = set(names)
    evidence: list[str] = []
    if "androidmanifest.xml" in name_set:
        evidence.append("AndroidManifest.xml")
    if any(name == "classes.dex" or name.startswith("classes") and name.endswith(".dex") for name in name_set):
        evidence.append("classes.dex")
    if "resources.arsc" in name_set:
        evidence.append("resources.arsc")
    if len(evidence) >= 2:
        return tuple(evidence)
    return ()


def _emulator_shell_evidence(names: Iterable[str]) -> tuple[str, ...]:
    evidence: list[str] = []
    for name in names:
        normalized = name.lower()
        if normalized == "assets/rom_config.ini":
            evidence.append("assets/rom_config.ini")
        elif normalized == "assets/extobb.save":
            evidence.append("assets/extobb.save")
        elif normalized.startswith("assets/") and Path(normalized).suffix in ROM_EXTENSIONS:
            evidence.append(name)
    return tuple(evidence)


def _normalize_zip_name(name: str) -> str:
    return name.replace("\\", "/").lstrip("/").lower()

