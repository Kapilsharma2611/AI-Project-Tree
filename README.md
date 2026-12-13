# AI Project Tree

Describe a project in any programming language and generate its directories and
starter files using OpenAI, GitHub Models, or a local Ollama model. Use the
Python CLI, a local web interface, or a manually triggered GitHub Actions workflow.
Generated code is AI-produced: review it before running or publishing it.

Requires Python 3.10 or later; there are no Python package dependencies.

## Set up a provider

Choose one:

```sh
export OPENAI_API_KEY="your-key"
export AI_PROJECT_MODEL="gpt-4o-mini"  # optional
```

```sh
export GITHUB_TOKEN="your-token"       # must have access to GitHub Models
export AI_PROJECT_MODEL="openai/gpt-4o-mini"  # optional
```

```sh
ollama pull qwen2.5-coder:7b
ollama serve  # if Ollama is not already running
export AI_PROJECT_MODEL="qwen2.5-coder:7b"  # optional
```

Ollama must be installed separately. Set `OLLAMA_BASE_URL` to override its
default `http://localhost:11434`; it must point to a trusted Ollama server.
Provider requests may incur charges and send the description to the provider.
Never put passwords or secrets in a project description.

## Command line

```sh
python -m project_tree "A Python weather CLI with tests" --provider openai --output projects/weather
python -m project_tree "A Rust HTTP API" --provider github --output projects/rust-api
python -m project_tree "A JavaScript todo app" --provider ollama --output projects/todo
```

`--output` must name a directory that does not exist. The tool creates it and
prints the resulting file tree. Pass `--model` to override `AI_PROJECT_MODEL`.
It does not execute generated code or overwrite an existing project.

## Local web interface

```sh
python -m project_tree.web --provider openai --output-root projects
```

Open <http://127.0.0.1:8000>. Select a provider and enter a project name and
description. The server reads credentials from its environment, not the web
form, and only listens on localhost. Files are created under the output root.
Use `--port` to choose another port. This is a local development tool, not a
multi-user or internet-facing service.

## GitHub Actions

In the repository's **Actions** tab, select **Generate project**, choose **Run
workflow**, and enter a name, description, and provider. Download the
`generated-project` artifact from the completed run. The workflow does not
commit generated files. For OpenAI, add an `OPENAI_API_KEY` repository Actions
secret. For GitHub Models, the workflow uses its GitHub token with `models: read`
permission; GitHub Models must be available to the repository. Ollama is
available through the local CLI and web interface, not the hosted workflow.
Do not include secrets in workflow inputs, which can be visible in run history.

## Safety and limitations

The generator rejects absolute paths, traversal, `.git` paths, duplicates and
conflicting file/directory paths. It refuses to overwrite a project directory.
Generation can fail if a model returns invalid JSON or exceeds the size limits;
partial files may remain if writing fails. Only use generated files after
reviewing them. Never expose the local web server to untrusted users.

Run the offline tests with `python -m unittest discover -s tests`.
