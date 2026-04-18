# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-04-19

### Added
- `audit` subcommand: reports namespace drift across skills and commands
- `apply` subcommand: idempotent namespace application
  - Moves ECC-tracked commands into `commands/ecc/`
  - Rewrites skill frontmatter `name:` to `ecc:<name>` (injects if missing)
  - Updates `install-state.json` with new command destinations
- `sync-state` subcommand:
  - Drops operations whose destination file no longer exists
  - Registers manually-installed ECC skills (via `/configure-ecc`) into state
- `revert` subcommand: restores `install-state.json` from timestamped backups
- Automatic backup of `install-state.json` before every mutating operation
- Environment-variable configuration (`CLAUDE_ROOT`, `ECC_NPM_ROOT`, `ECC_STATE`)
