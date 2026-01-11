# Python Manager - Telegram Git Sync Bot

A Telegram bot that lets you remotely sync git repositories and manage Python programs on your local machine.

## Features

- **Git Sync**: Pull latest changes from remote repository via Telegram
- **Process Management**: Start, stop, and restart Python programs remotely
- **Auto-restart**: Automatically restart programs after git sync
- **Output Viewing**: View program output directly in Telegram
- **Authorization**: Restrict bot access to specific Telegram user IDs

## Quick Start

### 1. Create a Telegram Bot

1. Message [@BotFather](https://t.me/BotFather) on Telegram
2. Send `/newbot` and follow the prompts
3. Save the bot token you receive

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure the Bot

**Option A: Environment Variables**

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
export REPO_PATH="/path/to/your/repository"
export ALLOWED_USER_IDS="123456789,987654321"  # Optional: comma-separated
export GIT_BRANCH="main"  # Optional, default: main
```

**Option B: Config File**

Create a config file based on `example_bot_config.json`:

```json
{
    "telegram_token": "YOUR_BOT_TOKEN_HERE",
    "repo_path": "/path/to/your/repository",
    "allowed_user_ids": [123456789],
    "git_remote": "origin",
    "git_branch": "main",
    "settings_file": "pythonmanager.json"
}
```

### 4. Configure Your Repository

Create a `pythonmanager.json` file in your target repository:

```json
{
    "python_executable": "python3",
    "programs": [
        {
            "name": "myapp",
            "script": "src/main.py",
            "args": ["--port", "8080"],
            "env": {"DEBUG": "true"},
            "working_dir": "src",
            "auto_restart": true
        }
    ]
}
```

### 5. Run the Bot

```bash
# Using environment variables
python main.py

# Using config file
python main.py -c config.json

# With debug logging
python main.py -l DEBUG
```

## Telegram Commands

### Git Commands

| Command | Description |
|---------|-------------|
| `/status` | Show git status and running processes |
| `/pull` | Pull latest changes from remote |
| `/pull_force` | Pull with force (stashes local changes) |
| `/reset` | Hard reset to remote (WARNING: discards all local changes) |
| `/log [n]` | Show last n commits (default: 5) |
| `/reload` | Reload settings from pythonmanager.json |

### Process Commands

| Command | Description |
|---------|-------------|
| `/list` | List all registered programs |
| `/start_prog <name>` | Start a program |
| `/stop_prog <name>` | Stop a program |
| `/restart_prog <name>` | Restart a program |
| `/output <name> [lines]` | View program output (default: 20 lines) |
| `/sync` | Pull changes and restart auto-restart programs |

## Program Configuration

Each program in `pythonmanager.json` supports:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | Yes | Unique identifier for the program |
| `script` | string | Yes | Path to Python script (relative to repo root) |
| `args` | array | No | Command line arguments |
| `env` | object | No | Environment variables |
| `working_dir` | string | No | Working directory (relative to repo root) |
| `auto_restart` | boolean | No | Restart on `/sync` command |

## Security

- **User Authorization**: Set `allowed_user_ids` to restrict who can control the bot. When empty, all users have access (not recommended for production).
- **Get Your User ID**: Send any message to the bot, and it will tell you your user ID if unauthorized.

## Workflow Example

1. Write code with Claude and push to your repository
2. SSH or physically access your local machine to start the bot once
3. From anywhere via Telegram:
   - `/sync` - Pull latest code and restart your program
   - `/output myapp` - Check if it's running correctly
   - `/stop_prog myapp` - Stop if needed

## Running as a Service (systemd)

Create `/etc/systemd/system/pythonmanager.service`:

```ini
[Unit]
Description=Python Manager Telegram Bot
After=network.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/path/to/pythonmanager
Environment="TELEGRAM_BOT_TOKEN=your-token"
Environment="REPO_PATH=/path/to/repo"
Environment="ALLOWED_USER_IDS=123456789"
ExecStart=/usr/bin/python3 main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable pythonmanager
sudo systemctl start pythonmanager
```

## License

MIT
