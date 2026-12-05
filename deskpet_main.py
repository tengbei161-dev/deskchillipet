# -*- coding: utf-8 -*-
"""DeskPet entry point (used by DeskPet.exe and by the portable version's 启动桌宠.bat)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# keep settings, chats and imported pictures in one fixed place, wherever the program is
os.environ.setdefault("DESKPET_HOME", os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DeskPet"))
if not getattr(sys, "frozen", False):
    os.environ.setdefault("DESKPET_SCRIPT", os.path.abspath(__file__))   # used for "start with Windows"
    sys.path.insert(0, HERE)

from deskpet.app import main

if __name__ == "__main__":
    main()
