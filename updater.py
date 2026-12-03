# -*- coding: utf-8 -*-
"""Download and safely apply the latest small MineralScale source update."""
from __future__ import print_function

import io
import os
import zipfile
from pathlib import Path

import requests

UPDATE_URL = (
    "https://github.com/talkhestan-byte/MineralScale/"
    "releases/download/latest-update/MineralScale-Update.zip"
)


def main():
    root = Path(__file__).resolve().parent
    print("Downloading the latest small MineralScale update...")
    response = requests.get(UPDATE_URL, timeout=90)
    response.raise_for_status()

    archive = zipfile.ZipFile(io.BytesIO(response.content))
    root_resolved = root.resolve()
    for item in archive.infolist():
        target = (root / item.filename).resolve()
        if target != root_resolved and root_resolved not in target.parents:
            raise RuntimeError("Unsafe path in update archive: {}".format(item.filename))
    archive.extractall(str(root))
    archive.close()
    print("Update applied successfully.")
    print("Updated version: {}".format((root / "VERSION.txt").read_text().strip()))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Update failed: {}".format(error))
        raise SystemExit(1)
