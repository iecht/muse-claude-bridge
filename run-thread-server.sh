#!/bin/zsh
# Serve the project thread that looks after Muse's tasks, without the desktop app. launchd starts this file.
# The folder must not be in the desktop app's Folders list: only one program can serve a folder, and the app takes it
# over as soon as this server is down. A person has to trust the folder once, in the terminal.
# `screen` supplies the terminal that the server needs. To look at it: screen -r muse-thread-server (leave: Ctrl-A, D)
# After a crash the old registration lingers for a while and the server exits at once; launchd keeps trying.
set -euo pipefail
ROOT=$HOME/.local/share/muse-bridge
cd $ROOT/duty
export PATH=$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
export LANG=en_US.UTF-8 TERM=xterm-256color
touch $ROOT/state/thread-server.started  # notifier.py asks again about waiting tasks after a restart
# --session-id serves only that thread. Without it the server also creates an empty session of its own. The flag that turns
# this off, --no-create-session-in-dir, also stops the server from recording its threads, so none comes back after a restart.
ID=$($ROOT/venv/bin/python -c 'import json, sys; print(json.load(open(sys.argv[1]))["notify_session"])' $ROOT/state/config.json)
# macOS stores file permissions for a bare program by its path, and Claude Code installs every version at a new path
# (versions/2.1.358), so each update brought back the iCloud Drive prompt under a bare number. claude-launcher starts the
# current version and holds the permission itself. It has to run inside screen: screen uses login, which starts a new
# responsible process, so a launcher outside it would not count.
exec /usr/bin/screen -U -D -m -S muse-thread-server $ROOT/bin/claude-launcher $ID
