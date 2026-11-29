# VERSION: 2.1
# AUTHORS: ALAA_BRAHIM, phlexis96 (original); patched for this installer
#
# Anime Tosho's JSON feed. Anime Tosho indexes Nyaa, nekoBT and others, so it
# finds releases (batches, BD rips) the single-site engines do not.
#
# Upstream (Phlexis96's v1.21) queried feed.animetosho.xyz, which now answers
# every request with a 308 redirect to feed.animetosho.net, and
# feed.animetosho.org does not answer at all. This copy goes straight to
# .net. Results carry a magnet link, seeds, leechers, size and date.
#
# Verified working: October 2026 ("naruto": 75 results in ~2 s).
#
# v2.1: the feed request has a timeout, and one malformed result no longer
# ends the list.

import json
import sys
import urllib.parse
from urllib.request import Request, urlopen

try:
    from novaprinter import prettyPrinter
    from helpers import download_file
except ImportError:
    pass


class animetosho:
    url = 'https://animetosho.net'
    name = 'Anime Tosho'
    supported_categories = {
        'all': 'all',
        'anime': 'anime',
    }

    FEED = 'https://feed.animetosho.net/json?q='
    _TIMEOUT = 15
    _UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0'

    def download_torrent(self, info):
        print(download_file(info))

    def search(self, what, cat='all'):
        query = urllib.parse.quote_plus(urllib.parse.unquote_plus(what))
        try:
            req = Request(self.FEED + query, headers={'User-Agent': self._UA})
            with urlopen(req, timeout=self._TIMEOUT) as resp:
                results = json.loads(resp.read().decode('utf-8', 'replace'))
        except Exception as exc:  # pylint: disable=broad-exception-caught
            print('animetosho: %s' % exc, file=sys.stderr)
            return
        if not isinstance(results, list):
            return

        for result in results:
            try:
                link = result.get('magnet_uri') or result.get('torrent_url')
                if not link:
                    continue
                seeds = result.get('seeders')
                leech = result.get('leechers')
                size = result.get('total_size')
                stamp = result.get('timestamp')
                prettyPrinter({
                    'engine_url': self.url,
                    'link': link,
                    'name': result.get('title') or result.get('torrent_name') or 'Unknown',
                    'size': '%s B' % size if size is not None else '-1',
                    'seeds': -1 if seeds is None else seeds,
                    'leech': -1 if leech is None else leech,
                    'desc_link': result.get('link', ''),
                    'pub_date': int(stamp) if stamp is not None else -1,
                })
            # A '|' in a field (novaprinter refuses it), a non-numeric
            # timestamp or a non-dict entry: skip just this result.
            except (ValueError, TypeError, AttributeError):
                continue
