"""Open, update or close the pipeline-alert issue (GitHub notifies the repo owner).

  python scripts/alert.py fail "<what broke>"   open an issue, or comment on the open one
  python scripts/alert.py ok                     close the open alert issue, if any

Uses the gh CLI with GH_TOKEN (the workflow's GITHUB_TOKEN). Never fails the job itself.
"""
import json
import os
import subprocess
import sys

OWNER = "mfheimbach"
LABEL = "pipeline-alert"
RUN = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def open_issue():
    r = gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number", "--limit", "1")
    items = json.loads(r.stdout or "[]")
    return items[0]["number"] if items else None


mode = sys.argv[1] if len(sys.argv) > 1 else "fail"
msg = sys.argv[2] if len(sys.argv) > 2 else "unknown error"
try:
    gh("label", "create", LABEL, "--color", "B60205", "--description", "Tracker or ban-list pipeline broken")
    num = open_issue()
    if mode == "fail":
        body = (f"@{OWNER} {msg}\n\nRun: {RUN}\n\n"
                "New cards are decided on their day-21 data; a few missed days are tolerated, "
                "but cards in their first week lose their week-1 data while this is broken.")
        if num:
            gh("issue", "comment", str(num), "--body", body)
        else:
            gh("issue", "create", "--title", "Pipeline broken: " + msg[:80], "--label", LABEL, "--body", body)
    elif num:
        gh("issue", "comment", str(num), "--body", f"Recovered: {RUN}")
        gh("issue", "close", str(num))
except Exception as e:  # alerting must never break the run
    print("alert failed:", e)
