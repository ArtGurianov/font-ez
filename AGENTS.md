# AGENTS.md

The instructions for this skill live in
**[skill/make-font/REFERENCE.md](./skill/make-font/REFERENCE.md)**. Read that
file.

This one is a pointer rather than a copy on purpose, for the same reason
[CLAUDE.md](./CLAUDE.md) is: two instruction files with overlapping content
drift apart, and the one that drifts is always the one nobody reads while
making the change. `REFERENCE.md` is canonical because it lives inside
`skill/make-font/`, the folder `install.sh` actually copies out to each
agent's skills directory — a copy here would drift the moment either one
changed without the other.

## Quick start

```bash
./install.sh                 # install the make-font skill for detected agents
./install.sh --list          # show where it would install, change nothing
```

Then in any session: `/make-font` (Claude Code) or `$make-font` (Codex).
