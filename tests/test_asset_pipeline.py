import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from asset_pipeline.classifier import classify_source, fingerprint_file
from asset_pipeline.compliance import scan_for_private_artifacts
from asset_pipeline.manifest import create_manifest_entry
from asset_pipeline.visual_profile import (
    build_graphics_profile,
    render_adb_push_commands,
    render_shared_preferences_xml,
)


class AssetPipelineTests(unittest.TestCase):
    def test_classifies_unpacked_apk_with_embedded_rom_container_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            apk_dir = root / "sample_apk"
            assets_dir = apk_dir / "assets"
            assets_dir.mkdir(parents=True)
            (apk_dir / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            (apk_dir / "classes.dex").write_bytes(b"dex\n035\0")
            (assets_dir / "rom_config.ini").write_text("name=local", encoding="utf-8")
            (assets_dir / "extobb.save").write_bytes(b"opaque-private-data")

            result = classify_source(apk_dir)

            self.assertEqual(result.kind, "unpacked_apk")
            self.assertTrue(result.emulator_shell_candidate)
            self.assertIn("assets/rom_config.ini", result.evidence)
            self.assertIn("assets/extobb.save", result.evidence)

    def test_classifies_apk_zip_without_extracting_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk_path = Path(tmp) / "sample.apk"
            with zipfile.ZipFile(apk_path, "w") as archive:
                archive.writestr("AndroidManifest.xml", "<manifest />")
                archive.writestr("classes.dex", b"dex\n035\0")
                archive.writestr("assets/rom_config.ini", "name=local")

            result = classify_source(apk_path)

            self.assertEqual(result.kind, "android_apk")
            self.assertTrue(result.emulator_shell_candidate)
            self.assertIn("AndroidManifest.xml", result.evidence)
            self.assertIn("classes.dex", result.evidence)

    def test_classifies_gba_rom_by_extension_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            rom_path = Path(tmp) / "game.gba"
            rom_path.write_bytes(b"\0" * 1024 * 1024)

            result = classify_source(rom_path)

            self.assertEqual(result.kind, "gba_rom")
            self.assertFalse(result.emulator_shell_candidate)

    def test_fingerprints_file_for_manifest_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "sample.bin"
            payload = b"private local bytes"
            source_path.write_bytes(payload)

            result = fingerprint_file(source_path)

            self.assertEqual(result.size_bytes, len(payload))
            self.assertEqual(result.sha256, hashlib.sha256(payload).hexdigest())

    def test_manifest_entry_records_metadata_without_copying_private_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_path = root / "source" / "game.gba"
            source_path.parent.mkdir()
            source_path.write_bytes(b"\0" * 1024 * 1024)

            entry = create_manifest_entry(source_path, project_root=root, declared_use="self-owned-private")

            serialized = json.dumps(entry, ensure_ascii=False)
            self.assertEqual(entry["source"]["path"], "source/game.gba")
            self.assertEqual(entry["source"]["detected_kind"], "gba_rom")
            self.assertIn("sha256", entry["source"])
            self.assertNotIn("content", serialized.lower())

    def test_compliance_scan_flags_private_artifacts_outside_protected_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source").mkdir()
            (root / "source" / "owned.gba").write_bytes(b"\0" * 1024 * 1024)
            (root / "leaked.apk").write_bytes(b"PK\x03\x04")

            report = scan_for_private_artifacts(root)

            self.assertEqual([item["path"] for item in report["violations"]], ["leaked.apk"])
            self.assertEqual([item["path"] for item in report["protected_artifacts"]], ["source/owned.gba"])

    def test_compliance_scan_flags_apk_extraction_code_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "extracted").mkdir()
            (root / "classes.dex").write_bytes(b"dex\n035\0")
            (root / "extracted" / "resources.arsc").write_bytes(b"resources")

            report = scan_for_private_artifacts(root)

            self.assertEqual([item["path"] for item in report["violations"]], ["classes.dex"])
            self.assertEqual(
                [item["path"] for item in report["protected_artifacts"]],
                ["extracted/resources.arsc"],
            )

    def test_graphics_profile_prioritizes_ingame_rendering_quality(self):
        profile = build_graphics_profile(
            package_name="gba.kdygqhdmy15",
            preference_keys=("enableGl", "linearFiltering", "maxFrameSkips", "shader"),
            shader_pack_available=False,
        )

        self.assertEqual(profile.package_name, "gba.kdygqhdmy15")
        self.assertEqual(profile.settings["enableGl"], True)
        self.assertEqual(profile.settings["linearFiltering"], True)
        self.assertEqual(profile.settings["maxFrameSkips"], 0)
        self.assertEqual(profile.settings["shader"], "none")
        self.assertIn("Install shader pack before selecting GLSL shader effects.", profile.notes)

    def test_shared_preferences_xml_contains_only_supported_profile_keys(self):
        profile = build_graphics_profile(
            package_name="gba.kdygqhdmy15",
            preference_keys=("enableGl", "linearFiltering", "maxFrameSkips"),
        )

        xml = render_shared_preferences_xml(profile)

        self.assertIn('<boolean name="enableGl" value="true" />', xml)
        self.assertIn('<boolean name="linearFiltering" value="true" />', xml)
        self.assertIn('<int name="maxFrameSkips" value="0" />', xml)
        self.assertNotIn("shader", xml)

    def test_adb_commands_target_default_shared_preferences_file(self):
        profile = build_graphics_profile(
            package_name="gba.kdygqhdmy15",
            preference_keys=("enableGl", "linearFiltering", "maxFrameSkips"),
        )

        commands = render_adb_push_commands(profile, local_xml_path="graphics_quality_preferences.xml")

        self.assertIn("adb push graphics_quality_preferences.xml /sdcard/", commands)
        self.assertIn(
            "/data/data/gba.kdygqhdmy15/shared_prefs/gba.kdygqhdmy15_preferences.xml",
            commands,
        )


if __name__ == "__main__":
    unittest.main()
