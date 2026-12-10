# -*- coding: utf-8 -*-
"""把移动端网页打包成一个可安装的 APK（WebView 壳，完全离线）。

不依赖 Gradle：aapt2 编译资源 → javac 编译 Java → d8 转 dex → 自己塞进 zip →
zipalign → apksigner 签名。构建完会打印 badging 和签名校验结果。

注意：aapt2 在 Windows 上处理中文路径会失败（读目录报「找不到文件」，
写目标报「数据无效」）。所以脚本用 `subst` 把工作区映射成一个临时盘符，
所有给工具链的路径都是纯英文，产物最后再拷回 `移动端/dist/`。

用法：
    python 移动端\\android\\build_apk.py
"""
import atexit
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEB = os.path.join(ROOT, "移动端")
ANDROID = os.path.join(WEB, "android")
DIST = os.path.join(WEB, "dist")

TOOLCHAIN = os.path.join(ROOT, "_android", "toolchain")
JDK = os.path.join(TOOLCHAIN, "jdk17")
BT = os.path.join(TOOLCHAIN, "build-tools")
PLATFORM = os.path.join(TOOLCHAIN, "platform-33")

APK_NAME = "FX久留美-v1.1.0.apk"
VERSION_CODE = "1"
VERSION_NAME = "1.0"
MIN_SDK = "24"
TARGET_SDK = "33"

_DRIVE = None


def shim_path():
    """把工作区映射成一个盘符，返回该盘符，例如 'X:'。"""
    global _DRIVE
    if _DRIVE:
        return _DRIVE
    for letter in "XYZVUW":
        drive = letter + ":"
        if os.path.isdir(drive + "\\") and letter != "X":
            continue
        proc = subprocess.run(["subst", drive, ROOT], capture_output=True)
        if proc.returncode == 0 and os.path.isdir(drive + "\\"):
            _DRIVE = drive
            atexit.register(lambda: subprocess.run(["subst", drive, "/D"], capture_output=True))
            return drive
    raise SystemExit("无法创建临时盘符（subst 失败）")


def shim(*parts):
    """把工作区内的相对片段拼成英文路径。"""
    return os.path.join(shim_path() + "\\", *parts)


class Paths:
    def __init__(self):
        self.build = shim("_android", "build")
        self.res = os.path.join(self.build, "res")
        self.manifest = os.path.join(self.build, "AndroidManifest.xml")
        self.java = os.path.join(self.build, "java")
        self.assets = os.path.join(self.build, "assets")
        self.classes = os.path.join(self.build, "classes")
        self.dex = os.path.join(self.build, "dex")
        self.out = os.path.join(self.build, "out")
        self.keystore = os.path.join(self.build, "debug.keystore")

        self.java_exe = shim("_android", "toolchain", "jdk17", "bin", "java.exe")
        self.javac_exe = shim("_android", "toolchain", "jdk17", "bin", "javac.exe")
        self.keytool_exe = shim("_android", "toolchain", "jdk17", "bin", "keytool.exe")
        self.aapt2 = shim("_android", "toolchain", "build-tools", "aapt2.exe")
        self.zipalign = shim("_android", "toolchain", "build-tools", "zipalign.exe")
        self.d8_jar = shim("_android", "toolchain", "build-tools", "lib", "d8.jar")
        self.apksigner = shim("_android", "toolchain", "build-tools", "lib", "apksigner.jar")
        self.android_jar = shim("_android", "toolchain", "platform-33", "android.jar")


def run(cmd):
    shown = " ".join(c if i == 0 else c for i, c in enumerate(cmd))
    print("  $", shown[:150])
    proc = subprocess.run(cmd, capture_output=True)
    out = (proc.stdout + proc.stderr).decode("utf-8", "replace").strip()
    if proc.returncode != 0:
        print(out[:2000])
        raise SystemExit(f"命令失败（{proc.returncode}）：{os.path.basename(cmd[0])}")
    if out:
        print("   ", out.splitlines()[-1][:160])
    return out


def check_tools(p):
    missing = [x for x in (p.java_exe, p.javac_exe, p.keytool_exe, p.aapt2, p.zipalign,
                           p.d8_jar, p.apksigner, p.android_jar) if not os.path.exists(x)]
    if missing:
        raise SystemExit("工具链不全，缺：\n  " + "\n  ".join(missing))


def prepare(p):
    if os.path.isdir(p.build):
        shutil.rmtree(p.build)
    for d in (p.out, p.classes, p.dex, p.assets):
        os.makedirs(d, exist_ok=True)

    # 网页整包放进 assets/www
    www = os.path.join(p.assets, "www")
    os.makedirs(www, exist_ok=True)
    shutil.copy2(os.path.join(WEB, "index.html"), www)
    shutil.copy2(os.path.join(WEB, "manifest.json"), www)
    for folder in ("css", "js", "assets"):
        shutil.copytree(os.path.join(WEB, folder), os.path.join(www, folder))

    # 工程文件（res / java / manifest）复制到临时盘符下
    shutil.copytree(os.path.join(ANDROID, "res"), p.res)
    shutil.copytree(os.path.join(ANDROID, "java"), p.java)
    shutil.copy2(os.path.join(ANDROID, "AndroidManifest.xml"), p.manifest)

    size = sum(os.path.getsize(os.path.join(dp, f))
               for dp, _, fs in os.walk(www) for f in fs)
    print(f"  网页文件 {size/1024:.0f} KB 已放进 assets/www")


def build(p):
    res_zip = os.path.join(p.out, "res.zip")
    base_apk = os.path.join(p.out, "base.apk")
    unsigned = os.path.join(p.out, "unsigned.apk")
    aligned = os.path.join(p.out, "aligned.apk")
    signed = os.path.join(p.out, "signed.apk")

    print("[1/7] 编译资源")
    run([p.aapt2, "compile", "--dir", p.res, "-o", res_zip])

    print("[2/7] 链接资源并打入 assets")
    run([p.aapt2, "link", "-o", base_apk,
         "-I", p.android_jar,
         "--manifest", p.manifest,
         "-R", res_zip,
         "-A", p.assets,
         "--min-sdk-version", MIN_SDK,
         "--target-sdk-version", TARGET_SDK,
         "--version-code", VERSION_CODE,
         "--version-name", VERSION_NAME,
         "--auto-add-overlay"])

    print("[3/7] 编译 Java")
    main_java = os.path.join(p.java, "com", "kurumi", "fx", "MainActivity.java")
    run([p.javac_exe, "-encoding", "UTF-8", "-source", "8", "-target", "8",
         "-Xlint:-options", "-classpath", p.android_jar, "-d", p.classes, main_java])

    print("[4/7] 转成 dex")
    class_files = [os.path.join(dp, f) for dp, _, fs in os.walk(p.classes)
                   for f in fs if f.endswith(".class")]
    run([p.java_exe, "-cp", p.d8_jar, "com.android.tools.r8.D8",
         "--lib", p.android_jar, "--min-api", MIN_SDK, "--release",
         "--output", p.dex] + class_files)

    print("[5/7] classes.dex 塞进 APK")
    shutil.copy2(base_apk, unsigned)
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.write(os.path.join(p.dex, "classes.dex"), "classes.dex")

    print("[6/7] 对齐")
    run([p.zipalign, "-f", "-p", "4", unsigned, aligned])

    print("[7/7] 生成调试签名并签名")
    if not os.path.exists(p.keystore):
        run([p.keytool_exe, "-genkeypair", "-keystore", p.keystore, "-storepass", "android",
             "-keypass", "android", "-alias", "androiddebugkey", "-keyalg", "RSA",
             "-keysize", "2048", "-validity", "10000",
             "-dname", "CN=Android Debug,O=Android,C=US"])
    run([p.java_exe, "-jar", p.apksigner, "sign", "--ks", p.keystore,
         "--ks-pass", "pass:android", "--key-pass", "pass:android",
         "--out", signed, aligned])

    os.makedirs(DIST, exist_ok=True)
    out_apk = os.path.join(DIST, APK_NAME)
    shutil.copy2(signed, out_apk)
    return out_apk


def verify(p, apk):
    print("\n=== 校验 ===")
    badging = run([p.aapt2, "dump", "badging", apk])
    for line in badging.splitlines():
        if line.startswith(("package:", "sdkVersion", "targetSdkVersion",
                            "application-label", "launchable-activity")):
            print("  ", line)
    run([p.java_exe, "-jar", p.apksigner, "verify", "--print-certs", apk])
    with zipfile.ZipFile(apk) as zf:
        names = zf.namelist()
    print(f"   条目 {len(names)} 个；classes.dex {'有' if 'classes.dex' in names else '缺'}；"
          f"网页资源 {'有' if any(n.startswith('assets/www/') for n in names) else '缺'}；"
          f"大小 {os.path.getsize(apk)/1024/1024:.1f} MB")


def main():
    p = Paths()
    check_tools(p)
    print("构建目录：", p.build)
    prepare(p)
    apk = build(p)
    verify(p, apk)
    print("\n完成：", apk)
    return 0


if __name__ == "__main__":
    sys.exit(main())
