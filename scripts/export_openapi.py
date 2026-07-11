"""Dump the OpenAPI schema to stdout (used by the frontend type-gen and CI drift test)."""

import json

from app.main import app

if __name__ == "__main__":
    print(json.dumps(app.openapi(), indent=2, ensure_ascii=False))
