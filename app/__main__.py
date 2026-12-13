"""Команды запуска учебного калькулятора."""

import argparse
import json
import sys
from pathlib import Path

from .optimization import METHODS
from .server import serve
from .service import solve


def main() -> int:
    parser = argparse.ArgumentParser(description="Калькулятор размера заказа и страхового запаса.")
    commands = parser.add_subparsers(dest="command", required=True)
    calculation = commands.add_parser("solve", help="Рассчитать по входному JSON.")
    calculation.add_argument("input", type=Path)
    calculation.add_argument("--method", choices=("compare", *METHODS), default="compare")
    calculation.add_argument("--output", type=Path)
    web = commands.add_parser("web", help="Открыть локальный HTTP-сервер.")
    web.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "web":
            serve(args.port)
            return 0
        parameters = json.loads(args.input.read_text(encoding="utf-8"))
        result = solve(parameters, args.method)
        payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output is None:
            print(payload, end="")
        else:
            args.output.write_text(payload, encoding="utf-8")
    except (OSError, ValueError, RuntimeError, OverflowError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
