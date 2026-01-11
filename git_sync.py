"""Git synchronization functionality."""

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class GitResult:
    """Result of a git operation."""
    success: bool
    message: str
    changed_files: list[str] = None

    def __post_init__(self):
        if self.changed_files is None:
            self.changed_files = []


class GitSync:
    """Handles git repository synchronization."""

    def __init__(self, repo_path: str, remote: str = "origin", branch: str = "main"):
        self.repo_path = Path(repo_path)
        self.remote = remote
        self.branch = branch

        if not self.repo_path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")

        if not (self.repo_path / ".git").exists():
            raise ValueError(f"Not a git repository: {repo_path}")

    def _run_git(self, *args: str, capture_output: bool = True) -> subprocess.CompletedProcess:
        """Run a git command in the repository."""
        cmd = ["git", "-C", str(self.repo_path)] + list(args)
        logger.debug(f"Running: {' '.join(cmd)}")
        return subprocess.run(
            cmd,
            capture_output=capture_output,
            text=True,
            timeout=60,
        )

    def get_status(self) -> GitResult:
        """Get the current git status."""
        try:
            # Get current branch
            branch_result = self._run_git("branch", "--show-current")
            current_branch = branch_result.stdout.strip() if branch_result.returncode == 0 else "unknown"

            # Get status
            status_result = self._run_git("status", "--porcelain")

            # Get latest commit
            log_result = self._run_git("log", "-1", "--oneline")
            latest_commit = log_result.stdout.strip() if log_result.returncode == 0 else "unknown"

            # Check if behind remote
            self._run_git("fetch", self.remote, self.branch)
            behind_result = self._run_git(
                "rev-list", "--count", f"HEAD..{self.remote}/{self.branch}"
            )
            behind_count = behind_result.stdout.strip() if behind_result.returncode == 0 else "?"

            message = (
                f"Branch: {current_branch}\n"
                f"Latest: {latest_commit}\n"
                f"Behind remote: {behind_count} commit(s)\n"
            )

            if status_result.stdout.strip():
                message += f"Local changes:\n{status_result.stdout}"
            else:
                message += "Working directory clean"

            return GitResult(success=True, message=message)

        except subprocess.TimeoutExpired:
            return GitResult(success=False, message="Git command timed out")
        except Exception as e:
            logger.exception("Error getting git status")
            return GitResult(success=False, message=f"Error: {str(e)}")

    def fetch(self) -> GitResult:
        """Fetch from remote."""
        try:
            result = self._run_git("fetch", self.remote, self.branch)
            if result.returncode == 0:
                return GitResult(success=True, message="Fetch successful")
            else:
                return GitResult(success=False, message=f"Fetch failed: {result.stderr}")
        except subprocess.TimeoutExpired:
            return GitResult(success=False, message="Fetch timed out")
        except Exception as e:
            return GitResult(success=False, message=f"Error: {str(e)}")

    def pull(self, force: bool = False) -> GitResult:
        """Pull changes from remote.

        Args:
            force: If True, will stash local changes, pull, then pop stash.
        """
        try:
            # First, fetch to see what's available
            fetch_result = self.fetch()
            if not fetch_result.success:
                return fetch_result

            # Check for local changes
            status_result = self._run_git("status", "--porcelain")
            has_local_changes = bool(status_result.stdout.strip())

            stashed = False
            if has_local_changes:
                if force:
                    # Stash local changes
                    stash_result = self._run_git("stash", "push", "-m", "pythonmanager-auto-stash")
                    if stash_result.returncode != 0:
                        return GitResult(
                            success=False,
                            message=f"Failed to stash changes: {stash_result.stderr}"
                        )
                    stashed = True
                else:
                    return GitResult(
                        success=False,
                        message="Local changes detected. Use force=True to stash and pull."
                    )

            # Get list of files that will change
            diff_result = self._run_git("diff", "--name-only", f"HEAD..{self.remote}/{self.branch}")
            changed_files = diff_result.stdout.strip().split("\n") if diff_result.stdout.strip() else []

            # Pull changes
            pull_result = self._run_git("pull", self.remote, self.branch)

            if pull_result.returncode != 0:
                # Try to restore stash if we made one
                if stashed:
                    self._run_git("stash", "pop")
                return GitResult(
                    success=False,
                    message=f"Pull failed: {pull_result.stderr}"
                )

            message = "Pull successful"
            if changed_files:
                message += f"\n\nChanged files ({len(changed_files)}):\n"
                message += "\n".join(f"  - {f}" for f in changed_files[:20])
                if len(changed_files) > 20:
                    message += f"\n  ... and {len(changed_files) - 20} more"

            if stashed:
                # Try to restore stash
                stash_pop = self._run_git("stash", "pop")
                if stash_pop.returncode != 0:
                    message += "\n\nWarning: Could not restore stashed changes (conflicts?)"
                else:
                    message += "\n\nLocal changes restored from stash"

            return GitResult(
                success=True,
                message=message,
                changed_files=changed_files,
            )

        except subprocess.TimeoutExpired:
            return GitResult(success=False, message="Pull timed out")
        except Exception as e:
            logger.exception("Error during pull")
            return GitResult(success=False, message=f"Error: {str(e)}")

    def reset_hard(self) -> GitResult:
        """Hard reset to match remote (WARNING: discards all local changes)."""
        try:
            # Fetch first
            fetch_result = self.fetch()
            if not fetch_result.success:
                return fetch_result

            # Hard reset
            reset_result = self._run_git("reset", "--hard", f"{self.remote}/{self.branch}")
            if reset_result.returncode != 0:
                return GitResult(
                    success=False,
                    message=f"Reset failed: {reset_result.stderr}"
                )

            # Clean untracked files
            clean_result = self._run_git("clean", "-fd")

            return GitResult(
                success=True,
                message=f"Hard reset complete.\n{reset_result.stdout}"
            )

        except subprocess.TimeoutExpired:
            return GitResult(success=False, message="Reset timed out")
        except Exception as e:
            logger.exception("Error during reset")
            return GitResult(success=False, message=f"Error: {str(e)}")

    def get_log(self, count: int = 5) -> GitResult:
        """Get recent commit log."""
        try:
            result = self._run_git(
                "log", f"-{count}", "--oneline", "--decorate"
            )
            if result.returncode == 0:
                return GitResult(success=True, message=result.stdout or "No commits")
            else:
                return GitResult(success=False, message=f"Error: {result.stderr}")
        except Exception as e:
            return GitResult(success=False, message=f"Error: {str(e)}")
