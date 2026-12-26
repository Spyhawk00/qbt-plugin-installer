# VERSION: 2.3
# AUTHORS: BurningMop (burning.mop@yandex.com)
#
# PATCHED for this installer (v2.3), rewritten from upstream v1.3:
#   * v2.3: the HTML results page now asks for JavaScript and cookies, so every
#     search returned nothing. Results come from the JSON search instead, the
#     interface the site publishes for download tools (therarbg.com/prowlarr/).
#   * Upstream spawned a new thread every 0.5 s until some page reported no
#     "next" link, and every thread fetched one detail page per result row,
#     serially. A popular query fanned out into hundreds of requests. Pages
#     are now capped at _MAX_PAGES and fetched in parallel, one request each.
#   * The magnet lives only on the detail page, so `link` is the detail page
#     and download_torrent() resolves the magnet when the user picks a result
#     (the same approach the TorrentGalaxy plugin uses).
#   * v2.1: every request has a timeout, and the query is URL-encoded so '#',
#     '?' or '/' can't cut the search URL short.

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

from novaprinter import prettyPrinter


class therarbg:
    url = 'https://therarbg.com'
    name = 'The RarBg'
    supported_categories = {
        'all': 'All',
        'movies': 'Movies',
        'tv': 'TV',
        'music': 'Music',
        'games': 'Games',
        'anime': 'Anime',
        'software': 'Apps',
    }

    _MAX_PAGES = 3
    _PAGE = 50
    _TIMEOUT = 15
    _UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0'

    _MAGNET_RE = re.compile(r'href="(magnet:\?[^"]+)"')

    def _page_url(self, what, cat, page):
        if cat == 'All':
            return f'{self.url}/get-posts/order:-se:keywords:{what}/?format=json&page={page}'
        return f'{self.url}/get-posts/order:-se:category:{cat}:keywords:{what}/?format=json&page={page}'

    def _fetch(self, url):
        try:
            req = Request(url, headers={'User-Agent': self._UA})
            with urlopen(req, timeout=self._TIMEOUT) as resp:
                return resp.read().decode('utf-8', 'replace')
        except Exception as exc:  # pylint: disable=broad-exception-caught
            print(f'therarbg: {exc}', file=sys.stderr)
            return ''

    def _results(self, body):
        if not body:  # _fetch() has reported why
            return []
        try:
            return json.loads(body)['results']
        except (ValueError, KeyError, TypeError) as exc:
            print(f'therarbg: unexpected search response: {exc!r}', file=sys.stderr)
            return []

    def _print(self, item):
        # n=name c=category s=bytes se=seeders le=leechers a=added (Unix time)
        desc_link = f"{self.url}/post-detail/{item['pk']}/trb/"
        category = item.get('c')
        prettyPrinter({
            'engine_url': self.url,
            'name': f"{item['n']} ({category})" if category else item['n'],
            'desc_link': desc_link,
            'link': desc_link,
            'size': item.get('s', -1),
            'seeds': item.get('se', -1),
            'leech': item.get('le', -1),
            'pub_date': item.get('a', -1),
        })

    def search(self, what, cat='all'):
        category = self.supported_categories.get(cat, 'All')
        what = quote(unquote(what).strip(), safe='').replace('%20', '+')
        urls = [self._page_url(what, category, p) for p in range(1, self._MAX_PAGES + 1)]

        with ThreadPoolExecutor(len(urls)) as pool:
            pages = list(pool.map(self._fetch, urls))

        seen = set()
        for body in pages:
            results = self._results(body)
            for item in results:
                try:
                    if item['pk'] not in seen:
                        seen.add(item['pk'])
                        self._print(item)
                except Exception:  # pylint: disable=broad-exception-caught
                    continue
            # A short page is the last one.
            if len(results) < self._PAGE:
                break

    def download_torrent(self, info):
        match = self._MAGNET_RE.search(self._fetch(info))
        if not match:
            raise ValueError('No magnet link found on: ' + info)
        print(unescape(match.group(1)) + ' ' + info)
