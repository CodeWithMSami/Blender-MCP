"""Build installable ZIPs for Blender 3.x and Blender 4.2+ without dependencies."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "addon" / "blender_mcp_bridge"
OUTPUT = ROOT / "dist"
ADDON_NAME = "blender_mcp_bridge"
VERSION = "0.2.1"


def add_file(archive: ZipFile, source: Path, archive_name: str) -> None:
    archive.write(source, archive_name)


def main() -> None:
    OUTPUT.mkdir(exist_ok=True)

    # Blender 3.x installs legacy add-ons as a Python package directory.
    legacy_zip = OUTPUT / f"{ADDON_NAME}-{VERSION}-blender3.zip"
    with ZipFile(legacy_zip, "w", ZIP_DEFLATED) as archive:
        add_file(archive, SOURCE / "__init__.py", f"{ADDON_NAME}/__init__.py")

    # Blender 4.2+ installs extensions from a ZIP with manifest and entry point at root.
    extension_zip = OUTPUT / f"{ADDON_NAME}-{VERSION}.zip"
    with ZipFile(extension_zip, "w", ZIP_DEFLATED) as archive:
        add_file(archive, SOURCE / "__init__.py", "__init__.py")
        add_file(archive, SOURCE / "blender_manifest.toml", "blender_manifest.toml")

    print(f"Built {legacy_zip}")
    print(f"Built {extension_zip}")


if __name__ == "__main__":
    main()
