"""Minimal, non-executing .env loader."""
from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile


_KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
_SAVE_KEY = re.compile(r'[A-Z_][A-Z0-9_]*\Z')


def load_env(path):
    """Load KEY=VALUE lines, preserving existing environment values."""
    path = Path(path)
    if not path.exists():
        return 0

    values = {}
    for number, raw_line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        key, separator, value = line.partition('=')
        key, value = key.strip(), value.strip()
        if not separator or not _KEY.fullmatch(key) or '\0' in value:
            raise ValueError(f'Linha inválida no arquivo .env: {number}')
        if value.startswith(('"', "'")) or value.endswith(('"', "'")):
            if len(value) < 2 or value[0] not in ('"', "'") or value[-1] != value[0]:
                raise ValueError(f'Linha inválida no arquivo .env: {number}')
            value = value[1:-1]
        values.setdefault(key, value)

    added = []
    try:
        for key, value in values.items():
            if key not in os.environ:
                os.environ[key] = value
                added.append(key)
    except Exception:
        for key in added:
            os.environ.pop(key, None)
        raise
    return len(added)


def save_env_value(path, key, value):
    """Atomically add, replace, or remove one uppercase .env setting."""
    if not isinstance(key, str) or not _SAVE_KEY.fullmatch(key):
        raise ValueError('Nome de configuração inválido.')
    if not isinstance(value, str) or any(char in value for char in ('\n', '\r', '\0')):
        raise ValueError('Valor de configuração inválido.')

    path = Path(path)
    if path.exists():
        with path.open('r', encoding='utf-8', newline='') as source:
            lines = source.readlines()
    else:
        lines = []
    matches = re.compile(r'^\s*' + re.escape(key) + r'\s*=')
    newline = '\r\n' if any(line.endswith('\r\n') for line in lines) else '\n'
    output, replaced = [], False
    for line in lines:
        if line.lstrip().startswith('#') or not matches.match(line):
            output.append(line)
        elif value and not replaced:
            ending = '\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
            output.append(f'{key}="{value}"{ending}')
            replaced = True
    if value and not replaced:
        if output and not output[-1].endswith(('\n', '\r')):
            output[-1] += newline
        output.append(f'{key}="{value}"{newline}')

    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', dir=path.parent,
                                         prefix='.' + path.name + '.', suffix='.tmp', delete=False) as target:
            temporary = Path(target.name)
            target.writelines(output)
        if os.name != 'nt':
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
