"""Create a GitHub repository and push generated content."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

from github import Auth, Github

from wptom.config import get_settings

logger = logging.getLogger(__name__)


def create_repo(name: str, *, private: bool = False, description: str = "", github_token: str = "") -> str:
    """Create a new GitHub repository and return its clone URL.

    Parameters
    ----------
    name:
        Repository name (e.g. ``my-doc``).
    private:
        Whether the repo should be private.
    description:
        Short repo description.
    github_token:
        Optional token; falls back to settings.github_token.

    Returns
    -------
    str
        The HTTPS clone URL of the new repository.
    """
    token = github_token or get_settings().github_token
    if not token:
        raise ValueError("GITHUB_TOKEN is required to create a repository")

    gh = Github(auth=Auth.Token(token))
    user = gh.get_user()
    logger.info("Creating repository '%s' for user '%s' (private=%s)", name, user.login, private)
    repo = user.create_repo(
        name=name,
        private=private,
        description=description,
        auto_init=False,
    )
    logger.info("Repository created: %s", repo.html_url)
    return repo.clone_url


def push_directory(clone_url: str, local_dir: Path, *, branch: str = "main", github_token: str = "") -> str:
    """Initialise a git repo in *local_dir*, commit everything and push.

    Returns
    -------
    str
        The HTTPS URL (html_url) of the pushed repository.
    """
    token = github_token or get_settings().github_token
    # Inject token into clone URL for authentication
    # https://<token>@github.com/user/repo.git
    authenticated_url = clone_url.replace(
        "https://", f"https://x-access-token:{token}@"
    )

    cmds: list[list[str]] = [
        ["git", "init", "-b", branch],
        ["git", "add", "."],
        ["git", "commit", "-m", "docs: initial import via wptom"],
        ["git", "remote", "add", "origin", authenticated_url],
        ["git", "push", "-u", "origin", branch],
    ]

    for cmd in cmds:
        # Avoid logging the authenticated URL
        display_cmd = [c if token not in c else clone_url for c in cmd]
        logger.info("Running: %s", " ".join(display_cmd))
        result = subprocess.run(
            cmd,
            cwd=local_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            logger.error("Command failed: %s\nstderr: %s", display_cmd, result.stderr)
            raise RuntimeError(f"git command failed: {' '.join(display_cmd)}\n{result.stderr}")

    # Return the browsable URL
    html_url = clone_url.replace(".git", "")
    logger.info("Pushed to %s", html_url)
    return html_url
