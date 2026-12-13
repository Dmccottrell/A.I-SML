"""tools/mobile_security_check.py: the quick Android / iPhone security check the security workflow runs. Each known mistake is caught, the debug
and test builds may talk to the PC over plain http, and today's app passes."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import importlib.util
import os
import tempfile
import unittest

_spec = importlib.util.spec_from_file_location("mobile_security_check", os.path.join(emvryx_paths.ROOT, "tools", "mobile_security_check.py"))
msc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(msc)

MAIN = "android/app/src/main/"


def found(path, text):
    return [(s, w) for s, w, _, _ in msc.check_text(path, text)]


class Rules(unittest.TestCase):
    def test_shipped_android_settings(self):
        self.assertEqual(found(MAIN + "AndroidManifest.xml", '<application android:usesCleartextTraffic="true" android:allowBackup="true">')[0][0], "HIGH")
        self.assertEqual(len(found(MAIN + "AndroidManifest.xml", '<application android:debuggable="true" android:allowBackup="true">')), 2)
        self.assertTrue(found(MAIN + "res/xml/network_security_config.xml", '<base-config cleartextTrafficPermitted="true" />'))

    def test_the_debug_and_phone_test_builds_may_use_http(self):
        self.assertEqual(found("android/app/src/debug/res/xml/network_security_config.xml", '<base-config cleartextTrafficPermitted="true" />'), [])
        self.assertEqual(found("android/app/src/debug/AndroidManifest.xml", '<application android:usesCleartextTraffic="true">'), [])

    def test_webview_and_file_mistakes_in_kotlin(self):
        for code in ('web.addJavascriptInterface(Bridge(), "app")', "settings.setAllowUniversalAccessFromFileURLs(true)",
                     "settings.allowFileAccessFromFileURLs = true",
                     "override fun onReceivedSslError(v: WebView, h: SslErrorHandler, e: SslError) { h.proceed() }",
                     "override fun checkServerTrusted(c: Array<X509Certificate>, a: String) {}",
                     "HostnameVerifier { _, _ -> true }", 'ctx.openFileOutput("x", Context.MODE_WORLD_READABLE)'):
            self.assertEqual([s for s, _ in found(MAIN + "java/A.kt", code)], ["HIGH"], code)
        self.assertEqual(found(MAIN + "java/A.kt", "settings.allowFileAccess = false\nval ok = true"), [])

    def test_iphone_mistakes(self):
        self.assertTrue(found("ios/Emvryx/Info.plist", "<key>NSAllowsArbitraryLoads</key>\n<true/>"))
        self.assertEqual(found("ios/Emvryx/Info.plist", "<key>NSAllowsArbitraryLoads</key>\n<false/>"), [])
        self.assertEqual(found("ios/Emvryx/Keys.swift", "kSecAttrAccessible: kSecAttrAccessibleAlways")[0][0], "HIGH")
        self.assertEqual(found("ios/Emvryx/Net.swift", "completionHandler(.useCredential, URLCredential(trust: t))")[0][0], "HIGH")
        self.assertEqual(found("ios/Emvryx/Store.swift", 'UserDefaults.standard.set(t, forKey: "token")')[0][0], "MEDIUM")
        self.assertEqual(found("ios/Emvryx/Keys.swift", "kSecAttrAccessible: kSecAttrAccessibleWhenUnlockedThisDeviceOnly"), [])

    def test_a_key_written_into_the_code(self):
        self.assertTrue(found(MAIN + "java/A.kt", 'val k = "ghp_' + "a" * 36 + '"'))
        self.assertTrue(found("ios/Emvryx/A.swift", 'let apiKey = "' + "Q" * 30 + '"'))
        self.assertEqual(found(MAIN + "java/A.kt", 'val label = "Paste your GitHub token"'), [])

    def test_test_and_build_folders_are_skipped(self):
        with tempfile.TemporaryDirectory() as root:
            for rel in ("android/app/src/test/java/T.kt", "android/app/build/gen/G.kt", "android/app/src/main/java/M.kt"):
                os.makedirs(os.path.join(root, os.path.dirname(rel)), exist_ok=True)
                with open(os.path.join(root, rel), "w") as f:
                    f.write('web.addJavascriptInterface(B(), "x")')
            self.assertEqual([p for _, _, p, _ in msc.check(root)], [os.path.join("android", "app", "src", "main", "java", "M.kt")])

    def test_todays_app_passes(self):
        self.assertEqual([f for f in msc.check() if f[0] == "HIGH"], [])


if __name__ == "__main__":
    unittest.main()
