#!/usr/bin/env python3
"""Add an entry to the deployment table in VM-RULES.md."""
import argparse
from pathlib import Path
import re
import tempfile

HEADING = "## 部署與回復紀錄"
HEADER = "| 日期 | 項目 | 備份 | 回復映像標籤 | 驗證摘要 |"
SEPARATOR = "|---|---|---|---|---|"


def insert_record(document, row):
    lines = document.splitlines(keepends=True)
    headings = [index for index, line in enumerate(lines) if line.rstrip() == HEADING]
    if len(headings) != 1:
        raise ValueError("Expected exactly one deployment records section.")
    index = headings[0] + 1
    while index < len(lines) and not lines[index].strip():
        index += 1
    if [line.rstrip() for line in lines[index:index + 2]] != [HEADER, SEPARATOR]:
        raise ValueError("Deployment records table heading does not match.")
    if "\n" in row or "\r" in row or not row.startswith("| ") or not row.endswith(" |"):
        raise ValueError("Expected one complete Markdown table row.")
    if len(re.split(r"(?<!\\)\|", row)) != 7:
        raise ValueError("Deployment records require five columns.")
    if any(line.rstrip() == row for line in lines):
        raise ValueError("The deployment record already exists.")
    lines.insert(index + 2, row + "\n")
    return "".join(lines)


def write_document(path, document):
    mode = path.stat().st_mode & 0o777
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        replacement = Path(temporary.name)
        try:
            temporary.write(document)
            temporary.flush()
            replacement.chmod(mode)
            replacement.replace(path)
        finally:
            replacement.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("row", help="One Markdown row for the deployment records table.")
    args = parser.parse_args()
    try:
        document = insert_record(args.path.read_text(encoding="utf-8"), args.row)
    except ValueError as error:
        parser.error(str(error))
    write_document(args.path, document)


if __name__ == "__main__":
    main()
