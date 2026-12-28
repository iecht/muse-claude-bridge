#!/bin/zsh
# Copy the bridge to its own folder and run it as a login service. Safe to run again after edits.
set -euo pipefail
SRC=${0:A:h}
ROOT=$HOME/.local/share/muse-bridge
LABEL=local.muse-bridge.server
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
umask 077
mkdir -p $ROOT/app $ROOT/state/logs
[[ -x $ROOT/venv/bin/python ]] || { python3 -m venv $ROOT/venv; $ROOT/venv/bin/pip install -q 'mcp==2.3.0'; }
cp $SRC/texts.py $SRC/core.py $SRC/runner.py $SRC/mailer.py $SRC/server.py $SRC/ego.py $SRC/browser.py $SRC/bridgectl.py $ROOT/app/
print -r -- "#!/bin/zsh
exec '$ROOT/venv/bin/python' '$ROOT/app/bridgectl.py' \"\$@\"" > $ROOT/bridgectl
chmod 700 $ROOT/bridgectl
# The folders of the Claude session that looks after tasks: listener/ for one you keep open yourself, duty/ for a project
# thread served in the background (docs/duty-thread.md). Existing rules of the same name are replaced.
$SRC/copy-rules.sh listener duty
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
# The notifier runs as its own service; reinstall it too when a project thread is configured.
if grep -Eq '"notify_session": *"[^"]' $ROOT/state/config.json 2>/dev/null; then $SRC/install-notifier.sh; fi
