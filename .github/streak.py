"""Keep the contribution streak going.

Looks at the last few days of the contribution calendar. A day with nothing on it
gets one empty commit dated that day, which is all the streak needs. Days with real
work are left alone, and gaps older than DAYS_BACK are never touched.

Run by .github/workflows/streak.yml. To try it without committing:
  LOGIN=<user> DRY_RUN=true python3 .github/streak.py
"""

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

LOGIN = os.environ["LOGIN"]
DRY_RUN = os.environ.get("DRY_RUN") == "true"
DAYS_BACK = int(os.environ.get("DAYS_BACK", "3"))
# The day boundary that counts. A fixed offset, so the job needs no time zone database.
OFFSET = os.environ.get("UTC_OFFSET", "+01:00")
LOCAL = datetime.strptime(OFFSET, "%z").tzinfo
EVENING = 21  # from this hour on, today is checked too
MESSAGE = "Keep the streak going"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def run(*args, env=None):
    return subprocess.run(args, check=True, capture_output=True, text=True, env=env).stdout


now = datetime.now(LOCAL)
days = [(now - timedelta(days=n)).date() for n in range(DAYS_BACK, 0, -1)]
if now.hour >= EVENING:
    days.append(now.date())

utc = datetime.now(timezone.utc)
since = (utc - timedelta(days=DAYS_BACK + 2)).strftime("%Y-%m-%dT00:00:00Z")
data = json.loads(run(
    "gh", "api", "graphql",
    "-f", f"query={QUERY}",
    "-f", f"login={LOGIN}",
    "-f", f"from={since}",
    "-f", f"to={utc.strftime('%Y-%m-%dT%H:%M:%SZ')}",
))
weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
counts = {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}

# Days this script already filled: GitHub can take a while to count a new commit.
filled_before = set(run(
    "git", "log", f"--since={since}", "--date=format:%Y-%m-%d", "--format=%ad %s",
).splitlines())

made = []
for day in days:
    key = day.isoformat()
    count = counts.get(key)
    if count is None:
        print(f"{key}: not on the calendar yet, left alone")
    elif count > 0:
        print(f"{key}: {count} contribution{'s' if count > 1 else ''}, nothing to do")
    elif f"{key} {MESSAGE}" in filled_before:
        print(f"{key}: already filled, GitHub has not counted it yet")
    elif DRY_RUN:
        print(f"{key}: empty, would fill it (dry run)")
    else:
        stamp = f"{key}T12:00:00{OFFSET}"
        env = {**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        run("git", "commit", "--allow-empty", "--quiet", "-m", MESSAGE, env=env)
        made.append(key)
        print(f"{key}: empty, filled")

if made:
    run("git", "push", "--quiet")
    print(f"Pushed {len(made)} commit(s): {', '.join(made)}")
