#!/bin/zsh
# Install the server for the project thread that looks after Muse's tasks. It does not restart the bridge server.
# Put the session id of that thread in "notify_session" in state/config.json; notifier.py wakes it.
set -euo pipefail
SRC=${0:A:h}
ROOT=$HOME/.local/share/muse-bridge
LABEL=local.muse-bridge.thread-server
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
umask 077
ID=$($ROOT/venv/bin/python -c 'import json, sys; print(json.load(open(sys.argv[1])).get("notify_session", ""))' $ROOT/state/config.json)
[[ $ID == cse_* ]] || { print -u2 'Set "notify_session" (cse_...) in state/config.json first; see docs/duty-thread.md.'; exit 1; }
$SRC/copy-rules.sh duty
cp $SRC/run-thread-server.sh $ROOT/
chmod 700 $ROOT/run-thread-server.sh
# Build the launcher only once: a new build has a new signature, and macOS asks for iCloud Drive again.
# To replace it on purpose, delete bin/claude-launcher first.
if [[ ! -x $ROOT/bin/claude-launcher ]]; then
  mkdir -p $ROOT/bin
  clang -Wall -Wextra -O2 -framework CoreFoundation -framework Security -o $ROOT/bin/claude-launcher.new $SRC/claude-launcher.c
  codesign --force --sign - --options runtime --identifier local.muse-bridge.claude-launcher $ROOT/bin/claude-launcher.new
  mv $ROOT/bin/claude-launcher.new $ROOT/bin/claude-launcher
elif [[ $SRC/claude-launcher.c -nt $ROOT/bin/claude-launcher ]]; then
  print "claude-launcher.c is newer than the installed launcher, which was kept."
fi
cat > $PLIST <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>$ROOT/run-thread-server.sh</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>ThrottleInterval</key><integer>60</integer>
<key>MaterializeDatalessFiles</key><true/>
<key>StandardOutPath</key><string>/dev/null</string>
<key>StandardErrorPath</key><string>$ROOT/state/logs/thread-server.err.log</string>
</dict></plist>
P
plutil -lint -s $PLIST
launchctl bootout gui/$UID/$LABEL 2>/dev/null && sleep 2 || true
# The old server can outlive screen, and then it keeps the thread and the new one exits at once.
pkill -TERM -f "^claude remote-control --session-id $ID" && sleep 3 || true
launchctl bootstrap gui/$UID $PLIST
print "Started $LABEL"
