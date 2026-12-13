import json
import os
from pathlib import Path, PurePosixPath
import urllib.error
import urllib.request


PROVIDERS = {
    "openai": ("https://api.openai.com/v1/chat/completions", "gpt-4o-mini", "OPENAI_API_KEY"),
    "github": ("https://models.github.ai/inference/chat/completions", "openai/gpt-4o-mini", "GITHUB_TOKEN"),
    "ollama": (None, "qwen2.5-coder:7b", None),
}
MAX_RESPONSE = 2_000_000
MAX_FILES = 100
SYSTEM_PROMPT = """Create a small, useful starter project for the user's description.
Return ONLY a JSON object with a "files" array. Each element must be an object
with string properties "path" (a relative POSIX file path) and "content" (the
complete UTF-8 file content). Include a README and appropriate starter files.
Do not include an enclosing project directory, markdown fences, binary files,
secrets, or more than 100 files. Do not use absolute paths or .. components."""


class ProjectError(Exception):
    """An expected generation or filesystem error."""


def generate(description, provider, model=None):
    if not description.strip() or len(description) > 4000:
        raise ProjectError("Description must contain 1 to 4000 characters.")
    if provider not in PROVIDERS:
        raise ProjectError(f"Unknown provider: {provider}")
    url, default_model, key_name = PROVIDERS[provider]
    model = model or os.environ.get("AI_PROJECT_MODEL") or default_model
    headers = {"Content-Type": "application/json"}
    if key_name:
        key = os.environ.get(key_name)
        if not key:
            raise ProjectError(f"Set the {key_name} environment variable.")
        headers["Authorization"] = f"Bearer {key}"
    else:
        url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/") + "/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": description},
        ],
        "temperature": 0.2,
    }
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            raise ProjectError("Provider response exceeds the size limit.")
        body = json.loads(data)
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("message content is not text")
        return validate_files(json.loads(content))
    except urllib.error.HTTPError as exc:
        raise ProjectError(f"Provider returned HTTP {exc.code}; check your credentials and model access.") from exc
    except urllib.error.URLError as exc:
        raise ProjectError(f"Could not reach the provider: {exc.reason}") from exc
    except TimeoutError as exc:
        raise ProjectError("Provider request timed out.") from exc
    except (ValueError, KeyError, IndexError, TypeError, UnicodeError) as exc:
        raise ProjectError("Provider returned an invalid response or project JSON.") from exc


def validate_files(document):
    if not isinstance(document, dict) or not isinstance(document.get("files"), list):
        raise ProjectError('Expected an object containing a "files" array.')
    files = document["files"]
    if not 1 <= len(files) <= MAX_FILES:
        raise ProjectError(f"Project must contain 1 to {MAX_FILES} files.")
    paths = set()
    result = []
    total = 0
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("content"), str):
            raise ProjectError("Each file must have a string path and content.")
        name, content = item["path"], item["content"]
        parts = name.split("/")
        if (len(name) > 500 or "\\" in name or ":" in name or
                any(part in ("", ".", "..") or part.lower() == ".git" or
                    any(ord(char) < 32 for char in part) for part in parts)):
            raise ProjectError(f"Unsafe file path: {name!r}")
        path = PurePosixPath(name)
        if path.is_absolute() or name in paths:
            raise ProjectError(f"Absolute or duplicate file path: {name!r}")
        paths.add(name)
        total += len(content.encode("utf-8"))
        if total > MAX_RESPONSE:
            raise ProjectError("Generated files exceed the size limit.")
        result.append((path, content))
    for path, _ in result:
        if any(str(parent) in paths for parent in path.parents if str(parent) != "."):
            raise ProjectError(f"File conflicts with a directory: {path}")
    return result


def create_project(files, output):
    output = Path(output)
    try:
        output.mkdir(parents=True, exist_ok=False)
        for path, content in files:
            target = output.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="") as stream:
                stream.write(content)
    except (OSError, UnicodeError) as exc:
        raise ProjectError(f"Could not create project at {output}: {exc}") from exc
    return format_tree(output.name, files)


def format_tree(name, files):
    tree = {}
    for path, _ in files:
        node = tree
        for part in path.parts:
            node = node.setdefault(part, {})
    lines = [name + "/"]

    def visit(node, prefix):
        entries = sorted(node.items())
        for index, (part, children) in enumerate(entries):
            last = index == len(entries) - 1
            lines.append(prefix + ("└── " if last else "├── ") + part + ("/" if children else ""))
            visit(children, prefix + ("    " if last else "│   "))

    visit(tree, "")
    return "\n".join(lines)
