# todo-scan

Scan a codebase for TODO/FIXME/HACK/XXX/NOTE comments and report them grouped by file.

```
python3 todo_scan.py [path] [options]
```

## Usage

```
# Scan current directory
python3 todo_scan.py .

# Scan a specific directory or file
python3 todo_scan.py src/
python3 todo_scan.py src/main.py

# JSON output (for CI or scripting)
python3 todo_scan.py . --format json

# Exit 1 if any TODO or FIXME is found (CI enforcement)
python3 todo_scan.py . --priority

# Only look for specific tags
python3 todo_scan.py . --tags TODO,FIXME

# Filter by git blame author (partial match, case-insensitive)
python3 todo_scan.py . --author alice

# Disable color
python3 todo_scan.py . --no-color
```

## Output

```
src/main.py
     12  TODO  # TODO: refactor this before launch
     47  FIXME  # FIXME: crashes on empty input

src/utils.py
      3  HACK  # HACK: workaround for upstream bug

2 comments in 2 files
```

## Options

| Flag | Description |
|------|-------------|
| `--tags TAGS` | Comma-separated tags to scan for (default: `TODO,FIXME,HACK,XXX,NOTE`) |
| `--format text\|json` | Output format (default: `text`) |
| `--author NAME` | Filter by git blame author, partial match |
| `--priority` | Exit 1 if any high-priority tags (TODO, FIXME) found |
| `--no-color` | Disable ANSI color output |

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Success (no matches, or matches found but `--priority` not set) |
| `1` | High-priority tags found (only when `--priority` is set) |
| `2` | Bad arguments or path not found |

## What it skips

- `.git`, `node_modules`, `__pycache__`, `.venv`, `venv`, `dist`, `build`, and other common non-source directories
- Any dotfile directory (`.hidden/`)
- Binary files (detected by null bytes and common binary extensions)

## Requirements

- Python 3.7+
- stdlib only — no external dependencies
- `git` required only for `--author` filtering

## Limitations

- Matches the tag word anywhere in a line — if your test file contains `'# TODO: ...'` as a string literal, it will match
- `--author` calls `git blame` per matching line; can be slow on large repos with many matches
- Does not parse comment syntax — `TODO` anywhere on a line is a match

## Price

Free.
