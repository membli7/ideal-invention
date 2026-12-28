"""Verify the merged Android test APK, including library permissions."""

import sys
from xml.etree import ElementTree as ET

ANDROID = "{http://schemas.android.com/apk/res/android}"
FORBIDDEN = {
    "RECORD_AUDIO",
    "WRITE_EXTERNAL_STORAGE",
    "READ_EXTERNAL_STORAGE",
    "MANAGE_EXTERNAL_STORAGE",
    "READ_MEDIA_AUDIO",
    "READ_MEDIA_IMAGES",
    "READ_MEDIA_VIDEO",
    "READ_SMS",
    "RECEIVE_SMS",
}


def check_manifest(root: ET.Element) -> None:
    permissions = {
        node.get(ANDROID + "name")
        for node in root
        if node.tag.startswith("uses-permission")
    }
    if not {"android.permission.INTERNET", "android.permission.CAMERA"} <= permissions:
        raise ValueError("Missing camera or network permission")
    unexpected = sorted(
        name for name in FORBIDDEN if "android.permission." + name in permissions
    )
    if unexpected:
        raise ValueError("Forbidden Android permissions: " + ", ".join(unexpected))
    for feature in ("camera", "camera.any", "camera.autofocus"):
        matches = [
            node.get(ANDROID + "required")
            for node in root.findall("uses-feature")
            if node.get(ANDROID + "name") == "android.hardware." + feature
        ]
        if matches != ["false"]:
            raise ValueError("Camera hardware must be optional")


if __name__ == "__main__":
    check_manifest(ET.parse(sys.stdin.buffer).getroot())
    print("Verified optional camera hardware and restricted APK permissions")
