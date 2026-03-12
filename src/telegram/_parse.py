"""
Shared argument parsing for Telegram handlers.

Telegram sends command args as a flat string; we parse keyword=value pairs.
Usage:
  args = parse_args(context.args)
  domain = args.get("_0")     # first positional
  page   = args.int("page", 1)
"""
from __future__ import annotations
import re
from typing import Optional


class ParsedArgs:
    def __init__(self, raw: list[str]):
        self._pos: list[str] = []
        self._kw:  dict[str, str] = {}
        for token in raw:
            m = re.match(r'^(\w+)=(.*)$', token)
            if m:
                self._kw[m.group(1)] = m.group(2).strip('"\'')
            else:
                self._pos.append(token)

    def get(self, key: str, default: str | None = None) -> str | None:
        """Get keyword arg, or positional by _0, _1, …"""
        if key.startswith("_"):
            idx = int(key[1:])
            return self._pos[idx] if idx < len(self._pos) else default
        return self._kw.get(key, default)

    def int(self, key: str, default: int = 0) -> int:
        v = self.get(key)
        try:
            return int(v) if v is not None else default
        except (ValueError, TypeError):
            return default

    def float_(self, key: str, default: float = 0.0) -> float:
        v = self.get(key)
        try:
            return float(v) if v is not None else default
        except (ValueError, TypeError):
            return default

    def bool_(self, key: str, default: bool = True) -> bool:
        v = self.get(key)
        if v is None:
            return default
        return v.lower() not in ("off", "false", "0", "no")

    def rest(self, start: int = 0) -> str:
        """Join remaining positional args into a string."""
        return " ".join(self._pos[start:])


def parse_args(args: list[str] | None) -> ParsedArgs:
    return ParsedArgs(args or [])
