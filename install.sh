#!/usr/bin/env bash
# Install the command only: no credentials, shell configuration or live sessions change.
set -euo pipefail
umask 077

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
REPLACE=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --bin-dir) BIN_DIR="${2:?--bin-dir requires a path}"; shift 2 ;;
    --replace) REPLACE=1; shift ;;
    --help|-h)
      printf '%s\n' 'Usage: ./install.sh [--bin-dir PATH] [--replace]' \
        'Installs a symlink to src/claude_account.py; never edits aliases or tokens.' \
        '--replace backs up an existing file or symlink before replacing it.'
      exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
  esac
done

command -v python3 >/dev/null || { printf '%s\n' 'python3 is required.' >&2; exit 1; }
SOURCE="$REPO_DIR/src/claude_account.py"
[ -x "$SOURCE" ] || { printf '%s\n' 'Source command is missing or not executable.' >&2; exit 1; }
mkdir -p "$BIN_DIR"
TARGET="$BIN_DIR/claude-account"
if [ -L "$TARGET" ] && [ "$(readlink "$TARGET")" = "$SOURCE" ]; then
  printf 'Already installed: %s\n' "$TARGET"
  exit 0
fi
if [ -e "$TARGET" ] || [ -L "$TARGET" ]; then
  if [ -d "$TARGET" ] && [ ! -L "$TARGET" ]; then
    printf 'Refusing to replace a directory: %s\n' "$TARGET" >&2
    exit 1
  fi
  if [ "$REPLACE" -ne 1 ]; then
    printf 'A command already exists at %s. Use --replace to back it up and replace it.\n' "$TARGET" >&2
    exit 1
  fi
  BACKUP_DIR="$(mktemp -d "$BIN_DIR/claude-account.backup.XXXXXX")"
  mv -- "$TARGET" "$BACKUP_DIR/claude-account"
  printf 'Previous command backed up: %s/claude-account\n' "$BACKUP_DIR"
fi
ln -s "$SOURCE" "$TARGET"
printf 'Installed: %s\n' "$TARGET"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) printf 'Add %s to PATH (see README.md).\n' "$BIN_DIR" ;;
esac
