import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from .core import PROVIDERS, ProjectError, create_project, generate


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AI Project Tree</title><style>
body{font:16px system-ui;max-width:700px;margin:3rem auto;padding:0 1rem;color:#172033}
label{display:block;margin:1rem 0}input,textarea,select,button{box-sizing:border-box;font:inherit;padding:.6rem;width:100%}
textarea{min-height:8rem}button{background:#264bc4;color:white;border:0;cursor:pointer}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef2fa;padding:1rem}
</style></head><body><h1>AI Project Tree</h1>
<p>Describe a project to create starter files locally. Review generated code before running it.</p>
<form id="form"><label>Project name<input name="name" required pattern="[A-Za-z0-9][A-Za-z0-9_-]{0,63}"></label>
<label>Description<textarea name="description" maxlength="4000" required></textarea></label>
<label>Provider<select name="provider">OPTIONS</select></label>
<label>Model (optional)<input name="model"></label>
<button>Generate project</button></form><pre id="result" aria-live="polite"></pre>
<script>
const form=document.querySelector('#form'), result=document.querySelector('#result');
form.addEventListener('submit',async e=>{e.preventDefault(); const button=form.querySelector('button');
button.disabled=true; result.textContent='Generating...';
try {const response=await fetch('/generate',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify(Object.fromEntries(new FormData(form)))});
const data=await response.json(); result.textContent=response.ok?data.tree:'Error: '+data.error;
} catch (error) {result.textContent='Error: '+error.message;} finally {button.disabled=false;}});
</script></body></html>"""


def make_handler(output_root, default_provider):
    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status, value):
            data = json.dumps(value).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            options = "".join(
                f'<option value="{name}"{" selected" if name == default_provider else ""}>{name}</option>'
                for name in PROVIDERS
            )
            data = PAGE.replace("OPTIONS", options).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path != "/generate":
                self.send_error(404)
                return
            origin = self.headers.get("Origin")
            parsed = urlsplit(origin) if origin else None
            if (not parsed or parsed.scheme != "http" or parsed.netloc != self.headers.get("Host")
                    or parsed.hostname not in ("127.0.0.1", "localhost")):
                self.send_json(403, {"error": "Requests must originate from the local web interface."})
                return
            if self.headers.get_content_type() != "application/json":
                self.send_json(415, {"error": "Expected JSON."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 12000:
                    raise ValueError("Invalid request size.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Expected an object.")
                name = data.get("name")
                description = data.get("description")
                provider = data.get("provider")
                model = data.get("model")
                if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
                    raise ValueError("Project name must contain only letters, numbers, underscores, and hyphens.")
                if not isinstance(description, str) or not isinstance(provider, str) or not isinstance(model, str):
                    raise ValueError("Description, provider, and model must be strings.")
                output = output_root / name
                if output.exists():
                    raise ValueError("Project directory already exists.")
                files = generate(description, provider, model or None)
                self.send_json(200, {"tree": create_project(files, output)})
            except (ValueError, UnicodeError, ProjectError) as exc:
                self.send_json(400, {"error": str(exc)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Run the local AI Project Tree interface.")
    parser.add_argument("--provider", choices=PROVIDERS, default="openai")
    parser.add_argument("--output-root", default="projects")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(Path(args.output_root), args.provider))
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
