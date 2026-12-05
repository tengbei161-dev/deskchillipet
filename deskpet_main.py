# -*- coding: utf-8 -*-
"""Entry point for DeskPet.exe (built by GitHub Actions — no Python needed on the user's PC)."""
import os
import sys

if getattr(sys, "frozen", False):
    # keep settings, chats and imported pictures in one fixed place, wherever the exe is
    os.environ.setdefault("DESKPET_HOME", os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DeskPet"))

from deskpet.app import main

if __name__ == "__main__":
    main()
