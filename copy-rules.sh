#!/bin/zsh
# Copy the rules and settings of the named session folders to the installed copy. Used by the install scripts.
# Rules, first found: <folder>/CLAUDE.private.md (your own, ignored by git), then the "language" in config.json, then English.
set -euo pipefail
SRC=${0:A:h}
ROOT=$HOME/.local/share/muse-bridge
umask 077
zh=
if grep -Eq '"language": *"zh"' $ROOT/state/config.json 2>/dev/null; then zh=1; fi
for d in "$@"; do
  mkdir -p $ROOT/$d/.claude
  rules=$SRC/$d/CLAUDE.md
  if [[ -n $zh ]]; then rules=$SRC/$d/CLAUDE.zh-CN.md; fi
  if [[ -f $SRC/$d/CLAUDE.private.md ]]; then rules=$SRC/$d/CLAUDE.private.md; fi
  cp $rules $ROOT/$d/CLAUDE.md
  cp $SRC/$d/settings.json $ROOT/$d/.claude/
done
