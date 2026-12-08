#!/usr/bin/env python3
"""Push the 50/200 SMA Cross Study to a new PUBLIC GitHub repo "sma-cross-study".

Usage (GITHUB_TOKEN = classic token with "repo" scope, set in the environment):
    cd /workspace/sma-cross-app
    .venv/bin/python deploy_github.py

- Gets the username via GET /user.
- Creates the public repo if it does not exist (POST /user/repos).
- Pushes local branch main over HTTPS. The token is passed only as a one-off
  Authorization header to that single git command: it is not written to git
  config, the remote URL, or disk, and it is never printed (scrubbed from errors).
- Prints the repo URL and the pre-filled Streamlit Community Cloud deploy link.

It does not deploy on Streamlit.
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

REPO_NAME = "sma-cross-study"
BRANCH = "main"
MAIN_MODULE = "app.py"
API = "https://api.github.com"


def scrub(text: str, token: str) -> str:
    if token:
        text = text.replace(token, "***")
        b64 = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        text = text.replace(b64, "***")
    return text


def gh(method: str, path: str, token: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "sma-cross-study-deploy")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"message": raw[:300]}


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN is not set. Export the GitHub token as GITHUB_TOKEN and rerun.")
        return 2

    status, me = gh("GET", "/user", token)
    if status != 200 or not me.get("login"):
        print(f"Could not read the GitHub user (HTTP {status}): {scrub(str(me.get('message')), token)}")
        return 2
    user = me["login"]
    full = f"{user}/{REPO_NAME}"
    print(f"GitHub user: {user}")

    status, repo = gh("GET", f"/repos/{full}", token)
    if status == 200:
        print(f"Repo already exists: {repo.get('html_url')} (private={repo.get('private')})")
        if repo.get("private"):
            print("Warning: the repo is private. Streamlit Community Cloud can use private repos only if the "
                  "Streamlit GitHub app has access; Joseph wanted it public.")
    elif status == 404:
        status, repo = gh("POST", "/user/repos", token, {
            "name": REPO_NAME,
            "private": False,
            "auto_init": False,
            "description": "50/200 SMA Cross Study - personal research tool (Streamlit)",
        })
        if status != 201:
            print(f"Could not create the repo (HTTP {status}): {scrub(str(repo.get('message')), token)}")
            return 1
        print(f"Created public repo: {repo.get('html_url')}")
    else:
        print(f"Unexpected response checking the repo (HTTP {status}): {scrub(str(repo.get('message')), token)}")
        return 1

    here = os.path.dirname(os.path.abspath(__file__))
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    push = subprocess.run(
        ["git", "-c", "credential.helper=", "-c", f"http.extraheader=AUTHORIZATION: basic {basic}",
         "push", f"https://github.com/{full}.git", f"{BRANCH}:{BRANCH}"],
        cwd=here, env=env, capture_output=True, text=True, timeout=180,
    )
    out = scrub((push.stdout or "") + (push.stderr or ""), token).strip()
    if push.returncode != 0:
        print(f"git push failed (exit {push.returncode}):\n{out}")
        return 1
    print("Pushed branch main." + (f"\n{out}" if out else ""))

    status, ref = gh("GET", f"/repos/{full}/branches/{BRANCH}", token)
    status2, repo2 = gh("GET", f"/repos/{full}", token)
    files_status, files = gh("GET", f"/repos/{full}/contents/?ref={BRANCH}", token)
    names = [f.get("name") for f in files] if files_status == 200 and isinstance(files, list) else []
    print(f"API check: branch {BRANCH} {'found' if status == 200 else 'NOT found'} "
          f"(sha {str(ref.get('commit', {}).get('sha', ''))[:7]}), "
          f"visibility={'private' if repo2.get('private') else 'public'}, files={names}")

    q = urllib.parse.urlencode({
        "repository": full, "branch": BRANCH, "mainModule": MAIN_MODULE, "subdomain": REPO_NAME,
    })
    print()
    print(f"Repo URL:      https://github.com/{full}")
    print(f"Deploy link:   https://share.streamlit.io/deploy?{q}")
    print(f"Wanted app URL if the subdomain is free: https://{REPO_NAME}.streamlit.app")
    return 0


if __name__ == "__main__":
    sys.exit(main())
