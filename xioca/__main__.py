# 📦 Xioca UserBot
# 👤 Copyright (C) 2025-2025 shashachkaaa
#
# ⚖️ Licensed under GNU AGPL v3.0
# 🌐 Source: https://github.com/shashachkaaa/xioca
# 📝 Docs:   https://www.gnu.org/licenses/agpl-3.0.html

import argparse
import asyncio
import os
import sys

if sys.version_info < (3, 8, 0):
    print("Требуется Python 3.8 или выше")
    sys.exit(1)


def parse_arguments():
    parser = argparse.ArgumentParser(
        prog="xioca", description="Телеграм юзербот разработанный shashachkaaa",
        epilog="Канал: @XiocaINFO", add_help=False
    )
    parser.add_argument("--help", "-h", action="help",
                        help="Показать это сообщение")
    parser.add_argument("--log-level", "-lvl", dest="logLevel", default="INFO",
                        help="Установить уровень логирования. Доступно: NOTSET, DEBUG, INFO, WARNING, ERROR, CRITICAL или число от 0 до 50")

    return parser.parse_args()

async def run_manager(level):
    from .supervisor import Supervisor

    await Supervisor().run(level)


if __name__ == "__main__":
    level = parse_arguments().logLevel
    if os.name == "posix" and not os.getenv("XIOCA_MANAGER_SOCKET"):
        asyncio.run(run_manager(level))
    else:
        from . import main, logger

        logger.setup_logger(level)
        asyncio.run(main.main())
