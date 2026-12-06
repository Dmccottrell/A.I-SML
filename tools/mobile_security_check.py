"""
mobile_security_check.py - A quick security check of the Android app (Kotlin) and, when it is in the repository, the iPhone app (Swift).
Used by .github/workflows/security.yml; it needs no network and no phone.

WHAT IT LOOKS FOR (each is a known way mobile apps leak data or can be attacked)
    HIGH (fails the build):
      * Android release settings that allow plain http, debugging or cloud backups of the saved login;
      * a WebView that hands the page a bridge into the app (addJavascriptInterface), opens local files to web pages, or ignores a bad certificate;
      * a file anyone on the phone can read or write (MODE_WORLD_READABLE / MODE_WORLD_WRITEABLE);
      * iPhone: "allow any http" (NSAllowsArbitraryLoads), a certificate check that is switched off, or a keychain item readable while the phone is locked;
      * a key, token or password written into the code.
    MEDIUM (reported, does not fail): a sign-in token kept in UserDefaults / SharedPreferences without encryption.

    python tools/mobile_security_check.py            -> prints what it found; exit code 1 when anything HIGH was found
"""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import re

ROOT = emvryx_paths.ROOT

# (severity, what it means, pattern, which files). The patterns read one file at a time; "release" files are the ones that ship to people
# (src/main), never the debug or test variants, which are allowed to talk to a test server on the PC.
RULES = [
    ("HIGH", "plain http allowed in the shipped app", re.compile(r'android:usesCleartextTraffic\s*=\s*"true"'), "manifest"),
    ("HIGH", "the shipped app can be debugged", re.compile(r'android:debuggable\s*=\s*"true"'), "manifest"),
    ("HIGH", "cloud backups would copy the saved login", re.compile(r'android:allowBackup\s*=\s*"true"'), "manifest"),
    ("HIGH", "plain http allowed for every address", re.compile(r'<base-config[^>]*cleartextTrafficPermitted\s*=\s*"true"'), "netconfig"),
    ("HIGH", "a WebView bridge into the app (a page could call app code)", re.compile(r"\baddJavascriptInterface\s*\("), "kotlin"),
    ("HIGH", "web pages may read the phone's files", re.compile(r"\b(setAllowFileAccessFromFileURLs|setAllowUniversalAccessFromFileURLs)\s*\(\s*true|"
                                                               r"\ballow(File|Universal)AccessFromFileURLs\s*=\s*true"), "kotlin"),
    ("HIGH", "a bad https certificate is accepted", re.compile(r"onReceivedSslError[\s\S]{0,300}?\.proceed\s*\("), "kotlin"),
    ("HIGH", "a trust-everything certificate check", re.compile(r"checkServerTrusted\s*\([^)]*\)\s*(:\s*Unit\s*)?\{\s*\}|HostnameVerifier\s*\{\s*_\s*,\s*_\s*->\s*true"), "kotlin"),
    ("HIGH", "a file anyone on the phone can read or write", re.compile(r"\bMODE_WORLD_(READABLE|WRITEABLE)\b"), "kotlin"),
    ("HIGH", "any http allowed on iPhone", re.compile(r"<key>NSAllowsArbitraryLoads</key>\s*<true\s*/>"), "plist"),
    ("HIGH", "a keychain item readable whenever the phone is on", re.compile(r"\bkSecAttrAccessibleAlways(ThisDeviceOnly)?\b"), "swift"),
    ("HIGH", "the https certificate check is switched off", re.compile(r"completionHandler\s*\(\s*\.useCredential\s*,\s*URLCredential\s*\(\s*trust"), "swift"),
    ("MEDIUM", "a sign-in token kept in plain UserDefaults", re.compile(r"UserDefaults[^\n]{0,80}\.set\([^\n]{0,80}(token|password|secret)", re.I), "swift"),
]
# A key or password typed into the code: a known key shape, or a long secret-looking value given to a variable named like one.
SECRET = re.compile(r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,}|sk-[A-Za-z0-9]{32,}|xox[bp]-[A-Za-z0-9-]{20,}|"
                    r"AIza[0-9A-Za-z_-]{35}|-----BEGIN (RSA |EC )?PRIVATE KEY-----)|"
                    r"\b(api_?key|secret|password|token)\s*[:=]\s*\"[A-Za-z0-9+/_=-]{24,}\"", re.I)
SKIP_DIRS = {"build", ".gradle", ".cxx", "test", "androidTest", "debug", "Tests", "UITests", ".git", "node_modules"}


def kind_of(path):
    """Which rules apply to a file: by its name and where it sits (only shipped code counts)."""
    rel = path.replace(os.sep, "/")
    name = os.path.basename(rel)
    if name == "AndroidManifest.xml" and "/src/main/" in rel:
        return "manifest"
    if name == "network_security_config.xml" and "/src/main/" in rel:
        return "netconfig"
    if name.endswith(".kt"):
        return "kotlin"
    if name.endswith(".swift"):
        return "swift"
    if name == "Info.plist":
        return "plist"
    return None


def files(root=ROOT):
    """Every Android and iPhone source file to check (android/ and ios/), test and build folders left out."""
    for top in ("android", "ios"):
        for d, dirs, names in os.walk(os.path.join(root, top)):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for n in names:
                p = os.path.join(d, n)
                if kind_of(p):
                    yield p


def check_text(path, text):
    """[(severity, message, path, line)] for one file's text."""
    kind, found = kind_of(path), []
    for severity, what, rx, applies in RULES:
        if applies == kind:
            for m in rx.finditer(text):
                found.append((severity, what, path, text.count("\n", 0, m.start()) + 1))
    if kind in ("kotlin", "swift", "plist"):
        for m in SECRET.finditer(text):
            found.append(("HIGH", "a key, token or password written into the code", path, text.count("\n", 0, m.start()) + 1))
    return found


def check(root=ROOT):
    out = []
    for p in files(root):
        with open(p, encoding="utf-8", errors="replace") as f:
            out += check_text(os.path.relpath(p, root), f.read())
    return out


def main():
    found = check()
    for severity, what, path, line in found:
        print(f"{severity}: {path}:{line}: {what}")
    high = sum(1 for f in found if f[0] == "HIGH")
    print(f"mobile security check: {high} high, {len(found) - high} medium")
    return 1 if high else 0


if __name__ == "__main__":
    sys.exit(main())
