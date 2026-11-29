"""Rules every bundled plugin must follow for qBittorrent to load it, checked
without running it."""

import ast
import re
import sys
from pathlib import Path

import pytest

PLUGINS = sorted((Path(__file__).resolve().parents[1] / 'qbt_plugins').glob('*.py'))
# What nova3 puts beside the engines; everything else must be the stdlib,
# since the installer no longer pip-installs anything.
FRAMEWORK = {'helpers', 'novaprinter'}


def parse(path):
    return ast.parse(path.read_text(encoding='utf-8'), filename=str(path))


@pytest.mark.parametrize('path', PLUGINS, ids=lambda p: p.name)
def test_version_header_is_the_first_line(path):
    first = path.read_text(encoding='utf-8').splitlines()[0]
    # qBittorrent reads only the start of this line.
    assert re.fullmatch(r'# VERSION: \d{1,2}\.\d{1,2}', first), first


@pytest.mark.parametrize('path', PLUGINS, ids=lambda p: p.name)
def test_class_is_named_after_the_file(path):
    classes = [node.name for node in parse(path).body if isinstance(node, ast.ClassDef)]
    assert path.stem in classes


@pytest.mark.parametrize('path', PLUGINS, ids=lambda p: p.name)
def test_imports_only_the_standard_library(path):
    imported = set()
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split('.')[0])
    assert imported - set(sys.stdlib_module_names) - FRAMEWORK == set()


@pytest.mark.parametrize('path', PLUGINS, ids=lambda p: p.name)
def test_every_urlopen_has_a_timeout(path):
    for node in ast.walk(parse(path)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, 'attr', None)
        if name == 'urlopen':
            assert any(k.arg == 'timeout' for k in node.keywords) or len(node.args) >= 3, \
                f'{path.name}:{node.lineno} urlopen() without a timeout'
