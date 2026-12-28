#!/bin/zsh
# Install the notifier as its own login service. It does not restart the bridge server.
# First set "notify_session" in state/config.json to the id of the thread that looks after Muse's tasks (cse_...).
set -euo pipefail
SRC=${0:A:h}
ROOT=$HOME/.local/share/muse-bridge
LABEL=local.muse-bridge.notifier
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
umask 077
cp $SRC/notifier.py $SRC/core.py $SRC/texts.py $ROOT/app/
cat > $PLIST <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>$ROOT/venv/bin/python</string><string>$ROOT/app/notifier.py</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>ThrottleInterval</key><integer>30</integer>
<key>StandardOutPath</key><string>/dev/null</string>
<key>StandardErrorPath</key><string>$ROOT/state/logs/notifier.log</string>
</dict></plist>
P
plutil -lint -s $PLIST
launchctl bootout gui/$UID/$LABEL 2>/dev/null && sleep 2 || true
launchctl bootstrap gui/$UID $PLIST
print "Started $LABEL"
