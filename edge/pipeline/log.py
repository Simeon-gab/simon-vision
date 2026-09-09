"""
Structured logging for the edge box. One line per event on stdout, which
systemd/journald captures.

  SIMON_LOG=text (default)  [tag] message (key=value ...)     for humans
  SIMON_LOG=json            {"ts":..,"level":..,"tag":..,"msg":..,...}

bind(camera=...) attaches context to every subsequent line in the process,
so multi-camera logs stay attributable when journald interleaves them.
Never logs secrets: callers pass fields, and nothing here reads the env.
"""

import json
import os
import sys
import time

_CONTEXT: dict = {}


def json_mode() -> bool:
    return os.environ.get("SIMON_LOG", "text").lower() == "json"


def bind(**fields) -> None:
    _CONTEXT.update({k: v for k, v in fields.items() if v is not None})


def format_line(level: str, tag: str, msg: str, fields: dict, as_json: bool,
                ts: float | None = None) -> str:
    ts = time.time() if ts is None else ts
    merged = {**_CONTEXT, **fields}
    if as_json:
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts)) + "Z",
               "level": level, "tag": tag, "msg": msg, **merged}
        return json.dumps(rec, default=str, separators=(",", ":"))
    extra = " ".join(f"{k}={v}" for k, v in merged.items())
    line = f"[{tag}] {msg}"
    if level != "info":
        line = f"[{tag}] {level.upper()}: {msg}"
    return line + (f" ({extra})" if extra else "")


def _emit(level: str, tag: str, msg: str, fields: dict) -> None:
    sys.stdout.write(format_line(level, tag, msg, fields, json_mode()) + "\n")
    sys.stdout.flush()


def info(tag: str, msg: str, **fields) -> None:
    _emit("info", tag, msg, fields)


def warn(tag: str, msg: str, **fields) -> None:
    _emit("warn", tag, msg, fields)


def error(tag: str, msg: str, **fields) -> None:
    _emit("error", tag, msg, fields)
