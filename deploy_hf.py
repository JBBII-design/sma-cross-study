#!/usr/bin/env python3
"""Deploy the 50/200 SMA Cross Study to a public Hugging Face Docker Space.

Usage (once HF_TOKEN, a Write token, is set in the environment):
    cd /workspace/sma-cross-app
    .venv/bin/python deploy_hf.py

Creates <username>/sma-cross-study (public, Docker SDK) if needed, uploads this
folder, waits for the Space to run, and prints the two URLs. The token is never printed.
"""
import os
import sys
import time

from huggingface_hub import HfApi
from huggingface_hub.errors import HfHubHTTPError

SPACE_NAME = "sma-cross-study"
TIMEOUT_S = 10 * 60
POLL_S = 15

# Never upload local environments, git history, caches, or the helper scripts.
IGNORE = [
    ".venv/**", "venv/**", ".git/**", "**/__pycache__/**", "*.pyc",
    "deploy_hf.py", "test_live.py",
]

ERROR_STAGES = {"BUILD_ERROR", "RUNTIME_ERROR", "CONFIG_ERROR", "NO_APP_FILE"}
STOPPED_STAGES = {"PAUSED", "STOPPED"}


def redact(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text


def fallback_direct_url(repo_id: str) -> str:
    # HF's direct URL is https://<owner>-<space>.hf.space, lowercased; dots become hyphens.
    sub = repo_id.replace("/", "-").lower().replace(".", "-").replace("_", "-")
    return f"https://{sub}.hf.space"


def print_logs(api: HfApi, repo_id: str, token: str, build: bool) -> None:
    label = "build" if build else "run"
    print(f"\n----- {label} logs -----")
    try:
        lines = list(api.fetch_space_logs(repo_id, build=build, follow=False, token=token))
        for line in lines[-80:]:
            print(redact(str(line).rstrip("\n"), token))
        if not lines:
            print("(no log lines returned)")
    except Exception as e:  # noqa: BLE001
        print(f"(could not fetch {label} logs: {redact(str(e), token)})")
    print(f"----- end {label} logs -----\n")


def main() -> int:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        print("HF_TOKEN is not set. Export a Hugging Face Write token as HF_TOKEN and rerun.")
        return 2

    api = HfApi(token=token)
    try:
        me = api.whoami(token=token)
    except Exception as e:  # noqa: BLE001
        print(f"Could not verify the token with whoami: {redact(str(e), token)}")
        return 2
    username = me.get("name")
    if not username:
        print("whoami did not return a username.")
        return 2
    repo_id = f"{username}/{SPACE_NAME}"
    print(f"Hugging Face user: {username}")

    try:
        api.create_repo(
            repo_id,
            repo_type="space",
            space_sdk="docker",
            private=False,
            exist_ok=True,
            token=token,
        )
        print(f"Space ready: https://huggingface.co/spaces/{repo_id}")
    except HfHubHTTPError as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        print(f"Could not create the Space (HTTP {status}): {redact(str(e), token)}")
        if status in (402, 403):
            print(
                "Note: Hugging Face's docs say creating a Docker Space (compute) needs a paid plan "
                "(PRO for personal accounts). Check the account's plan if this is a billing/permission error."
            )
        return 1

    folder = os.path.dirname(os.path.abspath(__file__))
    try:
        commit = api.upload_folder(
            repo_id=repo_id,
            folder_path=folder,
            repo_type="space",
            ignore_patterns=IGNORE,
            commit_message="Deploy 50/200 SMA Cross Study",
            token=token,
        )
        print(f"Uploaded files. Commit: {getattr(commit, 'oid', commit)}")
    except Exception as e:  # noqa: BLE001
        print(f"Upload failed: {redact(str(e), token)}")
        return 1

    deadline = time.time() + TIMEOUT_S
    last_stage = None
    while time.time() < deadline:
        try:
            rt = api.get_space_runtime(repo_id, token=token)
            stage = str(rt.stage)
        except Exception as e:  # noqa: BLE001
            stage = f"unknown ({redact(str(e), token)})"
        if stage != last_stage:
            print(f"[{time.strftime('%H:%M:%S')}] Space stage: {stage}")
            last_stage = stage

        if stage == "RUNNING":
            host = None
            try:
                info = api.space_info(repo_id, token=token)
                host = getattr(info, "host", None)
                if not host and getattr(info, "subdomain", None):
                    host = f"https://{info.subdomain}.hf.space"
            except Exception:  # noqa: BLE001
                pass
            direct = host or fallback_direct_url(repo_id)
            print("\nSpace is RUNNING.")
            print(f"Space page:  https://huggingface.co/spaces/{repo_id}")
            print(f"Direct URL:  {direct}")
            return 0

        if stage in ERROR_STAGES:
            print(f"\nSpace failed with stage {stage}.")
            print_logs(api, repo_id, token, build=(stage in {"BUILD_ERROR", "CONFIG_ERROR"}))
            if stage == "RUNTIME_ERROR":
                print_logs(api, repo_id, token, build=True)
            return 1

        if stage in STOPPED_STAGES:
            print(f"\nSpace is {stage}. It must be restarted by its owner (Space settings) before it can run.")
            return 1

        time.sleep(POLL_S)

    print(f"\nTimed out after {TIMEOUT_S // 60} minutes waiting for RUNNING. Last stage: {last_stage}")
    print_logs(api, repo_id, token, build=True)
    print_logs(api, repo_id, token, build=False)
    print(f"Space page:  https://huggingface.co/spaces/{repo_id}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
