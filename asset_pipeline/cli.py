from __future__ import annotations

from argparse import ArgumentParser, Namespace
from pathlib import Path
import json
import sys

from asset_pipeline.classifier import classify_source, fingerprint_file
from asset_pipeline.compliance import scan_for_private_artifacts
from asset_pipeline.manifest import (
    add_manifest_entry,
    create_manifest_entry,
    load_manifest,
    save_manifest,
)
from asset_pipeline.visual_profile import (
    build_graphics_profile,
    detect_shader_pack_reference,
    detect_video_preference_keys,
    render_adb_push_commands,
    render_shared_preferences_xml,
)


PROJECT_DIRS = (
    "source",
    "extracted",
    "assets/raw",
    "assets/upscaled",
    "artifacts/private",
)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


def _build_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="asset_pipeline",
        description="Private metadata tooling for locally owned APK/ROM refresh workflows.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    classify_parser = subcommands.add_parser("classify", help="Classify a local file or directory.")
    classify_parser.add_argument("path")
    classify_parser.set_defaults(handler=_handle_classify)

    hash_parser = subcommands.add_parser("hash", help="Print SHA-256 and size for a local file.")
    hash_parser.add_argument("path")
    hash_parser.set_defaults(handler=_handle_hash)

    audit_parser = subcommands.add_parser("audit", help="Scan for private artifacts outside protected roots.")
    audit_parser.add_argument("path", nargs="?", default=".")
    audit_parser.set_defaults(handler=_handle_audit)

    init_parser = subcommands.add_parser("init", help="Create private workflow directories.")
    init_parser.add_argument("path", nargs="?", default=".")
    init_parser.set_defaults(handler=_handle_init)

    manifest_parser = subcommands.add_parser("manifest", help="Manage manifest.json.")
    manifest_subcommands = manifest_parser.add_subparsers(dest="manifest_command", required=True)
    add_parser = manifest_subcommands.add_parser("add", help="Add source metadata to a manifest.")
    add_parser.add_argument("source_path")
    add_parser.add_argument("--manifest", default="manifest.json")
    add_parser.add_argument("--project-root", default=".")
    add_parser.add_argument("--declared-use", default="self-owned-private")
    add_parser.add_argument("--notes", default="")
    add_parser.set_defaults(handler=_handle_manifest_add)

    graphics_parser = subcommands.add_parser(
        "graphics-profile",
        help="Generate a private in-game graphics quality profile.",
    )
    graphics_parser.add_argument("--apk-dir", default="kdygqhdmypjb")
    graphics_parser.add_argument("--package", default="gba.kdygqhdmy15")
    graphics_parser.add_argument("--output-dir", default="artifacts/private/graphics-quality")
    graphics_parser.set_defaults(handler=_handle_graphics_profile)

    return parser


def _handle_classify(args: Namespace) -> int:
    _print_json(classify_source(args.path).to_dict())
    return 0


def _handle_hash(args: Namespace) -> int:
    _print_json(fingerprint_file(args.path).to_dict())
    return 0


def _handle_audit(args: Namespace) -> int:
    report = scan_for_private_artifacts(args.path)
    _print_json(report)
    return 1 if report["violations"] else 0


def _handle_init(args: Namespace) -> int:
    root = Path(args.path)
    for relative in PROJECT_DIRS:
        directory = root / relative
        directory.mkdir(parents=True, exist_ok=True)
        keep_file = directory / ".gitkeep"
        if not keep_file.exists():
            keep_file.write_text("Private local working directory. Do not commit contents.\n", encoding="utf-8")
    return 0


def _handle_manifest_add(args: Namespace) -> int:
    manifest_path = Path(args.manifest)
    manifest = load_manifest(manifest_path)
    entry = create_manifest_entry(
        args.source_path,
        project_root=args.project_root,
        declared_use=args.declared_use,
        notes=args.notes,
    )
    save_manifest(manifest_path, add_manifest_entry(manifest, entry))
    _print_json(entry)
    return 0


def _handle_graphics_profile(args: Namespace) -> int:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    keys = detect_video_preference_keys(args.apk_dir)
    shader_pack_reference = detect_shader_pack_reference(args.apk_dir)
    profile = build_graphics_profile(
        package_name=args.package,
        preference_keys=keys,
        shader_pack_available=False,
    )

    profile_json_path = output_dir / "graphics-quality-profile.json"
    preferences_path = output_dir / profile.preference_file
    adb_path = output_dir / "apply-with-adb.txt"
    report_path = output_dir / "graphics-quality-report.md"

    profile_json_path.write_text(
        json.dumps(profile.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    preferences_path.write_text(render_shared_preferences_xml(profile), encoding="utf-8")
    adb_path.write_text(
        render_adb_push_commands(profile, local_xml_path=preferences_path),
        encoding="utf-8",
    )
    report_path.write_text(
        _render_graphics_report(
            profile=profile,
            preference_keys=keys,
            shader_pack_reference=shader_pack_reference,
            output_dir=output_dir,
        ),
        encoding="utf-8",
    )

    _print_json(
        {
            "profile": str(profile_json_path.as_posix()),
            "preferences": str(preferences_path.as_posix()),
            "adb_commands": str(adb_path.as_posix()),
            "report": str(report_path.as_posix()),
            "detected_video_keys": list(keys),
        }
    )
    return 0


def _print_json(payload: object) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def _render_graphics_report(
    *,
    profile,
    preference_keys: tuple[str, ...],
    shader_pack_reference: bool,
    output_dir: Path,
) -> str:
    settings = "\n".join(f"- `{key}` = `{value}`" for key, value in profile.settings.items())
    keys = ", ".join(f"`{key}`" for key in preference_keys) or "none"
    shader_line = (
        "APK references `com.fastemulator.shaderpack`; GLSL effects are likely provided by an external shader pack."
        if shader_pack_reference
        else "No external shader pack reference was detected."
    )
    return f"""# Graphics Quality Profile

This profile prioritizes in-game rendering quality for private local testing.

## Detected Video Controls

{keys}

{shader_line}

## Applied Settings

{settings}

## Files

- Profile JSON: `{(output_dir / "graphics-quality-profile.json").as_posix()}`
- SharedPreferences XML: `{(output_dir / profile.preference_file).as_posix()}`
- ADB command notes: `{(output_dir / "apply-with-adb.txt").as_posix()}`

## Manual In-App Equivalent

Open video settings in the app and set:

- Enable OpenGL: on
- Linear filtering: on
- Max frame skips: 0
- GLSL Shader: None, unless you install a compatible shader pack yourself

Keep `screenSize` and `stretchToFit` unchanged until their exact list values are decoded.
"""
