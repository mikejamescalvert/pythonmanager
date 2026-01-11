"""Telegram bot for git sync and process management."""

import logging
from functools import wraps
from typing import Callable

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import BotConfig, RepoSettings
from git_sync import GitSync
from process_manager import ProcessManager

logger = logging.getLogger(__name__)


class TelegramBot:
    """Telegram bot for managing git sync and Python processes."""

    def __init__(self, config: BotConfig):
        self.config = config
        self.git = GitSync(
            repo_path=config.repo_path,
            remote=config.git_remote,
            branch=config.git_branch,
        )
        self.process_manager = ProcessManager(
            repo_path=config.repo_path,
            on_output=self._on_process_output,
        )
        self.application: Application = None
        self._load_repo_settings()

    def _load_repo_settings(self) -> None:
        """Load and apply settings from the repository."""
        try:
            settings = self.config.load_repo_settings()
            self.process_manager.python_executable = settings.python_executable
            self.process_manager.register_programs(settings.programs)
            logger.info(f"Loaded {len(settings.programs)} program(s) from repo settings")
        except Exception as e:
            logger.warning(f"Could not load repo settings: {e}")

    def _on_process_output(self, name: str, line: str) -> None:
        """Handle process output (could be extended to send to Telegram)."""
        # For now, just log it. Could be extended to send important messages.
        pass

    def _check_auth(self, func: Callable) -> Callable:
        """Decorator to check user authorization."""
        @wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
            user_id = update.effective_user.id

            if self.config.allowed_user_ids and user_id not in self.config.allowed_user_ids:
                logger.warning(f"Unauthorized access attempt from user {user_id}")
                await update.message.reply_text(
                    f"Unauthorized. Your user ID is: {user_id}"
                )
                return

            return await func(update, context)
        return wrapper

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command."""
        await update.message.reply_text(
            "Python Manager Bot\n\n"
            "Commands:\n"
            "/status - Show git and process status\n"
            "/pull - Pull latest changes from git\n"
            "/pull_force - Pull with force (stash local changes)\n"
            "/reset - Hard reset to remote (WARNING: discards changes)\n"
            "/log - Show recent git commits\n"
            "/reload - Reload settings from repo\n\n"
            "Process commands:\n"
            "/list - List registered programs\n"
            "/start_prog <name> - Start a program\n"
            "/stop_prog <name> - Stop a program\n"
            "/restart_prog <name> - Restart a program\n"
            "/output <name> [lines] - Get program output\n"
            "/sync - Pull and restart auto-restart programs\n\n"
            f"Your user ID: {update.effective_user.id}"
        )

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /status command."""
        git_result = self.git.get_status()
        process_status = self.process_manager.get_status()

        await update.message.reply_text(
            f"Git Status:\n{git_result.message}\n\n"
            f"Processes:\n{process_status}"
        )

    async def cmd_pull(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /pull command."""
        await update.message.reply_text("Pulling changes...")
        result = self.git.pull(force=False)
        await update.message.reply_text(f"Pull: {'Success' if result.success else 'Failed'}\n\n{result.message}")

    async def cmd_pull_force(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /pull_force command."""
        await update.message.reply_text("Force pulling changes (stashing local changes)...")
        result = self.git.pull(force=True)
        await update.message.reply_text(f"Pull: {'Success' if result.success else 'Failed'}\n\n{result.message}")

    async def cmd_reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /reset command."""
        await update.message.reply_text("Hard resetting to remote (this discards all local changes)...")
        result = self.git.reset_hard()
        await update.message.reply_text(f"Reset: {'Success' if result.success else 'Failed'}\n\n{result.message}")

    async def cmd_log(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /log command."""
        count = 5
        if context.args:
            try:
                count = int(context.args[0])
            except ValueError:
                pass
        result = self.git.get_log(count)
        await update.message.reply_text(f"Recent commits:\n\n{result.message}")

    async def cmd_reload(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /reload command."""
        try:
            self._load_repo_settings()
            await update.message.reply_text(
                "Settings reloaded.\n\n" + self.process_manager.get_status()
            )
        except Exception as e:
            await update.message.reply_text(f"Error reloading settings: {e}")

    async def cmd_list(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /list command."""
        programs = self.process_manager.list_programs()
        if programs:
            await update.message.reply_text(
                "Registered programs:\n" + "\n".join(f"  - {p}" for p in programs)
            )
        else:
            await update.message.reply_text("No programs registered")

    async def cmd_start_prog(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start_prog command."""
        if not context.args:
            await update.message.reply_text("Usage: /start_prog <program_name>")
            return

        name = context.args[0]
        success, message = self.process_manager.start(name)
        await update.message.reply_text(message)

    async def cmd_stop_prog(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /stop_prog command."""
        if not context.args:
            await update.message.reply_text("Usage: /stop_prog <program_name>")
            return

        name = context.args[0]
        success, message = self.process_manager.stop(name)
        await update.message.reply_text(message)

    async def cmd_restart_prog(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /restart_prog command."""
        if not context.args:
            await update.message.reply_text("Usage: /restart_prog <program_name>")
            return

        name = context.args[0]
        success, message = self.process_manager.restart(name)
        await update.message.reply_text(message)

    async def cmd_output(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /output command."""
        if not context.args:
            await update.message.reply_text("Usage: /output <program_name> [lines]")
            return

        name = context.args[0]
        lines = 20
        if len(context.args) > 1:
            try:
                lines = int(context.args[1])
            except ValueError:
                pass

        output = self.process_manager.get_output(name, lines)

        # Telegram has a 4096 character limit
        if len(output) > 4000:
            output = output[-4000:]

        await update.message.reply_text(f"Output from {name}:\n\n{output}")

    async def cmd_sync(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /sync command - pull and restart auto-restart programs."""
        await update.message.reply_text("Syncing...")

        # Pull changes
        pull_result = self.git.pull(force=True)
        if not pull_result.success:
            await update.message.reply_text(f"Pull failed:\n{pull_result.message}")
            return

        messages = [f"Pull successful:\n{pull_result.message}"]

        # Reload settings (in case they changed)
        self._load_repo_settings()
        messages.append("\nReloaded settings")

        # Restart auto-restart programs
        auto_restart = self.process_manager.get_auto_restart_programs()
        if auto_restart:
            messages.append(f"\nRestarting {len(auto_restart)} program(s):")
            for name in auto_restart:
                success, msg = self.process_manager.restart(name)
                messages.append(f"  {name}: {'OK' if success else 'FAILED'}")
        else:
            messages.append("\nNo programs configured for auto-restart")

        await update.message.reply_text("\n".join(messages))

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command."""
        await self.cmd_start(update, context)

    def build_application(self) -> Application:
        """Build the Telegram application."""
        self.application = Application.builder().token(self.config.telegram_token).build()

        # Add command handlers with auth check
        commands = [
            ("start", self.cmd_start),
            ("help", self.cmd_help),
            ("status", self.cmd_status),
            ("pull", self.cmd_pull),
            ("pull_force", self.cmd_pull_force),
            ("reset", self.cmd_reset),
            ("log", self.cmd_log),
            ("reload", self.cmd_reload),
            ("list", self.cmd_list),
            ("start_prog", self.cmd_start_prog),
            ("stop_prog", self.cmd_stop_prog),
            ("restart_prog", self.cmd_restart_prog),
            ("output", self.cmd_output),
            ("sync", self.cmd_sync),
        ]

        for cmd_name, handler in commands:
            wrapped = self._check_auth(handler)
            self.application.add_handler(CommandHandler(cmd_name, wrapped))

        return self.application

    def run(self) -> None:
        """Run the bot."""
        app = self.build_application()
        logger.info("Starting bot...")
        app.run_polling(allowed_updates=Update.ALL_TYPES)

    async def shutdown(self) -> None:
        """Shutdown the bot and stop all processes."""
        logger.info("Shutting down...")
        self.process_manager.stop_all()
        if self.application:
            await self.application.shutdown()
