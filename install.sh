#!/usr/bin/env bash
# Install the make-font skill for Claude Code, Codex, and other SKILL.md agents.
#
#   ./install.sh                 install for every agent detected on this machine
#   ./install.sh --list          show what would happen, change nothing
#   ./install.sh --project       install into ./ instead of $HOME
#   ./install.sh --target codex  install for one agent only
#   ./install.sh --uninstall     remove it again
#
# SKILL.md is a cross-agent format, so this installs one identical folder to
# each location rather than maintaining per-agent copies.

set -euo pipefail

SKILL="make-font"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/skill/$SKILL"

SCOPE="user"
TARGET="all"
LIST=0
UNINSTALL=0

while [ $# -gt 0 ]; do
  case "$1" in
    --list)       LIST=1; shift ;;
    --project)    SCOPE="project"; shift ;;
    --user)       SCOPE="user"; shift ;;
    --uninstall)  UNINSTALL=1; shift ;;
    --target)
      [ $# -ge 2 ] && [ -n "${2:-}" ] || { echo "--target requires a non-empty value" >&2; exit 2; }
      TARGET="$2"; shift 2 ;;
    -h|--help)    sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

bold() { printf '\033[1m%s\033[0m\n' "$1"; }
dim()  { printf '\033[2m%s\033[0m\n' "$1"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }

[ -f "$SRC/SKILL.md" ] || { echo "cannot find $SRC/SKILL.md — run from the bundle root" >&2; exit 1; }

# --------------------------------------------------------------- destinations
# name|marker to detect the agent|install path
if [ "$SCOPE" = "project" ]; then
  ROOT="$(pwd)"
  CANDIDATES=(
    "Claude Code|$ROOT/.claude|$ROOT/.claude/skills"
    "Codex|$ROOT/.codex|$ROOT/.codex/skills"
    "cross-agent|$ROOT/.agents|$ROOT/.agents/skills"
  )
else
  CANDIDATES=(
    "Claude Code|$HOME/.claude|$HOME/.claude/skills"
    "Codex|$HOME/.codex|$HOME/.codex/skills"
    "OpenClaw|$HOME/.openclaw|$HOME/.openclaw/skills"
    "cross-agent|$HOME/.agents|$HOME/.agents/skills"
  )
fi

matches_target() {
  [ "$TARGET" = "all" ] && return 0
  case "$(echo "$1" | tr '[:upper:] ' '[:lower:]-')" in
    *"$(echo "$TARGET" | tr '[:upper:]' '[:lower:]')"*) return 0 ;;
    *) return 1 ;;
  esac
}

# --------------------------------------------------------------- uninstall
if [ "$UNINSTALL" -eq 1 ]; then
  bold "Removing $SKILL"
  found=0
  for entry in "${CANDIDATES[@]}"; do
    IFS='|' read -r name _marker dir <<< "$entry"
    matches_target "$name" || continue
    if [ -d "$dir/$SKILL" ]; then
      rm -rf "$dir/$SKILL"; ok "$name — removed $dir/$SKILL"; found=1
    fi
  done
  [ "$found" -eq 1 ] || dim "  nothing installed"
  exit 0
fi

# --------------------------------------------------------------- dependencies
bold "Checking dependencies"
PYOK=1
MISSING=""
python3 - <<'PY' 2>/dev/null || PYOK=0
import sys
sys.exit(0)
PY
if [ "$PYOK" -eq 0 ]; then
  warn "python3 not found — the skill's scripts will not run"
else
  for mod in fontTools cv2 scipy PIL potrace brotli; do
    if python3 -c "import $mod" 2>/dev/null; then
      ok "$mod"
    else
      warn "$mod missing"
      case "$mod" in
        potrace) MISSING="$MISSING potracer" ;;
        brotli)  MISSING="$MISSING brotli" ;;
        cv2)     MISSING="$MISSING opencv-python-headless" ;;
        PIL)     MISSING="$MISSING pillow" ;;
        *)       MISSING="$MISSING $mod" ;;
      esac
    fi
  done
fi

# --------------------------------------------------------------- install
echo
bold "Installing $SKILL ($SCOPE scope)"
INSTALLED=0
for entry in "${CANDIDATES[@]}"; do
  IFS='|' read -r name marker dir <<< "$entry"
  matches_target "$name" || continue

  # For user scope, only install where the agent actually exists. For project
  # scope and for explicit --target, create the directory regardless.
  if [ ! -d "$marker" ] && [ "$SCOPE" = "user" ] && [ "$TARGET" = "all" ]; then
    dim "  – $name not detected, skipping"
    continue
  fi

  if [ "$LIST" -eq 1 ]; then
    ok "$name -> $dir/$SKILL"
    INSTALLED=1
    continue
  fi

  mkdir -p "$dir"
  rm -rf "$dir/$SKILL"
  cp -R "$SRC" "$dir/$SKILL"
  ok "$name -> $dir/$SKILL"
  INSTALLED=1
done

if [ "$INSTALLED" -eq 0 ]; then
  warn "no agent directories found"
  dim "  try: ./install.sh --target claude   (creates the directory)"
  dim "   or: ./install.sh --project        (installs into this repo)"
  exit 1
fi

# project scope also drops the instruction files at the repo root
if [ "$SCOPE" = "project" ] && [ "$LIST" -eq 0 ]; then
  for f in AGENTS.md CLAUDE.md; do
    [ -e "./$f" ] || { cp "$HERE/$f" "./$f"; ok "wrote ./$f"; }
  done
fi

[ "$LIST" -eq 1 ] && { echo; dim "nothing was written (--list)"; exit 0; }

echo
if [ "$PYOK" -eq 1 ] && [ -n "$MISSING" ]; then
  bold "Install the missing Python packages"
  echo "  pip install$MISSING --break-system-packages"
  echo
fi

bold "Done — restart your agent so it picks up the skill"
cat <<'EOF'

  Claude Code   /make-font
  Codex         $make-font   (or /skills to browse)
  others        mention "make a font from this image"

Then attach an image of letterforms. The skill measures the sheet, asks what it
cannot infer, and produces .woff / .woff2 / .ttf plus a preview page.
EOF
