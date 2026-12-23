# The settings of the image: a full storage

`100-commit-keep-the-file-when-the-write-fails.patch` changes OpenWrt's `uci` (`file.c`). `port/apply.sh` puts it in the package, so
every image has it.

| Storage full, then `uci commit` | Without the patch | With it |
|---|---|---|
| Answer | 0, "done" | 1, `uci: I/O error` |
| Settings file | Replaced by an empty or a cut one | Untouched |
| The change | Lost | Lost |

Everything that saves a setting goes through this code: `/pro/`, the start-up scripts, SSH. `/pro/` now says which file could not be written.
Seen on OpenWrt 25.12.0 and in the version of the port (`66127cd`), 2026-12-23. `uci`'s current code still has the defect.

```sh
B=port/build_dir/target-mips_interaptiv_musl      # a built port; the test compiles uci for the PC
python3 research/kernel-6.12/uci/test_full_storage.py $B/uci-2* $(ls -d $B/libubox-* | tail -1)     # needs the right to mount a tmpfs
```

Not tried on the i29, whose storage is another file system (JFFS2 or UBIFS behind an overlay) than the test's (tmpfs).
