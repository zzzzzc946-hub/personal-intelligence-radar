from __future__ import annotations

import json
from pathlib import Path

from pir.core.settings import Settings
from pir.main import create_app


OUTPUT_PATH = Path(__file__).resolve().parents[1] / "openapi.json"


def main() -> None:
    schema = create_app(Settings(_env_file=None)).openapi()
    OUTPUT_PATH.write_text(
        json.dumps(schema, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
