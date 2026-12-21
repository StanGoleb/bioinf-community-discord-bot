"""Print the board setup plan and an example board change (current board minus its first member). Never executes.

    ENV=test python -m scripts.dry_run_zarzad bots/bdellovibrio
"""

import sys
from pathlib import Path

from common.bot import BaseBot


class DryRun(BaseBot):
    async def on_ready(self):
        try:
            cog = self.get_cog("Zarzad")
            role = cog.role("role")
            board = sorted(role.members, key=lambda m: m.display_name.lower()) if role else []
            print(f"== guild: {self.guild} (env={self.config['env']})")
            print("zarząd teraz:", [m.display_name for m in board], "kanał:", cog.channel(), "archiwum:", cog.archive())
            print("\n== zarzad plan:")
            for i, a in enumerate(cog.setup_actions(), 1):
                print(f"{i:3}. {a.text}")
            print("\n== przykład: zarzad zmiana bez pierwszej osoby:")
            for i, a in enumerate(cog.change_plan(board[1:]), 1):
                print(f"{i:3}. {a.text}")
        finally:
            await self.close()


if __name__ == "__main__":
    DryRun(Path(sys.argv[1])).run_bot()
