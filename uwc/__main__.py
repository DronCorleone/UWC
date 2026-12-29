import argparse
import json
import sys
import time

from . import __version__
from .hub import scan
from .model import STATES


def main():
    parser = argparse.ArgumentParser(description="Universal Wireless Controller")
    parser.add_argument("--version", action="version", version=f"UWC {__version__}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="Статус устройств в JSON")
    mode.add_argument("--list", action="store_true", help="Статус в терминале")
    mode.add_argument("--tray", action="store_true", help="Запустить свёрнутым")
    parser.add_argument("--watch", type=int, metavar="SECONDS",
                        help="Повторять опрос в терминале, минимум 3 секунды")
    args = parser.parse_args()
    if args.watch is not None and (args.watch < 3 or args.tray):
        parser.error("--watch требует интервал от 3 с и несовместим с --tray")
    if not (args.json or args.list or args.watch):
        from .gui import run
        return run(args.tray)
    while True:
        devices, warnings = scan()
        if args.json:
            print(json.dumps({"devices": [d.public() for d in devices], "warnings": warnings},
                             ensure_ascii=False), flush=True)
        else:
            print(time.strftime("%H:%M:%S"), "· UWC")
            for d in devices:
                print("  |  ".join(filter(None, (d.name, d.source, STATES[d.state],
                                                d.details, d.note))))
            for warning in warnings:
                print(warning, file=sys.stderr)
            if not devices:
                print("Поддерживаемые устройства не найдены")
            sys.stdout.flush()
        if not args.watch:
            return 0
        time.sleep(args.watch)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
