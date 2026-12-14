"""Open, update or close the pipeline-alert issue (GitHub notifies the repo owner).

  python scripts/alert.py fail "<what broke>"   open an issue, or comment on the open one
  python scripts/alert.py ok                     close the open alert issue, if any

Uses the GitHub REST API through `gh api` (GH_TOKEN = the workflow's GITHUB_TOKEN).
Prints problems but never fails the job itself.
"""
import json
import os
import subprocess
import sys

OWNER = "mfheimbach"
LABEL = "pipeline-alert"
REPO = os.environ.get("GITHUB_REPOSITORY") or "mfheimbach/bulk-rare-commander"
RUN = f"https://github.com/{REPO}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"


def api(path, *fields, method=None):
    cmd = ["gh", "api", f"repos/{REPO}/{path}"]
    if method:
        cmd += ["-X", method]
    for f in fields:
        cmd += ["-f", f]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 and "already_exists" not in r.stdout + r.stderr:
        print(f"gh api {path} failed: {(r.stderr or r.stdout).strip()[:300]}")
    try:
        return json.loads(r.stdout) if r.stdout.strip() else None
    except json.JSONDecodeError:
        return None


mode = sys.argv[1] if len(sys.argv) > 1 else "fail"
msg = sys.argv[2] if len(sys.argv) > 2 else "unknown error"
try:
    api("labels", f"name={LABEL}", "color=B60205", "description=Tracker or ban-list pipeline broken")
    open_issues = api(f"issues?labels={LABEL}&state=open&per_page=1") or []
    num = open_issues[0]["number"] if open_issues else None
    if mode == "fail":
        body = (f"@{OWNER} {msg}\n\nRun: {RUN}\n\n"
                "New cards are decided on their day-21 data; a few missed days are tolerated, "
                "but cards in their first week lose their week-1 data while this is broken.")
        if num:
            api(f"issues/{num}/comments", f"body={body}")
        else:
            created = api("issues", "title=Pipeline broken: " + msg[:80], f"body={body}", f"labels[]={LABEL}")
            print("opened issue", created and created.get("html_url"))
    elif mode == "info":  # format news (e.g. Commander unbans): its own issue, never auto-closed
        api("labels", "name=legality-change", "color=0E8A16", "description=Commander ban list changed")
        created = api("issues", "title=" + msg[:90], f"body=@{OWNER} {msg}\n\nRun: {RUN}\n\n"
                      "Unbanned cards are tracked like new releases: pending (banned) until their day-21 decision.",
                      "labels[]=legality-change")
        print("opened info issue", created and created.get("html_url"))
    elif num:
        api(f"issues/{num}/comments", f"body=Recovered: {RUN}")
        api(f"issues/{num}", "state=closed", method="PATCH")
        print("closed issue", num)
except Exception as e:  # alerting must never break the run
    print("alert failed:", e)
