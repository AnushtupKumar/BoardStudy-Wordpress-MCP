#!/usr/bin/env python3
"""
BoardStudy Master CLI Router (MCP-first, zero-.env required inside Antigravity).

Subcommands live in modular routers:
- scripts/cli_content.py : process, extract, preview, banner, template, formulas, build, audit, audit-site, comments-triage, pipeline, batch, sync
- scripts/cli_media.py   : media, upload, product
- scripts/cli_db.py      : db, vault, fetch, queue, verify-links, aistudio
- scripts/cli_ops.py     : doctor, prioritize, playbook, ops, suggest
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.cli_content import register_content_commands
from scripts.cli_db import register_db_commands
from scripts.cli_media import register_media_commands
from scripts.cli_ops import register_ops_commands


def main():
    parser = argparse.ArgumentParser(
        description="BoardStudy Master CLI Tool (boardstudy.in)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    register_content_commands(subparsers)
    register_media_commands(subparsers)
    register_db_commands(subparsers)
    register_ops_commands(subparsers)

    parsed = parser.parse_args()
    parsed.func(parsed)


if __name__ == "__main__":
    main()
