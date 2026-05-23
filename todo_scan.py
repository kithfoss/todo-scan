#!/usr/bin/env python3
"""todo-scan: Find TODO/FIXME/HACK/XXX comments in a codebase."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_TAGS = ['TODO', 'FIXME', 'HACK', 'XXX', 'NOTE']
HIGH_PRIORITY_TAGS = frozenset({'TODO', 'FIXME'})

SKIP_DIRS = frozenset({
    '.git', '__pycache__', 'node_modules', '.venv', 'venv',
    '.tox', 'dist', 'build', '.mypy_cache', '.pytest_cache',
    'coverage', '.cache', '.eggs',
})

BINARY_EXTENSIONS = frozenset({
    '.pyc', '.pyo', '.pyd', '.so', '.dll', '.dylib', '.exe',
    '.jpg', '.jpeg', '.png', '.gif', '.ico', '.bmp', '.svg',
    '.pdf', '.zip', '.tar', '.gz', '.bz2', '.xz', '.7z',
    '.mp3', '.mp4', '.mov', '.avi', '.woff', '.woff2', '.ttf',
    '.eot', '.db', '.sqlite',
})

RED = '\033[31m'
YELLOW = '\033[33m'
CYAN = '\033[36m'
BOLD = '\033[1m'
DIM = '\033[2m'
RESET = '\033[0m'


def make_pattern(tags):
    tag_re = '|'.join(re.escape(t) for t in tags)
    return re.compile(r'\b(' + tag_re + r')\b', re.IGNORECASE)


def is_binary(path):
    try:
        with open(path, 'rb') as f:
            return b'\x00' in f.read(8192)
    except (OSError, PermissionError):
        return True


def should_skip_dir(name):
    return name.startswith('.') or name in SKIP_DIRS


def walk_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not should_skip_dir(d))
        for fname in sorted(filenames):
            path = Path(dirpath) / fname
            if path.suffix.lower() in BINARY_EXTENSIONS:
                continue
            if is_binary(path):
                continue
            yield path


def scan_file(path, pattern, tags_set):
    """Return list of (lineno, tag, full_line) tuples."""
    results = []
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for lineno, line in enumerate(f, 1):
                m = pattern.search(line)
                if m and m.group(1).upper() in tags_set:
                    results.append((lineno, m.group(1).upper(), line.rstrip()))
    except (OSError, PermissionError):
        pass
    return results


def get_blame_author(path, lineno, cwd):
    try:
        result = subprocess.run(
            ['git', 'blame', '--line-porcelain', f'-L{lineno},{lineno}', '--', str(path)],
            capture_output=True, text=True, cwd=cwd
        )
        if result.returncode != 0:
            return None
        for line in result.stdout.splitlines():
            if line.startswith('author '):
                return line[7:].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def find_repo_root(path):
    try:
        result = subprocess.run(
            ['git', 'rev-parse', '--show-toplevel'],
            capture_output=True, text=True, cwd=str(path)
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def tag_color(tag, use_color):
    if not use_color:
        return tag
    if tag in ('TODO', 'FIXME'):
        return f'{RED}{BOLD}{tag}{RESET}'
    if tag in ('HACK', 'XXX'):
        return f'{YELLOW}{BOLD}{tag}{RESET}'
    return f'{CYAN}{tag}{RESET}'


def format_text(findings, root, use_color):
    lines = []
    total = sum(len(v) for v in findings.values())

    for path in sorted(findings):
        matches = findings[path]
        try:
            rel = path.relative_to(root)
        except ValueError:
            rel = path
        header = f'{BOLD}{rel}{RESET}' if use_color else str(rel)
        lines.append(header)
        for lineno, tag, full_line in matches:
            tc = tag_color(tag, use_color)
            prefix = f'{DIM}{lineno:4d}{RESET}' if use_color else f'{lineno:4d}'
            lines.append(f'  {prefix}  {tc}  {full_line.strip()}')
        lines.append('')

    if total == 0:
        lines.append('No matches found.')
    else:
        fc = len(findings)
        summary = (
            f'{total} comment{"s" if total != 1 else ""} '
            f'in {fc} file{"s" if fc != 1 else ""}'
        )
        lines.append(f'{BOLD}{summary}{RESET}' if use_color else summary)

    return '\n'.join(lines)


def format_json(findings, root):
    output = []
    for path in sorted(findings):
        try:
            rel = str(path.relative_to(root))
        except ValueError:
            rel = str(path)
        for lineno, tag, full_line in findings[path]:
            output.append({
                'file': rel,
                'line': lineno,
                'tag': tag,
                'source': full_line.strip(),
            })
    return json.dumps(output, indent=2)


def main():
    parser = argparse.ArgumentParser(
        description='Scan source code for TODO/FIXME/HACK/XXX comments.',
    )
    parser.add_argument(
        'path', nargs='?', default='.',
        help='Directory or file to scan (default: .)'
    )
    parser.add_argument(
        '--tags', metavar='TAGS',
        help='Comma-separated tags to look for (default: TODO,FIXME,HACK,XXX,NOTE)'
    )
    parser.add_argument(
        '--format', choices=['text', 'json'], default='text',
        help='Output format (default: text)'
    )
    parser.add_argument(
        '--author', metavar='NAME',
        help='Filter by git blame author (partial match, case-insensitive)'
    )
    parser.add_argument(
        '--priority', action='store_true',
        help='Exit 1 if any high-priority tags (TODO, FIXME) are found'
    )
    parser.add_argument(
        '--no-color', action='store_true',
        help='Disable color output'
    )
    args = parser.parse_args()

    if args.tags:
        tags_list = [t.strip().upper() for t in args.tags.split(',') if t.strip()]
    else:
        tags_list = DEFAULT_TAGS
    tags_set = set(tags_list)
    pattern = make_pattern(tags_list)

    use_color = (
        not args.no_color
        and args.format == 'text'
        and sys.stdout.isatty()
    )

    root = Path(args.path).resolve()
    if not root.exists():
        print(f'todo-scan: path not found: {args.path}', file=sys.stderr)
        sys.exit(2)

    repo_root = None
    if args.author:
        start = root if root.is_dir() else root.parent
        repo_root = find_repo_root(start)

    files = [root] if root.is_file() else list(walk_files(root))

    findings = {}
    for path in files:
        matches = scan_file(path, pattern, tags_set)
        if not matches:
            continue

        if args.author:
            cwd = repo_root or str(path.parent)
            matches = [
                (ln, tag, line)
                for ln, tag, line in matches
                if (lambda a: a and args.author.lower() in a.lower())(
                    get_blame_author(path, ln, cwd)
                )
            ]

        if matches:
            findings[path] = matches

    if args.format == 'json':
        print(format_json(findings, root))
    else:
        print(format_text(findings, root, use_color))

    if args.priority:
        for matches in findings.values():
            for _, tag, _ in matches:
                if tag in HIGH_PRIORITY_TAGS:
                    sys.exit(1)

    sys.exit(0)


if __name__ == '__main__':
    main()
