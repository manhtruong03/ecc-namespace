# ecc-namespace

> Namespace [`ecc-universal`](https://www.npmjs.com/package/ecc-universal) skills and commands with an `ecc:` prefix so you can tell them apart from your own skills in Claude Code.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)]()
[![Maintained](https://img.shields.io/badge/maintained-yes-brightgreen.svg)]()

---

## Why this exists

When you `npm install -g ecc-universal` and run `ecc install`, it copies 60+ commands and 70+ skills into `~/.claude/`. They sit side-by-side with your own skills, Claude Code built-ins, and anything else you've installed (BMad, GitNexus, custom agents, …).

The problem: **they all appear in one flat namespace**. When you type `/plan`, you can't tell whether that's your own command, Claude Code's built-in, or something ECC installed.

This tool fixes that by prefixing every ECC-managed skill and command with `ecc:` — so `/plan` becomes `/ecc:plan`, the `tdd-workflow` skill becomes `ecc:tdd-workflow`, and provenance is obvious at a glance.

### Before / After

```text
Before                                    After
──────                                    ─────
/plan          ← ECC or yours?            /ecc:plan          ← ECC, clearly
/tdd           ← ???                      /ecc:tdd           ← ECC shim
/build-fix     ← ???                      /ecc:build-fix     ← ECC
/review        ← Claude built-in          /review            ← built-in, untouched
/my-custom     ← your own                 /my-custom         ← your own, untouched
```

Skills get the same treatment, via their `name:` frontmatter:

```diff
 ---
-name: tdd-workflow
+name: ecc:tdd-workflow
 description: Enforces TDD with 80%+ coverage ...
 ---
```

## Features

- 🔖 **Automatic namespacing** — commands moved into `commands/ecc/`, skills get `ecc:` prefix in frontmatter
- ♻️ **Idempotent** — safe to re-run after every `ecc install` or upgrade
- 📦 **State-aware** — keeps `install-state.json` in sync with the filesystem so `ecc doctor` stays honest
- 🛟 **Auto-backup** — every mutating command writes a timestamped backup of `install-state.json`
- 🔌 **Zero dependencies** — stdlib-only Python 3.9+, single file
- 🧭 **Works on Windows, macOS, Linux**

## Installation

Clone and run — no packaging, no dependencies:

```bash
git clone https://github.com/manhtruong03/ecc-namespace.git ~/ecc-namespace
python ~/ecc-namespace/ecc_namespace.py --help
```

Requires **Python 3.9+** and an existing `ecc-universal` install.

## Quick start

```bash
# After `ecc install` (or the /configure-ecc wizard), run:
python ~/ecc-namespace/ecc_namespace.py sync-state   # reconcile state with filesystem
python ~/ecc-namespace/ecc_namespace.py apply        # prefix + move
python ~/ecc-namespace/ecc_namespace.py audit        # verify (exit 0 = clean)
```

Then restart Claude Code. Your ECC commands and skills now carry the `ecc:` prefix.

## Commands

| Command | Purpose |
|---|---|
| `audit [-v]` | Report any skills/commands still missing the `ecc:` prefix. Exits 1 on drift. |
| `apply` | Idempotent: prefix skill frontmatter and move commands into `commands/ecc/`. Updates `install-state.json`. |
| `sync-state` | Register manually-installed ECC skills (via `/configure-ecc`) into `install-state.json`; also drop ops for files that no longer exist on disk. |
| `revert [--pick <file.bak>]` | Restore `install-state.json` from the latest backup (or a specific one). **Does not undo filesystem changes.** |

## Typical workflow

### First-time setup
```bash
ecc install --profile developer --target claude
python ~/ecc-namespace/ecc_namespace.py sync-state
python ~/ecc-namespace/ecc_namespace.py apply
python ~/ecc-namespace/ecc_namespace.py audit
```

### After every `ecc-universal` upgrade
```bash
npm update -g ecc-universal
ecc install ...                # ← re-run the install you want; this WILL overwrite prefixed frontmatter
python ~/ecc-namespace/ecc_namespace.py sync-state
python ~/ecc-namespace/ecc_namespace.py apply
```

### After `/configure-ecc` adds a new skill manually
```bash
python ~/ecc-namespace/ecc_namespace.py sync-state
python ~/ecc-namespace/ecc_namespace.py apply
```

## Configuration

Paths are auto-detected. Override via environment variables if needed:

| Variable | Default |
|---|---|
| `CLAUDE_ROOT` | `~/.claude` |
| `ECC_NPM_ROOT` | `~/AppData/Roaming/npm/node_modules/ecc-universal` (Windows) |
| `ECC_STATE` | `{CLAUDE_ROOT}/ecc/install-state.json` |

On macOS/Linux, set `ECC_NPM_ROOT` to `$(npm root -g)/ecc-universal`.

## How it works

### Commands
Claude Code interprets subdirectories of `~/.claude/commands/` as a namespace: a file at `commands/ecc/plan.md` registers the command as `/ecc:plan`. `apply` moves every file tracked by `install-state.json`'s `commands-core` module into that subdirectory, then updates each operation's `destinationPath` in state.

### Skills
Skills are identified by their frontmatter `name:` field, not their path. `apply` rewrites each tracked `SKILL.md` so `name: foo` → `name: ecc:foo`. If a skill is missing the `name` field entirely (rare), it injects one.

### State sync
`ecc-universal` records every install action in `install-state.json`. When you run `/configure-ecc` or manually copy a skill, the state gets out of sync. `sync-state`:
1. Drops operations pointing to files you've deleted.
2. Appends operations for manually-installed ECC skills it recognizes (see `KNOWN_UNTRACKED_SKILLS` in the source).

## FAQ

**Will `ecc doctor` still work?**
Yes — it'll show a `drifted-managed-files` warning because the prefixed frontmatter differs from the source repo. That's expected and harmless.

**What about `ecc repair`?**
Avoid it. It restores every managed file from the source, wiping your prefixes. Re-run `apply` if you accidentally trigger it.

**Can I un-namespace everything?**
There's no one-shot rollback. The cleanest path: `npm uninstall -g ecc-universal && rm -rf ~/.claude/skills/* ~/.claude/commands/ecc ~/.claude/ecc`, then reinstall.

**Does this work with plugins / the plugin marketplace?**
Plugins have their own `plugin:skill` namespacing, unrelated to this. This tool only touches files registered in `install-state.json` plus the manually-installed list.

**Why isn't this a feature of `ecc install` itself?**
I've filed the idea upstream. Until then, this is the patch.

## Contributing

PRs welcome. Keep it stdlib-only and idempotent. New manually-installed skills go in the `KNOWN_UNTRACKED_SKILLS` table in `ecc_namespace.py`.

## License

[MIT](LICENSE) © manhtruong03
