"""Short-lived parser process. Input/output are private pipes, never log content."""

import json
import sys

from app.rag.documents import MAX_BYTES, extract


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        blocks = extract(sys.argv[1], raw)
        sys.stdout.buffer.write(json.dumps(blocks, ensure_ascii=False).encode("utf-8"))
    except Exception:
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
