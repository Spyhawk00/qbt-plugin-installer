"""Academic Torrents: one broken detail page must not end the whole search,
and every request must have a timeout (December 2026 regression)."""

import http.client
import importlib.util
import io
import sys
import types
from pathlib import Path

import pytest

DB = b"""<?xml version="1.0"?>
<rss><channel>
<item><title>ImageNet one</title><description>first</description><infohash>aaa</infohash>
<size>100</size><link>https://academictorrents.com/details/aaa</link></item>
<item><title>ImageNet two</title><description>second</description><infohash>bbb</infohash>
<size>200</size><link>https://academictorrents.com/details/bbb</link></item>
<item><title>Something else</title><description>other</description><infohash>ccc</infohash>
<size>300</size><link>https://academictorrents.com/details/ccc</link></item>
</channel></rss>"""

TECH = (b"<tr><td>Mirrors</td><td>12 complete, 3 downloading</td></tr>"
        b"<tr><td>Added</td><td>2017-06-03 00:00:00</td></tr>")


@pytest.fixture
def load(monkeypatch, tmp_path):
    def make(responses):
        rows, calls = [], []
        printer = types.ModuleType('novaprinter')
        printer.prettyPrinter = rows.append
        printer.SearchResults = dict
        helpers = types.ModuleType('helpers')
        helpers.download_file = lambda url: url
        monkeypatch.setitem(sys.modules, 'novaprinter', printer)
        monkeypatch.setitem(sys.modules, 'helpers', helpers)
        path = Path(__file__).resolve().parents[1] / 'qbt_plugins' / 'academictorrents.py'
        spec = importlib.util.spec_from_file_location('tested_academictorrents', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.setitem(module.system_paths, sys.platform, str(tmp_path))
        monkeypatch.setattr(module, 'cache_path', tmp_path / 'qbit_plugins_data' / 'academic_cache.xml')

        def urlopen(req, timeout=None):
            assert timeout is not None, 'every request needs a timeout'
            calls.append(req.full_url)
            body = responses(req.full_url)
            if isinstance(body, Exception):
                raise body
            return io.BytesIO(body)

        monkeypatch.setattr(module.request, 'urlopen', urlopen)
        return module, module.academictorrents(), rows, calls
    return make


def test_broken_detail_page_keeps_the_other_results(load):
    def responses(url):
        if url.endswith('database.xml'):
            return DB
        if '/aaa/' in url:
            return http.client.IncompleteRead(b'')
        return TECH

    _, engine, rows, calls = load(responses)
    engine.search('imagenet')
    by_name = {row['name']: row for row in rows}
    assert set(by_name) == {'ImageNet one', 'ImageNet two'}
    assert by_name['ImageNet two']['seeds'] == 12
    assert by_name['ImageNet two']['leech'] == 3
    assert by_name['ImageNet two']['pub_date'] > 0
    assert by_name['ImageNet one']['seeds'] == -1
    assert by_name['ImageNet one']['pub_date'] == -1
    # The broken page was retried once.
    assert sum('/aaa/' in url for url in calls) == 2


def test_missing_added_date_is_not_fatal(load):
    def responses(url):
        return DB if url.endswith('database.xml') else b'<p>no table</p>'

    _, engine, rows, _ = load(responses)
    engine.search('imagenet')
    assert len(rows) == 2
    assert all(row['pub_date'] == -1 and row['seeds'] == -1 for row in rows)


def test_failed_catalogue_download_uses_stale_cache_or_returns_nothing(load):
    module, engine, rows, _ = load(lambda url: OSError('timed out'))
    engine.search('imagenet')
    assert rows == []

    module.cache_path.write_text('2000-01-01\n' + DB.decode(), encoding='utf-8')
    engine.search('imagenet')
    assert {row['name'] for row in rows} == {'ImageNet one', 'ImageNet two'}


def test_detail_pages_are_bounded(load):
    items = ''.join(
        f'<item><title>data {n}</title><description>x</description><infohash>h{n}</infohash>'
        f'<size>1</size><link>https://academictorrents.com/details/h{n}</link></item>'
        for n in range(150))
    db = f'<?xml version="1.0"?>\n<rss><channel>{items}</channel></rss>'.encode()

    module, engine, rows, calls = load(lambda url: db if url.endswith('database.xml') else TECH)
    engine.search('data')
    assert len(rows) == 150
    assert sum(url.endswith('/tech') for url in calls) == module.academictorrents._MAX_DETAILS
