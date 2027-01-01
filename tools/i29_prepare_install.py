#!/usr/bin/env python3
"""Everything for the first installation of Linux 6.12 on the i29, in one folder, checked. Runs on your computer, writes nothing to a router.

    python3 tools/i29_prepare_install.py ARTIFACT FACTORY.bin UNLOCKED.bin OUTPUT [--page]

ARTIFACT   the folder of a release, or the unzipped artifact xrx500-6.12-i29-trim-research of a green "Research - xrx500 Linux 6.12" run
FACTORY    your Tenda firmware file, US_i29V1.0in_V1.0.0.8(1975): it gives the Wi-Fi firmware
UNLOCKED   the unlocked Tenda image made from it by tools/tenda_unlock.py, whose root password you know: for the way back. In the plain
           factory system nobody can log in
OUTPUT     a new folder, outside any git repository: it will hold vendor files. Never publish it

It checks the checksums of the artifact, puts the i29's Wi-Fi firmware in the main image, joins guard, rescue and main systems, and prints
the commands of docs/guides/FIRST_FLASH_6.12.md with the right SHA-256. OUTPUT then holds:
    i29-full.img, i29-install     for the router, on the day of the installation
    tenda-unlocked.bin            for Tenda's web page, before
    i29-page.bin                  with --page only: the installation by that same page. Never done on an i29 (docs/guides/I29_TRIALS.md, E110)
    tftp/                         for U-Boot: i29-ram.bin, i29-wifi.cpio, i29-rescue.bin (starts from RAM), uImage and rootfs (way back)
Needs squashfs-tools 4.6 or later, as tools/i29_wifi_fw.py. Without it: the Docker command of that page.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, "tools"), os.path.join(REPO, "research", "kernel-6.12", "antibrick", "install")]
import make_image  # noqa: E402
import tenda_restore  # noqa: E402

WANTED = {"main": "tenda_i29-guard-squashfs-sysupgrade.bin", "rescue": "rescue.img", "guard": "guard.img", "installer": "i29-install", "trial": "rescue-ram.bin", "ram": "tenda_i29-initramfs-kernel.bin"}


def die(text):
    sys.exit("STOPPED: " + text)


def digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def find(folder):
    """The files of the artifact, each one listed in the SHA256SUMS beside it."""
    found = {}
    for where, _, names in os.walk(folder):
        for what, end in WANTED.items():
            for name in names:
                if name == end or (what in ("main", "ram") and name.endswith("-" + end)):
                    if what in found:
                        die("two files for the %s: %s and %s. Unzip one artifact in a folder of its own" % (what, found[what], os.path.join(where, name)))
                    found[what] = os.path.join(where, name)
    missing = [end for what, end in WANTED.items() if what not in found]
    if missing:
        die("not in %s: %s. Is it the artifact of a run later than 6c4aa84?" % (folder, ", ".join(missing)))
    for what, path in found.items():
        sums = os.path.join(os.path.dirname(path), "SHA256SUMS")
        listed = {}
        if os.path.isfile(sums):
            with open(sums, encoding="utf-8") as fh:
                listed = {line.split()[1].lstrip("*"): line.split()[0] for line in fh if len(line.split()) == 2}
        if listed.get(os.path.basename(path)) != digest(path):
            die("%s does not match its SHA256SUMS: download the artifact again" % path)
    return found


def in_git(path):
    path = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return True
        up = os.path.dirname(path)
        if up == path:
            return False
        path = up


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("artifact", "factory", "unlocked", "output"):
        ap.add_argument(a)
    ap.add_argument("--page", action="store_true")
    args = ap.parse_args()
    out = os.path.abspath(args.output)
    if in_git(out):
        die("%s is inside a git repository: these files must never be published" % out)
    if os.path.exists(out) and os.listdir(out):
        die("%s is not empty: give a new folder" % out)
    if not os.path.isdir(args.artifact):
        die("%s is not a folder: unzip the artifact first" % args.artifact)
    files = find(args.artifact)
    with open(args.factory, "rb") as fh:
        factory = fh.read()
    try:
        print("factory file: " + tenda_restore.check_image(factory))
    except tenda_restore.Failed as e:
        die("%s: %s" % (args.factory, e))
    with open(args.unlocked, "rb") as fh:
        unlocked = fh.read()
    try:
        tenda_restore.check_image(unlocked, True)
    except tenda_restore.Failed as e:
        die("%s: %s" % (args.unlocked, e))
    if unlocked == factory:
        die("the unlocked image is the factory file: nobody could log in after a way back. Give the one made by tools/tenda_unlock.py")
    if unlocked[0x40:0x200040] != factory[0x40:0x200040]:
        die("the kernel of the unlocked image is not Tenda's")
    os.makedirs(out, exist_ok=True)
    main_image, tftp = os.path.join(out, "main-i29.bin"), os.path.join(out, "tftp")
    os.makedirs(tftp)
    for work in (["image", args.factory, files["main"], main_image], ["initrd", args.factory, os.path.join(tftp, "i29-wifi.cpio")]):
        if subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "i29_wifi_fw.py"), *work], check=False).returncode:
            shutil.rmtree(out)
            die("the Wi-Fi firmware could not be put in the image (see above)")
    parts = []
    for path in (files["guard"], files["rescue"], main_image):
        with open(path, "rb") as fh:
            parts.append(fh.read())
    make_image.check_rescue(parts[1])
    if b"i29 boot guard" not in parts[0][:64]:
        die("guard.img is not the boot guard")
    full, image = os.path.join(out, "i29-full.img"), make_image.build(*parts)
    with open(full, "wb") as fh:
        fh.write(image)
    if args.page:
        if 64 + len(image) > len(factory):
            shutil.rmtree(out)
            die("%d bytes: more than Tenda's own file, its page may not have the memory" % (64 + len(image)))
        with open(os.path.join(out, "i29-page.bin"), "wb") as fh:
            fh.write(make_image.for_tenda(image))
    shutil.copy(files["installer"], os.path.join(out, "i29-install"))
    # The way back, ready before it is needed: in the folder that U-Boot reads, like the starts from RAM
    for name, data in (("tftp/uImage", unlocked[0x40:0x200040]), ("tftp/rootfs", unlocked[0x200040:]), ("tenda-unlocked.bin", unlocked)):
        with open(os.path.join(out, *name.split("/")), "wb") as fh:
            fh.write(data)
    shutil.copy(files["trial"], os.path.join(tftp, "i29-rescue.bin"))
    shutil.copy(files["ram"], os.path.join(tftp, "i29-ram.bin"))
    with open(os.path.join(out, "SHA256SUMS"), "w", encoding="utf-8") as fh:
        for where, _, names in sorted(os.walk(out)):
            for name in sorted(names):
                if name != "SHA256SUMS":
                    path = os.path.join(where, name)
                    fh.write("%s  %s\n" % (digest(path), os.path.relpath(path, out).replace(os.sep, "/")))
    print("""
READY in %s (vendor files inside: never publish it)

On the router, from /tmp, in the order of docs/guides/FIRST_FLASH_6.12.md, "The installation":
    /tmp/i29-install check /tmp/i29-full.img %s
    /tmp/i29-install write /tmp/i29-full.img %s ERASE""" % ((out,) + (digest(full),) * 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
