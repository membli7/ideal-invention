import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from check_camera_manifest import check_manifest


class CameraPermissions(unittest.TestCase):
    def setUp(self):
        self.manifest = ET.parse(
            Path(__file__).resolve().parents[1]
            / "client/android/app/src/main/AndroidManifest.xml"
        ).getroot()
        self.removed = set()
        for node in list(self.manifest):
            if node.get("{http://schemas.android.com/tools}node") == "remove":
                self.removed.add(
                    node.get("{http://schemas.android.com/apk/res/android}name")
                )
                self.manifest.remove(node)

    def test_source_removes_library_permissions(self):
        for permission in (
            "RECORD_AUDIO",
            "READ_EXTERNAL_STORAGE",
            "WRITE_EXTERNAL_STORAGE",
        ):
            self.assertIn("android.permission." + permission, self.removed)

    def test_camera_and_manual_entry_supported(self):
        check_manifest(self.manifest)

    def test_missing_video_permission_or_required_camera(self):
        for tag in ("uses-permission", "uses-feature"):
            for element in self.manifest.findall(tag):
                with self.subTest(tag=tag, element=element.attrib):
                    self.manifest.remove(element)
                    with self.assertRaises(ValueError):
                        check_manifest(self.manifest)
                    self.manifest.append(element)
        for feature in self.manifest.findall("uses-feature"):
            feature.set("{http://schemas.android.com/apk/res/android}required", "true")
            with self.assertRaises(ValueError):
                check_manifest(self.manifest)
            feature.set("{http://schemas.android.com/apk/res/android}required", "false")

    def test_plugin_cannot_add_microphone_storage_or_inbox(self):
        for suffix in (
            "RECORD_AUDIO",
            "WRITE_EXTERNAL_STORAGE",
            "READ_EXTERNAL_STORAGE",
            "MANAGE_EXTERNAL_STORAGE",
            "READ_MEDIA_AUDIO",
            "READ_MEDIA_IMAGES",
            "READ_MEDIA_VIDEO",
            "RECEIVE_SMS",
            "READ_SMS",
        ):
            for tag in ("uses-permission", "uses-permission-sdk-23"):
                with self.subTest(tag=tag, permission=suffix):
                    node = ET.SubElement(self.manifest, tag)
                    node.set(
                        "{http://schemas.android.com/apk/res/android}name",
                        "android.permission." + suffix,
                    )
                    with self.assertRaisesRegex(ValueError, suffix):
                        check_manifest(self.manifest)
                    self.manifest.remove(node)


if __name__ == "__main__":
    unittest.main()
