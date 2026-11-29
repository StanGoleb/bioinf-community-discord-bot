from pathlib import Path

from common.bot import BaseBot

if __name__ == "__main__":
    BaseBot(Path(__file__).parent).run_bot()
