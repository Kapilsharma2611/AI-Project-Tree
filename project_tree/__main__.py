import argparse
import sys

from .core import PROVIDERS, ProjectError, create_project, generate


def main():
    parser = argparse.ArgumentParser(description="Generate an AI project and its files.")
    parser.add_argument("description", help="Describe the project to generate")
    parser.add_argument("--provider", choices=PROVIDERS, default="openai")
    parser.add_argument("--model", help="Override the provider's default model")
    parser.add_argument("--output", required=True, help="New project directory")
    args = parser.parse_args()
    try:
        files = generate(args.description, args.provider, args.model)
        print(create_project(files, args.output))
    except ProjectError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
