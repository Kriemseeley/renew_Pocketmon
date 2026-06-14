from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape, quoteattr


QUALITY_SETTINGS = {
    "enableGl": True,
    "linearFiltering": True,
    "maxFrameSkips": 0,
}
OPTIONAL_SETTINGS = {
    "shader": "none",
}


@dataclass(frozen=True)
class GraphicsProfile:
    name: str
    package_name: str
    preference_file: str
    settings: dict[str, bool | int | str]
    notes: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["notes"] = list(self.notes)
        return data


def build_graphics_profile(
    *,
    package_name: str,
    preference_keys: Iterable[str],
    shader_pack_available: bool = False,
) -> GraphicsProfile:
    supported_keys = set(preference_keys)
    settings: dict[str, bool | int | str] = {
        key: value for key, value in QUALITY_SETTINGS.items() if key in supported_keys
    }
    notes = [
        "This profile targets in-game rendering quality for private local use.",
        "OpenGL rendering is preferred because this APK exposes enableGl in video settings.",
        "Frame skipping is set to 0 to preserve animation smoothness when the device can keep up.",
    ]

    if "shader" in supported_keys:
        settings["shader"] = OPTIONAL_SETTINGS["shader"]
        if shader_pack_available:
            notes.append("Shader pack appears available; select an installed shader manually in-app.")
        else:
            notes.append("Install shader pack before selecting GLSL shader effects.")

    if "screenSize" in supported_keys or "stretchToFit" in supported_keys:
        notes.append(
            "Screen size and stretch values are left unchanged because this decoded APK exposes "
            "the keys but not safe list values."
        )

    return GraphicsProfile(
        name="graphics-quality",
        package_name=package_name,
        preference_file=f"{package_name}_preferences.xml",
        settings=settings,
        notes=tuple(notes),
    )


def render_shared_preferences_xml(profile: GraphicsProfile) -> str:
    lines = ["<?xml version='1.0' encoding='utf-8' standalone='yes' ?>", "<map>"]
    for key in sorted(profile.settings):
        value = profile.settings[key]
        if isinstance(value, bool):
            rendered = "true" if value else "false"
            lines.append(f'  <boolean name={quoteattr(key)} value={quoteattr(rendered)} />')
        elif isinstance(value, int):
            lines.append(f'  <int name={quoteattr(key)} value={quoteattr(str(value))} />')
        else:
            lines.append(f"  <string name={quoteattr(key)}>{escape(value)}</string>")
    lines.append("</map>")
    return "\n".join(lines) + "\n"


def render_adb_push_commands(profile: GraphicsProfile, *, local_xml_path: str | Path) -> str:
    local_name = Path(local_xml_path).name
    remote_tmp = f"/sdcard/{local_name}"
    app_prefs = f"/data/data/{profile.package_name}/shared_prefs/{profile.preference_file}"
    commands = [
        "# Requires a debuggable/rooted test device or emulator with permission to write app data.",
        f"adb push {local_name} {remote_tmp}",
        f"adb shell su -c 'mkdir -p /data/data/{profile.package_name}/shared_prefs'",
        f"adb shell su -c 'cp {remote_tmp} {app_prefs}'",
        f"adb shell su -c 'chmod 660 {app_prefs}'",
        f"adb shell am force-stop {profile.package_name}",
    ]
    return "\n".join(commands) + "\n"


def detect_video_preference_keys(unpacked_apk_path: str | Path) -> tuple[str, ...]:
    apk_path = Path(unpacked_apk_path)
    candidates = (
        apk_path / "res" / "xml" / "settings_video.xml",
        apk_path / "classes.dex",
    )
    keys = []
    for key in ("enableGl", "linearFiltering", "maxFrameSkips", "shader", "screenSize", "stretchToFit"):
        if any(_binary_contains(candidate, key) for candidate in candidates if candidate.is_file()):
            keys.append(key)
    return tuple(keys)


def detect_shader_pack_reference(unpacked_apk_path: str | Path) -> bool:
    classes_dex = Path(unpacked_apk_path) / "classes.dex"
    return _binary_contains(classes_dex, "com.fastemulator.shaderpack")


def _binary_contains(path: Path, needle: str) -> bool:
    if not path.is_file():
        return False
    return needle.encode("utf-8") in path.read_bytes()
