"""Process management for Python programs."""

import logging
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from config import ProgramConfig

logger = logging.getLogger(__name__)


@dataclass
class ProcessInfo:
    """Information about a managed process."""
    config: ProgramConfig
    process: Optional[subprocess.Popen] = None
    started_at: Optional[datetime] = None
    restart_count: int = 0
    last_output: list[str] = field(default_factory=list)
    output_lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self):
        if self.last_output is None:
            self.last_output = []

    @property
    def is_running(self) -> bool:
        if self.process is None:
            return False
        return self.process.poll() is None

    @property
    def status(self) -> str:
        if self.is_running:
            runtime = datetime.now() - self.started_at
            return f"Running (PID: {self.process.pid}, uptime: {runtime})"
        elif self.process is not None:
            return f"Stopped (exit code: {self.process.returncode})"
        else:
            return "Not started"

    def add_output(self, line: str):
        """Add a line to the output buffer (keeps last 100 lines)."""
        with self.output_lock:
            self.last_output.append(line)
            if len(self.last_output) > 100:
                self.last_output = self.last_output[-100:]

    def get_output(self, lines: int = 20) -> str:
        """Get recent output."""
        with self.output_lock:
            recent = self.last_output[-lines:]
            return "\n".join(recent) if recent else "(no output)"


class ProcessManager:
    """Manages Python program processes."""

    def __init__(
        self,
        repo_path: str,
        python_executable: str = "python3",
        on_output: Optional[Callable[[str, str], None]] = None,
    ):
        self.repo_path = Path(repo_path)
        self.python_executable = python_executable
        self.processes: dict[str, ProcessInfo] = {}
        self.on_output = on_output  # Callback(program_name, output_line)
        self._output_threads: list[threading.Thread] = []

    def register_program(self, config: ProgramConfig) -> None:
        """Register a program configuration."""
        if config.name in self.processes:
            if self.processes[config.name].is_running:
                logger.warning(f"Program {config.name} is running, stopping before re-registering")
                self.stop(config.name)
        self.processes[config.name] = ProcessInfo(config=config)
        logger.info(f"Registered program: {config.name}")

    def register_programs(self, configs: list[ProgramConfig]) -> None:
        """Register multiple program configurations."""
        for config in configs:
            self.register_program(config)

    def _output_reader(self, name: str, stream, stream_name: str):
        """Read output from a process stream."""
        try:
            for line in iter(stream.readline, ""):
                if line:
                    line = line.rstrip("\n\r")
                    prefixed = f"[{stream_name}] {line}"

                    if name in self.processes:
                        self.processes[name].add_output(prefixed)

                    if self.on_output:
                        try:
                            self.on_output(name, prefixed)
                        except Exception:
                            pass

                    logger.debug(f"[{name}] {prefixed}")
        except Exception as e:
            logger.debug(f"Output reader for {name} ended: {e}")

    def start(self, name: str) -> tuple[bool, str]:
        """Start a registered program.

        Returns:
            Tuple of (success, message)
        """
        if name not in self.processes:
            return False, f"Program '{name}' not registered"

        info = self.processes[name]

        if info.is_running:
            return False, f"Program '{name}' is already running (PID: {info.process.pid})"

        config = info.config

        # Build the command
        script_path = self.repo_path / config.script
        if not script_path.exists():
            return False, f"Script not found: {script_path}"

        cmd = [self.python_executable, "-u", str(script_path)] + config.args

        # Set working directory
        if config.working_dir:
            cwd = self.repo_path / config.working_dir
        else:
            cwd = script_path.parent

        if not cwd.exists():
            return False, f"Working directory not found: {cwd}"

        # Set up environment
        env = os.environ.copy()
        env.update(config.env)

        try:
            process = subprocess.Popen(
                cmd,
                cwd=str(cwd),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,  # Line buffered
            )

            info.process = process
            info.started_at = datetime.now()
            info.last_output = []

            # Start output reader threads
            stdout_thread = threading.Thread(
                target=self._output_reader,
                args=(name, process.stdout, "stdout"),
                daemon=True,
            )
            stderr_thread = threading.Thread(
                target=self._output_reader,
                args=(name, process.stderr, "stderr"),
                daemon=True,
            )
            stdout_thread.start()
            stderr_thread.start()
            self._output_threads.extend([stdout_thread, stderr_thread])

            logger.info(f"Started {name} (PID: {process.pid})")
            return True, f"Started '{name}' (PID: {process.pid})"

        except Exception as e:
            logger.exception(f"Failed to start {name}")
            return False, f"Failed to start '{name}': {str(e)}"

    def stop(self, name: str, timeout: float = 10.0) -> tuple[bool, str]:
        """Stop a running program.

        Returns:
            Tuple of (success, message)
        """
        if name not in self.processes:
            return False, f"Program '{name}' not registered"

        info = self.processes[name]

        if not info.is_running:
            return False, f"Program '{name}' is not running"

        process = info.process

        try:
            # First try SIGTERM
            process.terminate()

            try:
                process.wait(timeout=timeout / 2)
                logger.info(f"Stopped {name} gracefully")
                return True, f"Stopped '{name}' (was PID: {process.pid})"
            except subprocess.TimeoutExpired:
                # Force kill with SIGKILL
                logger.warning(f"Force killing {name}")
                process.kill()
                process.wait(timeout=timeout / 2)
                return True, f"Force stopped '{name}' (was PID: {process.pid})"

        except Exception as e:
            logger.exception(f"Error stopping {name}")
            return False, f"Error stopping '{name}': {str(e)}"

    def restart(self, name: str) -> tuple[bool, str]:
        """Restart a program.

        Returns:
            Tuple of (success, message)
        """
        if name not in self.processes:
            return False, f"Program '{name}' not registered"

        messages = []

        if self.processes[name].is_running:
            success, msg = self.stop(name)
            messages.append(msg)
            if not success:
                return False, msg
            time.sleep(0.5)  # Brief pause

        self.processes[name].restart_count += 1
        success, msg = self.start(name)
        messages.append(msg)

        return success, "\n".join(messages)

    def get_status(self, name: Optional[str] = None) -> str:
        """Get status of one or all programs."""
        if name:
            if name not in self.processes:
                return f"Program '{name}' not registered"
            info = self.processes[name]
            return (
                f"Program: {name}\n"
                f"  Script: {info.config.script}\n"
                f"  Status: {info.status}\n"
                f"  Restarts: {info.restart_count}\n"
                f"  Auto-restart: {info.config.auto_restart}"
            )

        if not self.processes:
            return "No programs registered"

        lines = ["Registered programs:"]
        for prog_name, info in self.processes.items():
            status_icon = "🟢" if info.is_running else "🔴"
            lines.append(f"  {status_icon} {prog_name}: {info.status}")
        return "\n".join(lines)

    def get_output(self, name: str, lines: int = 20) -> str:
        """Get recent output from a program."""
        if name not in self.processes:
            return f"Program '{name}' not registered"
        return self.processes[name].get_output(lines)

    def list_programs(self) -> list[str]:
        """List all registered program names."""
        return list(self.processes.keys())

    def stop_all(self) -> str:
        """Stop all running programs."""
        results = []
        for name in self.processes:
            if self.processes[name].is_running:
                success, msg = self.stop(name)
                results.append(msg)
        return "\n".join(results) if results else "No programs were running"

    def get_auto_restart_programs(self) -> list[str]:
        """Get names of programs with auto_restart enabled."""
        return [
            name for name, info in self.processes.items()
            if info.config.auto_restart
        ]
