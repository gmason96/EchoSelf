"""Dump the live OpenAPI schema for client generation (packages/api)."""

import json
import sys
from pathlib import Path

from continuity.api.app import create_app

OUT = Path(__file__).resolve().parents[2] / "packages/api/openapi.json"


def main() -> int:
    schema = create_app().openapi()
    content = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != content:
            print("openapi.json drift — regenerate: python scripts/dump_openapi.py")
            return 1
        print("openapi schema: in sync")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(content)
    print(f"wrote {OUT} ({len(schema.get('paths', {}))} paths)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
