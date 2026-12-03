"""Termux aarch64 패키지에서 adb와 의존 라이브러리를 뽑아 jniLibs 로 묶는다.

모든 비시스템 라이브러리를 lib<name>.so 형태의 고유 이름으로 바꾸고 NEEDED 를 고쳐 쓴다
(APK 의 nativeLibraryDir 에는 lib*.so 이름만 풀리기 때문).
"""
import os, re, subprocess, sys, shutil, urllib.request

WORK = sys.argv[1]
OUT = sys.argv[2]
BASE = "https://packages.termux.dev/apt/termux-main/"
SYSTEM = {"libc.so", "libdl.so", "libm.so", "liblog.so", "libandroid.so", "libz.so"}

os.makedirs(WORK, exist_ok=True)
idx = open(os.path.join(WORK, "Packages"), encoding="utf-8").read()
pkgs = {}
for block in idx.split("\n\n"):
    f = dict(re.findall(r"^([A-Za-z-]+): (.*)$", block, re.M))
    if "Package" in f:
        pkgs[f["Package"]] = f

def deps(name):
    d = pkgs[name].get("Depends", "")
    return [re.split(r"[ (]", x.strip())[0] for x in d.split(",") if x.strip()]

root = os.path.join(WORK, "root")
os.makedirs(root, exist_ok=True)
seen, queue = set(), ["android-tools"]
while queue:
    p = queue.pop()
    if p in seen or p not in pkgs:
        continue
    seen.add(p)
    deb = os.path.join(WORK, p + ".deb")
    if not os.path.exists(deb):
        urllib.request.urlretrieve(BASE + pkgs[p]["Filename"], deb)
    tmp = os.path.join(WORK, "x_" + p)
    os.makedirs(tmp, exist_ok=True)
    subprocess.run(["ar", "x", deb], cwd=tmp, check=True)
    data = [f for f in os.listdir(tmp) if f.startswith("data.tar")][0]
    subprocess.run(["tar", "xf", os.path.join(tmp, data), "-C", root], check=True)
    queue.extend(deps(p))
print("packages:", sorted(seen))

usr = os.path.join(root, "data/data/com.termux/files/usr")
libdir = os.path.join(usr, "lib")

def needed(path):
    out = subprocess.run(["readelf", "-d", path], capture_output=True, text=True).stdout
    return re.findall(r"\(NEEDED\)\s+Shared library: \[(.+?)\]", out)

def resolve(name):
    p = os.path.join(libdir, name)
    return os.path.realpath(p) if os.path.exists(p) else None

adb = os.path.join(usr, "bin/adb")
closure, todo = {}, [adb]
while todo:
    cur = todo.pop()
    for n in needed(cur):
        if n in SYSTEM and n != "libz.so":
            continue
        if n in closure:
            continue
        r = resolve(n)
        if r is None:
            if n in SYSTEM:
                continue
            sys.exit("missing lib: " + n)
        closure[n] = r
        todo.append(r)

# 고유 이름: lib<stem>.so 를 유지하되 버전 접미사 제거, 시스템과 충돌 피하려 'tx' 접두
def newname(n):
    stem = re.sub(r"\.so.*$", "", n)
    stem = stem[3:] if stem.startswith("lib") else stem
    return "libtx_" + stem.replace(".", "_") + ".so"

if os.path.exists(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
mapping = {n: newname(n) for n in closure}
targets = [(adb, os.path.join(OUT, "libadb.so"))] + [
    (src, os.path.join(OUT, mapping[n])) for n, src in closure.items()]
for src, dst in targets:
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o755)
    args = ["patchelf", "--remove-rpath"]
    for n in needed(dst):
        if n in mapping:
            args += ["--replace-needed", n, mapping[n]]
    if dst.endswith("libadb.so") is False:
        args += ["--set-soname", os.path.basename(dst)]
    subprocess.run(args + [dst], check=True)
    subprocess.run(["llvm-strip", "--strip-unneeded", dst], capture_output=True)

total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
print("bundled %d files, %.1f MB" % (len(os.listdir(OUT)), total / 1e6))
for f in sorted(os.listdir(OUT)):
    print(" ", f)
