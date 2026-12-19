#!/bin/sh
# Smoke test of the Docker builder image (FIRMWARE_DISTRIBUTION_SPEC T5.1), run INSIDE it:
#   docker build -t i29-builder . && docker run --rm --entrypoint sh i29-builder /work/tests/integration/builder_image_it.sh
# Builds i29_pro.bin from a synthetic stock image through the image's own entrypoint script,
# relying on the bundled cross-built i29prod (no --i29prod-bin), then verifies the result.
set -e
cd /work
fail=0
ok() { echo "  ok: $*"; }
ko() { echo "  FAIL: $*"; fail=1; }

# The image must never carry vendor firmware, configs or the git history
if find /work -type f \( -name '*.bin' -o -name '*.cfg' \) 2>/dev/null | grep -q .; then ko ".bin/.cfg found under /work"; else ok "no .bin/.cfg in /work"; fi
[ ! -d /work/.git ] && ok "no .git in image" || ko ".git copied into image"
[ -x /work/bin/i29prod ] && ok "bundled i29prod present" || ko "bundled i29prod missing"
command -v esbuild >/dev/null && ok "esbuild $(esbuild --version) installed" || ko "esbuild missing"

python3 - <<'PY' || fail=1
import os, subprocess, sys, tempfile
sys.path.insert(0, "tests"); sys.path.insert(0, "tools")
import test_firmware_build as t
td = tempfile.mkdtemp()
inp = t.make_synthetic_input_bin(td)
out = os.path.join(td, "i29_pro.bin")
r = subprocess.run(["python3", "/work/tools/build_pro_firmware.py", "--build", inp, out],
                   env=dict(os.environ, ROOT_PW="BuilderImage-Test-12"), capture_output=True, text=True)
if r.returncode != 0:
    print("  FAIL: entrypoint build rc=%d\n%s" % (r.returncode, r.stderr[-800:])); sys.exit(1)
print("  ok: entrypoint built i29_pro.bin from a synthetic stock image")
subprocess.run(["python3", "tools/verify_core.py", out], check=True, capture_output=True)
print("  ok: verify_core.py accepts the image")
lst = subprocess.run(["unsquashfs", "-l", "-o", "2097216", out], capture_output=True, text=True).stdout
for p in ("squashfs-root/usr/sbin/i29prod", "squashfs-root/etc/rc.d/S60i29prod",
          "squashfs-root/etc/uci-defaults/99-i29-pro-init", "squashfs-root/www/pro/app.js"):
    if p not in lst:
        print("  FAIL: missing in rootfs: " + p); sys.exit(1)
print("  ok: rootfs carries i29prod, S60i29prod, first-boot init and /pro/")
PY

[ "$fail" = 0 ] && echo "Builder image smoke test PASSED" || { echo "Builder image smoke test FAILED"; exit 1; }
