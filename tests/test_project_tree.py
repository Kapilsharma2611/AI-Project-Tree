import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from project_tree.core import ProjectError, create_project, generate, validate_files
from project_tree.web import make_handler


class ProjectTests(unittest.TestCase):
    def test_validate_rejects_unsafe_and_conflicting_paths(self):
        for paths in [
            ["../escape"], ["/absolute"], ["a/../../escape"], [".git/config"],
            ["a\\b"], ["a", "a"], ["a", "a/b"], ["a//b"], ["C:/file"],
        ]:
            with self.subTest(paths=paths), self.assertRaises(ProjectError):
                validate_files({"files": [{"path": p, "content": ""} for p in paths]})

    def test_creates_files_without_overwriting(self):
        files = validate_files({"files": [
            {"path": "src/main.py", "content": "print('hello')\n"},
            {"path": "README.md", "content": "# Hello\n"},
        ]})
        with tempfile.TemporaryDirectory() as parent:
            output = Path(parent) / "project"
            tree = create_project(files, output)
            self.assertEqual((output / "src/main.py").read_text(), "print('hello')\n")
            self.assertIn("main.py", tree)
            with self.assertRaises(ProjectError):
                create_project(files, output)
            self.assertEqual((output / "README.md").read_text(), "# Hello\n")

    def test_provider_request_and_response(self):
        result = {"files": [{"path": "README.md", "content": "# Test"}]}
        body = json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, size):
                return body

        with patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}, clear=True):
            with patch("project_tree.core.urllib.request.urlopen", return_value=Response()) as urlopen:
                files = generate("a test project", "github")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://models.github.ai/inference/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertEqual(json.loads(request.data)["messages"][1]["content"], "a test project")
        self.assertEqual(str(files[0][0]), "README.md")

    def test_invalid_provider_response_is_reported(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test"}, clear=True):
            with patch("project_tree.core.urllib.request.urlopen", side_effect=TimeoutError()):
                with self.assertRaisesRegex(ProjectError, "timed out"):
                    generate("test", "openai")


class WebTests(unittest.TestCase):
    def test_web_generates_and_rejects_cross_origin(self):
        with tempfile.TemporaryDirectory() as parent:
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Path(parent), "ollama"))
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                port = server.server_port
                body = json.dumps({"name": "demo", "description": "test", "provider": "ollama", "model": ""})
                headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
                conn = http.client.HTTPConnection("127.0.0.1", port)
                files = validate_files({"files": [{"path": "main.py", "content": "pass\n"}]})
                with patch("project_tree.web.generate", return_value=files):
                    conn.request("POST", "/generate", body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn("main.py", json.loads(response.read())["tree"])
                    self.assertEqual((Path(parent) / "demo/main.py").read_text(), "pass\n")
                    conn.request("POST", "/generate", body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()
                    headers["Origin"] = "http://evil.example"
                    conn.request("POST", "/generate", body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                conn.close()
            finally:
                server.shutdown()
                thread.join()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
