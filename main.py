#!/usr/bin/env python3
"""Main entry point for the Telegram Git Sync Bot."""

import argparse
import logging
import sys

from config import BotConfig
from bot import TelegramBot


def setup_logging(level: str = "INFO") -> None:
    """Set up logging configuration."""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )


def main() -> None:
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Telegram bot for git sync and Python process management"
    )
    parser.add_argument(
        "-c", "--config",
        help="Path to config file (JSON). If not provided, uses environment variables.",
    )
    parser.add_argument(
        "-l", "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )

    args = parser.parse_args()

    setup_logging(args.log_level)
    logger = logging.getLogger(__name__)

    try:
        if args.config:
            logger.info(f"Loading config from: {args.config}")
            config = BotConfig.from_file(args.config)
        else:
            logger.info("Loading config from environment variables")
            config = BotConfig.from_env()

        logger.info(f"Repository path: {config.repo_path}")
        logger.info(f"Git remote/branch: {config.git_remote}/{config.git_branch}")

        if config.allowed_user_ids:
            logger.info(f"Allowed user IDs: {config.allowed_user_ids}")
        else:
            logger.warning("No allowed_user_ids set - all users can access the bot!")

        bot = TelegramBot(config)
        bot.run()

    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
