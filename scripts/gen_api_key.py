#!/usr/bin/env python3
"""
Generate a UUID v4 API key and write it to .env.

Usage:
    python scripts/gen_api_key.py
    python scripts/gen_api_key.py --force   # overwrite existing key
"""
from __future__ import annotations

import argparse
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a UUID API key into .env")
    parser.add_argument("--force", action="store_true", help="Overwrite existing SERVICE_API_KEY")
    args = parser.parse_args()

    # Create .env from example if it doesn't exist
    if not ENV_FILE.exists():
        if ENV_EXAMPLE.exists():
            ENV_FILE.write_text(ENV_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"Created {ENV_FILE} from .env.example")
        else:
            ENV_FILE.write_text("", encoding="utf-8")
            print(f"Created empty {ENV_FILE}")

    content = ENV_FILE.read_text(encoding="utf-8")

    existing = re.search(r"^SERVICE_API_KEY=(.+)$", content, re.MULTILINE)
    if existing and existing.group(1).strip() and not args.force:
        print(f"SERVICE_API_KEY already set. Use --force to regenerate.")
        print(f"Current key: {existing.group(1).strip()}")
        return

    new_key = str(uuid.uuid4())

    if existing:
        content = re.sub(
            r"^SERVICE_API_KEY=.*$",
            f"SERVICE_API_KEY={new_key}",
            content,
            flags=re.MULTILINE,
        )
    else:
        content += f"\nSERVICE_API_KEY={new_key}\n"

    ENV_FILE.write_text(content, encoding="utf-8")
    print(f"SERVICE_API_KEY written to {ENV_FILE}")
    print(f"Key: {new_key}")
    print()
    print("Keep this key secret — it is the only authentication credential for the service.")


if __name__ == "__main__":
    main()
