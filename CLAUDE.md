# CLAUDE.md

The instructions for this project live in **[AGENTS.md](./AGENTS.md)**. Read
that file.

This one is a pointer rather than a copy on purpose. Two instruction files with
overlapping content drift apart, and the one that drifts is always the one
nobody reads while making the change. `AGENTS.md` is the cross-agent convention
and is the single source of truth here; `CLAUDE.md` exists only so Claude Code
finds its way there automatically.

## Quick start

```bash
./install.sh                 # install the make-font skill for detected agents
./install.sh --list          # show where it would install, change nothing
```

Then in any session: `/make-font` (Claude Code) or `$make-font` (Codex).
