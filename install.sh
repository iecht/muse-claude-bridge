#!/bin/zsh
# Copy the bridge out of iCloud and run it as a login service. Safe to run again after edits.
set -euo pipefail
SRC=${0:A:h}
ROOT=$HOME/.local/share/muse-bridge
LABEL=local.muse-bridge.server
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
umask 077
mkdir -p $ROOT/app $ROOT/state/logs
[[ -x $ROOT/venv/bin/python ]] || { python3 -m venv $ROOT/venv; $ROOT/venv/bin/pip install -q 'mcp==2.3.0'; }
cp $SRC/core.py $SRC/runner.py $SRC/mailer.py $SRC/server.py $SRC/ego.py $SRC/browser.py $SRC/bridgectl.py $ROOT/app/
print -r -- "#!/bin/zsh
exec '$ROOT/venv/bin/python' '$ROOT/app/bridgectl.py' \"\$@\"" > $ROOT/bridgectl
chmod 700 $ROOT/bridgectl
# The folder of the Claude session that listens for tasks; its hooks wake it.
mkdir -p $ROOT/listener/.claude
cp $SRC/listener/CLAUDE.md $ROOT/listener/
cp $SRC/listener/settings.json $ROOT/listener/.claude/
# MaterializeDatalessFiles: without it, reading a project file that iCloud has offloaded fails with EDEADLK.
cat > $PLIST <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>$ROOT/venv/bin/python</string><string>$ROOT/app/server.py</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>ThrottleInterval</key><integer>10</integer>
<key>MaterializeDatalessFiles</key><true/>
<key>StandardOutPath</key><string>/dev/null</string>
<key>StandardErrorPath</key><string>$ROOT/state/logs/server.err.log</string>
</dict></plist>
X
plutil -lint -s $PLIST
launchctl bootout gui/$UID/$LABEL 2>/dev/null && sleep 2 || true
launchctl bootstrap gui/$UID $PLIST
print "Started $LABEL"
