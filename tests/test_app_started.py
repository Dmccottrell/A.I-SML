"""tests/test_code_sessions.app_started: when the app never starts in a browser test, the failure says what the page showed (here: the sign-in
screen, because the key is wrong), so a rare failure on a busy test machine can be understood from its log alone."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import unittest

import browser_check
from tests.test_app_server import Base
from tests.test_browser_check import find_browser
from tests.test_code_sessions import app_started


@unittest.skipUnless(browser_check.available() and find_browser(), "needs the playwright package and a Chromium, Edge or Chrome")
class Started(Base):
    def test_a_page_that_never_starts_says_what_it_shows(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=find_browser())
            try:
                page = b.new_context(extra_http_headers={"Authorization": "Bearer emvx_not_a_real_key"}).new_page()
                page.goto(f"http://127.0.0.1:{self.port}/")
                with self.assertRaises(AssertionError) as e:
                    app_started(page, seconds=3)
                self.assertIn("the app never started within 3 s", str(e.exception))
                self.assertIn("'auth': True", str(e.exception))
            finally:
                b.close()

    def test_a_page_that_starts_passes(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=find_browser())
            try:
                page = b.new_context(extra_http_headers={"Authorization": "Bearer " + self.state.owner_key()}).new_page()
                page.goto(f"http://127.0.0.1:{self.port}/")
                self.assertTrue(app_started(page))
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
