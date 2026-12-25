#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Builds the whole image of a commit on your own computer, with the steps of the CI, read from its workflow (G5).

  build_like_ci.py FOLDER [--commit REF] [--until "STEP"] [--list]

FOLDER (new, about 25 GB) receives i29/ (this repository at that commit) and port/ (the community port). The images are then
in FOLDER/port/bin/targets/lantiq/xrx500/, without the Wi-Fi firmware, like those of the CI. Linux only, with the packages of
the step "Install OpenWrt build dependencies" and python3-yaml, as an ordinary user. The number of jobs is the number of
processors that the program may use (taskset, or docker --cpuset-cpus). A step that ended is not done again.
Two such builds, in different folders, are compared with tools/compare_builds.py.
"""
import argparse, os, re, shutil, subprocess, sys, time
import yaml

WORKFLOW = ".github/workflows/research-kernel-xrx500.yml"
FIRST, LAST = "Fetch the port at the pinned commit", "Build tools, toolchain, kernel, packages and images"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder")
    a.add_argument("--commit", default="HEAD")
    a.add_argument("--until", default=LAST, help="last step, by the start of its name")
    a.add_argument("--list", action="store_true", help="only say which steps would run")
    o = a.parse_args()
    top = os.path.abspath(o.folder)
    os.umask(0o022)                                             # as on the CI: some files keep in the image the rights of the checkout
    i29 = os.path.join(top, "i29")
    if not o.list and not os.path.isdir(i29):
        os.makedirs(top, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--no-checkout", REPO, i29], check=True)
        sha = subprocess.run(["git", "-C", REPO, "rev-parse", o.commit + "^{commit}"], check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", i29, "checkout", "-q", sha], check=True)
    with open(os.path.join(REPO if o.list else i29, WORKFLOW), encoding="utf-8") as f:
        w = yaml.safe_load(f)
    job = w["jobs"]["kernel"]
    names = [s.get("name", "") for s in job["steps"]]
    ends = [i for i, n in enumerate(names) if n.startswith(o.until)]
    if FIRST not in names or len(ends) != 1 or ends[0] < names.index(FIRST):
        sys.exit("the workflow has changed: no step %r, or not exactly one %r after it" % (FIRST, o.until))
    env = dict(os.environ, GITHUB_WORKSPACE=top, RUNNER_TEMP=os.path.join(top, "tmp"), FORCE_UNSAFE_CONFIGURE="1",
               GITHUB_STEP_SUMMARY=os.path.join(top, "summary.md"), GITHUB_ENV=os.devnull, GITHUB_OUTPUT=os.devnull)
    for e in (w.get("env"), job.get("env")):
        env.update({k: str(v) for k, v in (e or {}).items() if "${{" not in str(v)})
    for n, s in list(zip(names, job["steps"]))[names.index(FIRST):ends[0] + 1]:
        if "run" not in s:
            sys.exit("the step %r is not a script: do it by hand" % n)
        if "esbuild" in n and shutil.which("esbuild"):
            continue
        if "${{" in s["run"]:
            sys.exit("the step %r uses a value that only GitHub has" % n)
        slug = re.sub(r"[^a-z0-9]+", "-", n.lower())[:40].strip("-")
        done, log = os.path.join(top, "done-" + slug), os.path.join(top, slug + ".log")
        print("%s%s" % (n, " (already done)" if os.path.exists(done) else ""), flush=True)
        if o.list or os.path.exists(done):
            continue
        os.makedirs(env["RUNNER_TEMP"], exist_ok=True)
        t = time.time()
        with open(log, "w") as f:
            r = subprocess.run(["bash", "-e", "-c", s["run"]], cwd=os.path.join(top, s.get("working-directory", ".")), env=env,
                               stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        if r:
            with open(log, errors="replace") as f:
                sys.stdout.writelines(f.readlines()[-30:])
            sys.exit("FAILED (%d), see %s" % (r, log))
        open(done, "w").close()
        print("  ok, %d s" % (time.time() - t), flush=True)

if __name__ == "__main__":
    main()
