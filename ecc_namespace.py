#!/usr/bin/env python3
"""
ECC Namespace CLI — prefix ECC-owned skills and commands with 'ecc:'.

Subcommands:
  audit       Report skills/commands that still need the ecc: prefix
  apply       Add ecc: prefix to skills + move commands to commands/ecc/
  revert      Restore from the latest backup of install-state.json
  sync-state  Add untracked ECC skills (manually installed) to install-state.json

Idempotent: re-running `apply` on already-prefixed items is a no-op.

Config via env vars (optional):
  CLAUDE_ROOT      default: ~/.claude
  ECC_NPM_ROOT     default: ~/AppData/Roaming/npm/node_modules/ecc-universal
  ECC_STATE        default: {CLAUDE_ROOT}/ecc/install-state.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

HOME = Path.home()
CLAUDE_ROOT = Path(os.environ.get('CLAUDE_ROOT', HOME / '.claude'))
ECC_NPM_ROOT = Path(os.environ.get(
    'ECC_NPM_ROOT',
    HOME / 'AppData' / 'Roaming' / 'npm' / 'node_modules' / 'ecc-universal',
))
ECC_STATE = Path(os.environ.get('ECC_STATE', CLAUDE_ROOT / 'ecc' / 'install-state.json'))

COMMANDS_DIR = CLAUDE_ROOT / 'commands'
ECC_CMD_SUBDIR = COMMANDS_DIR / 'ecc'

FRONT_NAME_RE = re.compile(
    r'(^name:\s*)(["\']?)([^"\'\r\n]+)(\2)\s*$', re.MULTILINE
)

# Manually-installed ECC skills to register in install-state when found
# Format: skill-name -> (source_relative_path_in_ecc_npm, moduleId)
KNOWN_UNTRACKED_SKILLS = {
    'bun-runtime':           (r'.agents\skills\bun-runtime\SKILL.md',           'framework-language'),
    'documentation-lookup':  (r'.agents\skills\documentation-lookup\SKILL.md',  'workflow-quality'),
    'dmux-workflows':        (r'skills\dmux-workflows\SKILL.md',                'workflow-quality'),
    'everything-claude-code':(r'.agents\skills\everything-claude-code\SKILL.md','workflow-quality'),
    'nextjs-turbopack':      (r'.agents\skills\nextjs-turbopack\SKILL.md',      'framework-language'),
    'claude-api':            (r'skills\claude-api\SKILL.md',                    'research-apis'),
    'deep-research':         (r'skills\deep-research\SKILL.md',                 'research-apis'),
    'exa-search':            (r'skills\exa-search\SKILL.md',                    'research-apis'),
    'product-capability':    (r'skills\product-capability\SKILL.md',            'workflow-quality'),
    'search-first':          (r'skills\search-first\SKILL.md',                  'workflow-quality'),
    'security-review':       (r'skills\security-review\SKILL.md',               'security'),
}


# ---------- helpers ----------

def load_state() -> dict:
    if not ECC_STATE.exists():
        sys.exit(f'install-state not found: {ECC_STATE}')
    with ECC_STATE.open('r', encoding='utf-8') as f:
        return json.load(f)


def save_state(state: dict, suffix: Optional[str] = None) -> None:
    if suffix:
        backup = ECC_STATE.with_suffix(f'.json.{suffix}.bak')
        with backup.open('w', encoding='utf-8') as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    state['lastValidatedAt'] = _iso_now()
    with ECC_STATE.open('w', encoding='utf-8') as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def _iso_now() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime('%Y-%m-%dT%H:%M:%S.') + f'{now.microsecond // 1000:03d}Z'


def parse_frontmatter(content: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (front_block_without_delims, rest_including_closing_---, name) or (None, None, None)."""
    if not content.startswith('---'):
        return None, None, None
    end = content.find('\n---', 3)
    if end == -1:
        return None, None, None
    front = content[3:end]
    rest = content[end:]
    m = FRONT_NAME_RE.search(front)
    name = m.group(3).strip() if m else None
    return front, rest, name


def set_or_inject_name(skill_path: Path, target_name: str) -> str:
    """Add or update the frontmatter `name:` field with 'ecc:<target>'.

    Returns: 'already' | 'prefixed' | 'injected' | 'no-frontmatter'
    """
    content = skill_path.read_text(encoding='utf-8')
    front, rest, cur_name = parse_frontmatter(content)
    if front is None:
        return 'no-frontmatter'

    desired = f'ecc:{target_name}'
    if cur_name and cur_name.startswith('ecc:'):
        return 'already'

    if cur_name is not None:
        m = FRONT_NAME_RE.search(front)
        assert m is not None
        new_front = (
            front[:m.start()]
            + f'{m.group(1)}{m.group(2)}{desired}{m.group(4)}'
            + front[m.end():]
        )
        skill_path.write_text('---' + new_front + rest, encoding='utf-8')
        return 'prefixed'
    else:
        new_front = f'\nname: {desired}' + front
        skill_path.write_text('---' + new_front + rest, encoding='utf-8')
        return 'injected'


def iter_state_skill_ops(state: dict) -> Iterable[dict]:
    for op in state['operations']:
        dest = op.get('destinationPath', '')
        if dest.endswith('SKILL.md'):
            yield op


def iter_state_cmd_ops(state: dict) -> Iterable[dict]:
    cmd_prefix = str(COMMANDS_DIR) + os.sep
    for op in state['operations']:
        dest = op.get('destinationPath', '')
        if dest.startswith(cmd_prefix) and dest.endswith('.md'):
            yield op


# ---------- subcommands ----------

def cmd_audit(args: argparse.Namespace) -> int:
    state = load_state()

    # Skills
    skill_ops = list(iter_state_skill_ops(state))
    prefixed, missing, nofm, not_found = [], [], [], []
    for op in skill_ops:
        p = Path(op['destinationPath'])
        if not p.exists():
            not_found.append(p)
            continue
        _, _, name = parse_frontmatter(p.read_text(encoding='utf-8'))
        if name is None:
            nofm.append(p)
        elif name.startswith('ecc:'):
            prefixed.append((p, name))
        else:
            missing.append((p, name))

    # Commands
    cmd_ops = list(iter_state_cmd_ops(state))
    in_subdir, loose, missing_cmd = [], [], []
    for op in cmd_ops:
        p = Path(op['destinationPath'])
        if not p.exists():
            missing_cmd.append(p)
            continue
        if ECC_CMD_SUBDIR in p.parents:
            in_subdir.append(p)
        else:
            loose.append(p)

    # Untracked ECC skills on filesystem
    tracked_skill_paths = {Path(op['destinationPath']) for op in skill_ops}
    untracked = []
    for root in [CLAUDE_ROOT / 'skills', CLAUDE_ROOT / '.agents' / 'skills']:
        if not root.is_dir():
            continue
        for p in root.rglob('SKILL.md'):
            if p in tracked_skill_paths:
                continue
            txt = p.read_text(encoding='utf-8', errors='ignore')
            origin_m = re.search(r'^origin:\s*(.+)$', txt, re.MULTILINE)
            origin = origin_m.group(1).strip() if origin_m else 'unknown'
            untracked.append((p, origin))

    # Report
    print(f'State file: {ECC_STATE}')
    print(f'Skills tracked: {len(skill_ops)}')
    print(f'  prefixed (ecc:): {len(prefixed)}')
    print(f'  missing prefix : {len(missing)}')
    print(f'  no frontmatter : {len(nofm)}')
    print(f'  file not found : {len(not_found)}')
    print(f'Commands tracked: {len(cmd_ops)}')
    print(f'  in commands/ecc/: {len(in_subdir)}')
    print(f'  loose (to move) : {len(loose)}')
    print(f'  file not found  : {len(missing_cmd)}')
    print(f'Untracked SKILL.md on disk: {len(untracked)}')

    if args.verbose:
        def _dump(label, rows):
            if not rows:
                return
            print(f'\n=== {label} ===')
            for r in rows:
                print('  ', r)
        _dump('missing prefix', missing)
        _dump('no frontmatter', nofm)
        _dump('loose commands', loose)
        _dump('untracked', untracked)

    drift = bool(missing or nofm or loose or not_found or missing_cmd)
    return 1 if drift else 0


def cmd_apply(args: argparse.Namespace) -> int:
    state = load_state()
    save_state(dict(state), suffix=f'pre-apply-{_ts()}')  # backup only; we'll save again later

    cmd_moved = cmd_skipped = cmd_conflicts = 0
    ECC_CMD_SUBDIR.mkdir(parents=True, exist_ok=True)

    for op in iter_state_cmd_ops(state):
        dest = Path(op['destinationPath'])
        if not dest.exists():
            continue
        if ECC_CMD_SUBDIR in dest.parents:
            cmd_skipped += 1
            continue
        new_dest = ECC_CMD_SUBDIR / dest.name
        if new_dest.exists():
            cmd_conflicts += 1
            op['destinationPath'] = str(new_dest)
            continue
        shutil.move(str(dest), str(new_dest))
        op['destinationPath'] = str(new_dest)
        cmd_moved += 1

    skill_prefixed = skill_already = skill_injected = skill_nofm = skill_missing = 0
    for op in iter_state_skill_ops(state):
        p = Path(op['destinationPath'])
        if not p.exists():
            skill_missing += 1
            continue
        # derive target name from path parent dir
        target = p.parent.name
        st = set_or_inject_name(p, target)
        if st == 'prefixed':
            skill_prefixed += 1
        elif st == 'already':
            skill_already += 1
        elif st == 'injected':
            skill_injected += 1
        else:
            skill_nofm += 1

    save_state(state)

    print('--- commands ---')
    print(f'  moved to commands/ecc/ : {cmd_moved}')
    print(f'  already in ecc/        : {cmd_skipped}')
    print(f'  name conflicts         : {cmd_conflicts}')
    print('--- skills ---')
    print(f'  prefixed: {skill_prefixed}')
    print(f'  injected: {skill_injected}')
    print(f'  already : {skill_already}')
    print(f'  no-frontmatter: {skill_nofm}')
    print(f'  file missing  : {skill_missing}')
    print(f'State updated: {ECC_STATE}')
    return 0


def cmd_sync_state(args: argparse.Namespace) -> int:
    """Register manually-installed ECC skills into install-state.json."""
    state = load_state()
    save_state(dict(state), suffix=f'pre-sync-{_ts()}')

    tracked = {op['destinationPath'] for op in state['operations']}
    added = 0
    for name, (src_rel, module_id) in KNOWN_UNTRACKED_SKILLS.items():
        dest = CLAUDE_ROOT / 'skills' / name / 'SKILL.md'
        if not dest.exists():
            continue
        if str(dest) in tracked:
            continue
        src = ECC_NPM_ROOT / src_rel
        state['operations'].append({
            'kind': 'copy-file',
            'moduleId': module_id,
            'sourcePath': str(src),
            'sourceRelativePath': src_rel,
            'destinationPath': str(dest),
            'strategy': 'preserve-relative-path',
            'ownership': 'managed',
            'scaffoldOnly': False,
        })
        added += 1
        print(f'  +op {name} (module={module_id})')

    # Also drop operations whose destination no longer exists
    before = len(state['operations'])
    state['operations'] = [op for op in state['operations']
                           if Path(op['destinationPath']).exists()]
    dropped = before + added - len(state['operations'])

    save_state(state)
    print(f'Operations added : {added}')
    print(f'Operations dropped (missing): {dropped}')
    print(f'Total operations now: {len(state["operations"])}')
    return 0


def cmd_revert(args: argparse.Namespace) -> int:
    backups = sorted(ECC_STATE.parent.glob('install-state.json.*.bak'))
    if not backups:
        sys.exit('No backups found.')
    if args.pick:
        backup = ECC_STATE.parent / args.pick
        if not backup.exists():
            sys.exit(f'Backup not found: {backup}')
    else:
        backup = backups[-1]
    print(f'Restoring {backup} -> {ECC_STATE}')
    shutil.copy2(str(backup), str(ECC_STATE))
    print('NOTE: this only restores the state file, not filesystem moves/edits.')
    return 0


def _ts() -> str:
    return datetime.now().strftime('%Y%m%d-%H%M%S')


# ---------- CLI ----------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='ECC namespace tool')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_audit = sub.add_parser('audit', help='Report namespace drift')
    p_audit.add_argument('-v', '--verbose', action='store_true')
    p_audit.set_defaults(func=cmd_audit)

    p_apply = sub.add_parser('apply', help='Apply ecc: namespace (idempotent)')
    p_apply.set_defaults(func=cmd_apply)

    p_sync = sub.add_parser('sync-state', help='Add manually-installed ECC skills to install-state')
    p_sync.set_defaults(func=cmd_sync_state)

    p_revert = sub.add_parser('revert', help='Restore install-state.json from latest backup')
    p_revert.add_argument('--pick', help='Specific backup filename under ecc/')
    p_revert.set_defaults(func=cmd_revert)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
