import fs
from pathlib import Path
from pyfatfs import PyFatFS
from fontTools import ttLib, subset
import base64
import io
import sys
import os
import re
import hashlib
import tempfile

fat = PyFatFS.PyFatFS("./rsrc.bin", read_only=False)
print(fat.listdir('/Resources/UI'))
print(fat.listdir('/Resources/Sounds'))
print(fat.listdir('/Resources/DST'))

FONT_BASE = "/Resources/Fonts/"
IMAGE_BASE = "/Resources/UI/SilverImagesDB.LE.bin"
TZDATA_BASE = "/Resources/DST/iPodTZData.dat"
# Updated timezone table that lies next to this script (reference "etalon").
# NOTE: must NOT be named iPodTZData.dat, that name is used for the export below.
TZDATA_UPDATED = "./iPodTZData_updated.dat"

sounds_list = [
    "Alarm.m4a",
    "Ascending.m4a",
    "Bark.m4a",
    "Bell Tower.m4a",
    "bleep_context.wav",
    "Blues.m4a",
    "Boing.m4a",
    "camera.wav",
    "clicker.wav",
    "Crickets.m4a",
    "criticalbattery.wav",
    "Digital.m4a",
    "Doorbell.m4a",
    "Duck.m4a",
    "Harp.m4a",
    "marimba.m4a",
    "Motorcycle.m4a",
    "Old Car Horn.m4a",
    "Old Phone.m4a",
    "Piano Riff.m4a",
    "Pinball.m4a",
    "Robot.m4a",
    "Sci-Fi.m4a",
    "shake.wav",
    "Simon_Note01.wav",
    "Simon_Note02.wav",
    "Simon_Note03.wav",
    "Simon_Note04.wav",
    "Sonar.m4a",
    "Strum.m4a",
    "Timba.m4a",
    "Time Passing.m4a",
    "Trill.m4a",
    "VoiceOver_Alert.wav",
    "VoiceOver_BubbleAppear.wav",
    "VoiceOver_BubbleDisappear.wav",
    "VoiceOver_ContainerTouch.wav",
    "VoiceOver_Drill.wav",
    "VoiceOver_DrillOut.wav",
    "VoiceOver_ElementBorder.wav",
    "VoiceOver_ElementCenter.wav",
    "VoiceOver_EmptySpace.wav",
    "VoiceOver_PopupAppeared.wav",
    "VoiceOver_Reorder.wav",
    "VoiceOver_ScreenChange.wav",
    "VoiceOver_ScrollPage.wav",
    "VoiceOver_Select.wav",
    "VoiceOver_WrapBack.wav",
    "VoiceOver_WrapBoundary.wav",
    "VoiceOver_WrapForward.wav",
    "volumebeep.wav",
    "Xylophone.m4a",
]

def discover_langs_from_fat(fat):
#We search /Resources/UI for all SilverDB.*.bin files and return the base names without .bin
    try:
        entries = fat.listdir('/Resources/UI')
    except Exception:
        return []
    langs = []
    pattern = re.compile(r"^SilverDB\.([A-Za-z0-9_]+)\.LE\.bin$")
    for name in entries:
        m = pattern.match(name)
        if m:
            langs.append(f"SilverDB.{m.group(1)}.LE")
    return langs

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def tzdata_looks_valid(path):
    # Header: u2 file id, u4 total file size (little endian) - must match real size.
    data = open(path, "rb").read()
    return len(data) >= 6 and int.from_bytes(data[2:6], "little") == len(data)

def sync_tzdata(fat, auto_yes=False):
    """Unpack the tz table from the FAT image into a temp dir, compare it with the
    updated table from the script folder and, if they differ, offer to replace it."""
    if not os.path.exists(TZDATA_UPDATED):
        print(f"{TZDATA_UPDATED} not found, skipping tzdata check")
        return
    if not tzdata_looks_valid(TZDATA_UPDATED):
        print(f"{TZDATA_UPDATED} has an invalid header (size mismatch), refusing to use it")
        return

    with tempfile.TemporaryDirectory() as tmp:
        tmp_tz = os.path.join(tmp, "iPodTZData.dat")
        with fat.openbin(TZDATA_BASE, mode="rb") as b:
            with open(tmp_tz, "wb") as out:
                out.write(b.read())
        same = file_sha256(tmp_tz) == file_sha256(TZDATA_UPDATED)
        # temp dir (and the unpacked copy) is removed on leaving this block

    if same:
        print("TimeZoneData is already up to date")
        return

    print("TimeZoneData in rsrc.bin differs from " + TZDATA_UPDATED)
    if auto_yes:
        answer = "y"
    else:
        try:
            answer = input("Replace it with the updated table? [y/N]: ").strip().lower()
        except EOFError:
            answer = "n"
    if answer not in ("y", "yes"):
        print("TimeZoneData left unchanged")
        return

    with open(TZDATA_UPDATED, "rb") as f:
        new_data = f.read()
    fat.remove(TZDATA_BASE)
    with fat.openbin(TZDATA_BASE, mode="wb") as b:
        b.write(new_data)
    print("Replaced TimeZoneData")


# --- Export SilverImagesDB ---
with fat.openbin(IMAGE_BASE, mode="rb") as b:
    with open("./SilverImagesDB.LE.bin", 'wb') as out:
        out.write(b.read())

# --- Export TimeZoneData ---
with fat.openbin(TZDATA_BASE, mode="rb") as b:
    with open("./iPodTZData.dat", 'wb') as out:
        out.write(b.read())

# --- Export all SilverDB langs ---
LANG_FILES = discover_langs_from_fat(fat)

# Remove duplicates and sort for stability.
LANG_FILES = sorted(list(dict.fromkeys(LANG_FILES)))

print("Languages to process:", LANG_FILES)

os.makedirs("./Languages", exist_ok=True)

for lang in LANG_FILES:
    fs_path = f"/Resources/UI/{lang}.bin"
    local_path = f"./Languages/{lang}.bin"
    with fat.openbin(fs_path, mode="rb") as b:
        with open(local_path, "wb") as out:
            out.write(b.read())

# --- Export Sounds ---
os.makedirs("./Sounds", exist_ok=True)

for sound in sounds_list:
    fs_path = f"/Resources/Sounds/{sound}"
    local_path = f"./Sounds/{sound}"
    try:
        with fat.openbin(fs_path, mode="rb") as b:
            with open(local_path, "wb") as out:
                out.write(b.read())
        print(f"Extracted {sound}")
    except Exception as e:
        print(f"Error extracting {sound}: {e}")

# --- Replace fonts ---
for root, dirs, files in os.walk("./Fonts"):
    for file in files:
        if file.endswith(".ttf"):
            print("Processing " + file + "...")
            custom_ttf_path = os.path.join(root, file)
            system_ttf_path = os.path.join(FONT_BASE, file)
            try:
                # Read the original font name table
                with fat.openbin(system_ttf_path, mode="rb") as b:
                    original_font = ttLib.TTFont(b)
                    original_font_name_table = original_font["name"]

                fat.remove(system_ttf_path)

                # Record a replacement
                with fat.openbin(system_ttf_path, mode="wb") as b:
                    with open(custom_ttf_path, "rb") as f:
                        fake_font = ttLib.TTFont(f)
                        fake_font["name"] = original_font_name_table
                        print("Replacing " + file + "...")
                        fake_font.save(b)

            except Exception as e:
                print(f"An error occurred while opening {system_ttf_path}: {e}")

# --- Repack SilverImagesDB ---
if os.path.exists("./SilverImagesDB.LE.bin2"):
    fat.remove(IMAGE_BASE)
    with fat.openbin(IMAGE_BASE, mode="wb") as b, open("./SilverImagesDB.LE.bin2", "rb") as local_file:
        print("Replacing SilverImagesDB...")
        b.write(local_file.read())
else:
    print("Re-packed SilverImagesDB.LE.bin2 doesn't exist yet, extraction only")

# --- Repack SilverDB langs ---
for lang in LANG_FILES:
    local_bin2 = f"./Languages/{lang}.bin2"
    fs_path = f"/Resources/UI/{lang}.bin"
    if os.path.exists(local_bin2):
        fat.remove(fs_path)
        with fat.openbin(fs_path, mode="wb") as b, open(local_bin2, "rb") as local_file:
            print(f"Replacing {lang}...")
            b.write(local_file.read())
    else:
        print(f"Re-packed {lang}.bin2 doesn't exist yet, extraction only")
        
# --- Repack Sounds ---
for sound in sounds_list:
    local_new = f"./Sounds/{sound}.new"
    fs_path = f"/Resources/Sounds/{sound}"
    if os.path.exists(local_new):
        fat.remove(fs_path)
        with fat.openbin(fs_path, mode="wb") as b, open(local_new, "rb") as local_file:
            b.write(local_file.read())
        print(f"Replaced {sound}")
    else:
        print(f"No replacement for {sound}, keeping original")

# --- Check / update TimeZoneData ---
sync_tzdata(fat, auto_yes=("--yes" in sys.argv or "-y" in sys.argv))

fat.close()
