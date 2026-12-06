"""The server's port belongs to it alone. On Windows, SO_REUSEADDR lets ANOTHER program bind the same port while Emvryx is using it and take its
connections (a local program could pose as Emvryx; in the tests, two test servers could share a port, so a page reached the wrong one and never
started). So on Windows the server asks for SO_EXCLUSIVEADDRUSE instead; elsewhere SO_REUSEADDR stays (there it only allows a quick restart)."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import socket
import unittest
from unittest import mock

import app_server


class FakeSocket:
    def __init__(self):
        self.options = []

    def setsockopt(self, level, name, value):
        self.options.append(name)

    def bind(self, address):
        self.bound = address

    def getsockname(self):
        return ("127.0.0.1", 8123)


class Bind(unittest.TestCase):
    def bind_on(self, name):
        srv = app_server.Server.__new__(app_server.Server)
        srv.socket, srv.server_address = FakeSocket(), ("127.0.0.1", 0)
        with mock.patch.object(app_server.os, "name", name), mock.patch.object(socket, "SO_EXCLUSIVEADDRUSE", -5, create=True):
            srv.server_bind()
        return srv.socket.options

    def test_windows_keeps_the_port_to_itself(self):
        options = self.bind_on("nt")
        self.assertIn(-5, options)                                   # SO_EXCLUSIVEADDRUSE
        self.assertNotIn(socket.SO_REUSEADDR, options)

    def test_elsewhere_a_quick_restart_still_works(self):
        options = self.bind_on("posix")
        self.assertIn(socket.SO_REUSEADDR, options)

    def test_the_page_checker_server_does_the_same(self):
        import browser_check
        srv = browser_check._OwnPort.__new__(browser_check._OwnPort)
        srv.socket, srv.server_address = FakeSocket(), ("127.0.0.1", 0)
        with mock.patch.object(browser_check.os, "name", "nt"), mock.patch.object(socket, "SO_EXCLUSIVEADDRUSE", -5, create=True):
            srv.server_bind()
        self.assertIn(-5, srv.socket.options)
        self.assertNotIn(socket.SO_REUSEADDR, srv.socket.options)

    def test_a_real_server_still_starts_and_answers(self):
        import threading, urllib.request
        srv = app_server.make_server(app_server.AppState(data_dir=None), port=0, quiet=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/status", timeout=10) as r:
                self.assertEqual(r.status, 200)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
