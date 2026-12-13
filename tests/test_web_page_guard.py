"""Reading the pages of a web search must never reach inside the server's own network. A search result (or a public page that redirects) could
point at this computer or the home network (the model server on 127.0.0.1, a router's admin page, a cloud machine's secrets address) or at a
file on disk; its text would then be handed to the model and shown in the answer. Only public http(s) pages are read, redirects included."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)); import emvryx_paths  # noqa: E402,F401
import http.server
import tempfile
import threading
import time
import unittest

import web_search

FILLER = " ".join("Day %d at the depot was quiet and the logs were filed as usual." % i for i in range(12))
PAGE = "<html><body><p>The secret access code for the blue cabinet is harbor-4417, kept on the inside network only. " + FILLER + "</p></body></html>"


class Secret(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode()
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Guard(unittest.TestCase):
    def setUp(self):
        web_search.forget_recent()
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), Secret)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)                   # clean-ups run last-first: stop the thread, THEN close its socket (CleanStop)
        self.addCleanup(self.srv.shutdown)

    def read(self, url):
        results = [{"title": "t", "url": url, "text": "short"}]
        web_search.read_pages(results, "what is the secret access code for the blue cabinet", budget=5)
        return results[0]["text"]

    def test_a_result_that_points_at_this_computer_is_not_read(self):
        port = self.srv.server_address[1]
        for url in (f"http://127.0.0.1:{port}/", f"http://localhost:{port}/", f"http://[::1]:{port}/"):
            self.assertNotIn("harbor-4417", self.read(url), url)

    def test_a_file_on_disk_is_not_read(self):
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
            f.write(PAGE)
        self.addCleanup(os.remove, f.name)
        self.assertNotIn("harbor-4417", self.read("file://" + f.name))

    def test_private_and_odd_addresses_are_refused(self):
        for url in ("http://192.168.1.1/", "http://10.0.0.5/admin", "http://169.254.169.254/latest/meta-data/", "ftp://example.com/x", "http://user:pw@8.8.8.8/",
                    "http://0.0.0.0/", "gopher://8.8.8.8/", ""):
            with self.assertRaises(ValueError, msg=url):
                web_search.public_page_url(url)

    def test_a_public_address_is_allowed(self):
        public = lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))]          # noqa: E731 - a stand-in for the name lookup
        self.assertEqual(web_search.public_page_url("https://example.com/a?b=1", resolver=public), "https://example.com/a?b=1")
        inside = lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0)), (2, 1, 6, "", ("10.0.0.7", 0))]      # noqa: E731 - one of its addresses is inside
        with self.assertRaises(ValueError):
            web_search.public_page_url("https://example.com/", resolver=inside)

    def test_a_redirect_to_the_inside_is_refused(self):
        handler = web_search._PublicRedirects()
        with self.assertRaises(ValueError):
            handler.redirect_request(None, None, 302, "Found", {}, f"http://127.0.0.1:{self.srv.server_address[1]}/")


if __name__ == "__main__":
    unittest.main()


class CleanStop(unittest.TestCase):
    """The test page server must be stopped before its socket is closed. The other way round, its thread keeps waiting on a closed socket:
    Windows (which waits with select()) raises there, and the thread's error at exit crashed the whole test file on the Windows CI job."""

    def test_the_page_server_stops_without_an_error(self):
        import selectors, socketserver
        from unittest import mock
        errors, close = [], socketserver.TCPServer.server_close

        def close_then_wait(srv):                                     # Windows notices the closed socket at once; Linux only on its next look,
            close(srv)                                                # after the 0.5 s poll: waiting that long makes Linux show the same thing
            time.sleep(0.8)
        with mock.patch.object(socketserver, "_ServerSelector", selectors.SelectSelector), \
                mock.patch.object(socketserver.TCPServer, "server_close", close_then_wait), \
                mock.patch.object(threading, "excepthook", lambda args: errors.append(args.exc_value)):
            before = set(threading.enumerate())
            case = Guard("test_a_file_on_disk_is_not_read")
            case.setUp()
            started = [t for t in threading.enumerate() if t not in before]
            case.doCleanups()
            for t in started:
                t.join(5)
        self.assertEqual(errors, [])
