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
# Marks the AGENTS.md/CLAUDE.md pointer files this script writes at a project
# root, so --uninstall can tell them apart from a project's own same-named
# files and never delete something it didn't create.
POINTER_MARKER="<!-- font-ez:$SKILL installer-generated pointer -->"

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

# AGENTS.md body text is distinctive enough to trust on its own, even from a
# pre-marker install (older commits wrote the same body without the marker
# line). CLAUDE.md's body is generic — it is byte-identical to this repo's
# OWN root CLAUDE.md — so an unmarked CLAUDE.md is only trusted when paired
# with a sibling AGENTS.md in the same directory that itself looks
# installer-owned; that pairing is always true for a real installer output
# and reliably false for this repo's own root files.
looks_like_our_agents() {
  [ -f "$1" ] || return 1
  [ "$(head -n1 "$1")" = "$POINTER_MARKER" ] && return 0
  grep -qF "The make-font skill is installed in this project at" "$1" 2>/dev/null
}
looks_like_our_claude() {
  [ -f "$1" ] || return 1
  [ "$(head -n1 "$1")" = "$POINTER_MARKER" ] && return 0
  grep -qF "The instructions for this project live in **[AGENTS.md](./AGENTS.md)**" "$1" 2>/dev/null \
    && looks_like_our_agents "$(dirname "$1")/AGENTS.md"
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
  # Only remove AGENTS.md/CLAUDE.md if this installer wrote them, marked or
  # not — never a project's own pre-existing files.
  if [ "$SCOPE" = "project" ]; then
    rm_agents=0; rm_claude=0
    looks_like_our_agents "./AGENTS.md" && rm_agents=1
    looks_like_our_claude "./CLAUDE.md" && rm_claude=1
    [ "$rm_agents" -eq 1 ] && { rm -f "./AGENTS.md"; ok "removed ./AGENTS.md"; found=1; }
    [ "$rm_claude" -eq 1 ] && { rm -f "./CLAUDE.md"; ok "removed ./CLAUDE.md"; found=1; }
  fi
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
FIRST_DIR=""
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
  [ -n "$FIRST_DIR" ] || FIRST_DIR="$dir/$SKILL"
done

if [ "$INSTALLED" -eq 0 ]; then
  warn "no agent directories found"
  dim "  try: ./install.sh --target claude   (creates the directory)"
  dim "   or: ./install.sh --project        (installs into this repo)"
  exit 1
fi

# project scope also drops pointer files at the repo root. These can't just
# be a copy of $HERE's own AGENTS.md/CLAUDE.md — that file links to
# ./skill/make-font/REFERENCE.md, a path that only exists in THIS repo. The
# skill actually landed under e.g. .claude/skills/make-font/ in the target
# project, so the pointer has to reference wherever it actually landed.
if [ "$SCOPE" = "project" ] && [ "$LIST" -eq 0 ] && [ -n "$FIRST_DIR" ]; then
  REL_DIR="${FIRST_DIR#"$ROOT"/}"
  if [ ! -e "./AGENTS.md" ]; then
    cat > "./AGENTS.md" <<EOF
$POINTER_MARKER
# AGENTS.md

The make-font skill is installed in this project at
[$REL_DIR/REFERENCE.md]($REL_DIR/REFERENCE.md). Read that file for the full
spec, rationale and gotcha table before changing anything about how the
skill is invoked.
EOF
    ok "wrote ./AGENTS.md"
  fi
  if [ ! -e "./CLAUDE.md" ]; then
    cat > "./CLAUDE.md" <<EOF
$POINTER_MARKER
# CLAUDE.md

The instructions for this project live in **[AGENTS.md](./AGENTS.md)**. Read
that file.
EOF
    ok "wrote ./CLAUDE.md"
  fi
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
