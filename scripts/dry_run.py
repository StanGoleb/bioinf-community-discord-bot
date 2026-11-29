"""Print the cohort plan and the channel migration plan, then exit. Never executes anything.

    ENV=test python -m scripts.dry_run bots/bdellovibrio
"""

import sys
from pathlib import Path

from common.bot import BaseBot


class DryRun(BaseBot):
    async def on_ready(self):
        try:
            cog = self.get_cog("Roczniki")
            print(f"== guild: {self.guild} (env={self.config['env']}, rok akademicki {cog.acad()})")
            plans = [("plan roczników", await cog.build_plan()),
                     ("migracja kanałów (bot wykona ją dopiero po planie roczników)", cog.channel_plan(check_members=False))]
            for title, actions in plans:
                print(f"\n== {title}: {len(actions)} kroków")
                for i, a in enumerate(actions, 1):
                    print(f"{i:3}. {a.text}")
        finally:
            await self.close()


if __name__ == "__main__":
    DryRun(Path(sys.argv[1])).run_bot()
