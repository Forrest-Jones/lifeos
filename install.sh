#!/usr/bin/env bash
# LifeOS installer (Linux / macOS / WSL):
#   curl -fsSL https://raw.githubusercontent.com/Forrest-Jones/lifeos/main/install.sh | bash
# Idempotent: re-run any time. Never overwrites a file without a backup in ~/.lifeos/backups/.
set -euo pipefail
REPO="${LIFEOS_REPO:-https://github.com/Forrest-Jones/lifeos}"
DEST="${LIFEOS_SRC_DIR:-$HOME/.local/share/lifeos}"
BIN="${LIFEOS_BIN_DIR:-$HOME/.local/bin}"
say() { printf '\033[1;36m>>\033[0m %s\n' "$*"; }

PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || { echo "Python 3.8+ is required: https://www.python.org/downloads/"; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || { echo "Python 3.8+ is required"; exit 1; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)" || HERE=""
if [ -n "$HERE" ] && [ -f "$HERE/lifeos.py" ] && [ -z "${LIFEOS_FORCE_CLONE:-}" ]; then
  say "Installing from local checkout $HERE"
  mkdir -p "$DEST"
  cp -R "$HERE/lifeos.py" "$HERE/vault" "$HERE/templates" "$DEST/"
elif command -v git >/dev/null; then
  if [ -d "$DEST/.git" ]; then say "Updating $DEST"; git -C "$DEST" pull --ff-only -q
  else say "Downloading LifeOS to $DEST"; rm -rf "$DEST"; git clone -q --depth 1 "$REPO" "$DEST"; fi
else
  say "Downloading LifeOS (tarball) to $DEST"; mkdir -p "$DEST"
  curl -fsSL "$REPO/archive/refs/heads/main.tar.gz" | tar -xz --strip-components=1 -C "$DEST"
fi

mkdir -p "$BIN"
cat > "$BIN/lifeos" <<SH
#!/usr/bin/env bash
exec "$PY" "$DEST/lifeos.py" "\$@"
SH
chmod +x "$BIN/lifeos"

"$BIN/lifeos" install "$@"

case ":$PATH:" in *":$BIN:"*) ;; *) say "Add to your shell profile:  export PATH=\"$BIN:\$PATH\"";; esac
say "Done. Edit ~/.lifeos/vault/*.md, then run: lifeos sync"
