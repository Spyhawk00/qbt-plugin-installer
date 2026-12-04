# VERSION: 2.0
# AUTHORS: LightDestory (https://github.com/LightDestory) achernet (https://github.com/achernet)
#
# PATCHED local copy of LightDestory's academictorrents.py v1.4 (December
# 2026). Upstream fetched every matching torrent's detail page with no
# timeout, and a single page that broke off mid-read (IncompleteRead) or hung
# ended the whole search, dropping the rest of the results. Now each request
# has a timeout and one retry, a failed detail page only loses that row's
# seeds and date, at most _MAX_DETAILS detail pages are fetched (8 at a time),
# and a failed catalogue download falls back to the previous day's copy.
import concurrent.futures
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from urllib import request

from helpers import download_file
from novaprinter import prettyPrinter, SearchResults

DATABASE_URL = "https://academictorrents.com/database.xml"
home = str(Path.home())
system_paths = {
    "win32": f"{home}/AppData/Roaming",
    "linux": f"{home}/.local/share",
    "darwin": f"{home}/Library/Application Support",
}
cache_path = Path(f"{system_paths[sys.platform]}/qbit_plugins_data/academic_cache.xml")


class academictorrents(object):
    url = "https://academictorrents.com/"
    name = "AcademicTorrents"
    """ 
    ***TLDR; It is safer to force an 'all' research***
        AcademicTorrents categories are very specific
        qBittorrent does not provide enough categories to implement a good filtering.
    """
    supported_categories = {"all": "0"}

    _TIMEOUT = 15
    _DB_TIMEOUT = 60
    _WORKERS = 8
    _MAX_DETAILS = 100
    _UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0"

    def __init__(self, output=True):
        self.output = output
        self.filters = []

    def _torrent_filter(self, item) -> bool:
        title: str = item.findtext("title").lower()
        desc: str = item.findtext("description").lower()
        for f in self.filters:
            if f in title or f in desc:
                return True
        return False

    def _retrieve_database(self):
        folder_path = Path(f"{system_paths[sys.platform]}/qbit_plugins_data")
        folder_path.mkdir(parents=True, exist_ok=True)
        try:
            self._update_database_cache()
        except Exception as exc:  # pylint: disable=broad-exception-caught
            print(f"academictorrents: {exc}", file=sys.stderr)
            if not cache_path.exists():
                return None
        with open(cache_path, encoding="utf-8") as f:
            lines = f.readlines()[1:]
            return ET.fromstring("".join(lines))

    def _update_database_cache(self):
        if cache_path.exists():
            current_date = str(date.today())
            with open(cache_path, encoding="utf-8") as f:
                saved_date = f.readline().rstrip()
                if current_date == saved_date:
                    return
        db_local_text = self._fetch(DATABASE_URL, self._DB_TIMEOUT)
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(f"{str(date.today())}\n")
            f.write(db_local_text)

    def _fetch(self, url, timeout):
        """The page as text; one retry, then the error is raised."""
        req = request.Request(url, headers={"User-Agent": self._UA})
        for attempt in range(2):
            try:
                with request.urlopen(req, timeout=timeout) as resp:
                    return resp.read().decode("utf-8", "replace")
            except Exception:  # pylint: disable=broad-exception-caught
                if attempt:
                    raise
        return ""

    def resolve_search_result(self, torrent, details=True) -> SearchResults:
        data = {
            "link": f"{self.url}download/{torrent.findtext('infohash')}.torrent",
            "name": torrent.findtext("title"),
            "size": torrent.findtext("size"),
            "engine_url": self.url,
            "desc_link": torrent.findtext("link"),
            "seeds": -1,
            "leech": -1,
            "pub_date": -1,
        }
        if not details:
            return SearchResults(**data)
        try:
            torrent_desc = self._fetch(f"{data['desc_link']}/tech", self._TIMEOUT)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            print(f"academictorrents: {exc}", file=sys.stderr)
            return SearchResults(**data)
        peer_data = re.search(
            "<tr><td>Mirrors</td><td>(\\d+)\\s*complete,\\s*(\\d+)\\s*downloading",
            torrent_desc,
        )
        if peer_data:
            data["seeds"] = int(peer_data.group(1))
            data["leech"] = int(peer_data.group(2))
        added_date_data = re.search(
            "<tr><td>Added</td><td>([^<]+)</td></tr>", torrent_desc
        )
        if added_date_data:
            try:
                date_str = added_date_data.group(1)
                data["pub_date"] = int(datetime.fromisoformat(date_str).timestamp())
            except ValueError:
                pass
        return SearchResults(**data)

    def download_torrent(self, info):
        print(download_file(info))

    def search(self, what, cat="all"):
        self.filters = [f.lower() for f in re.split("%20|\\s", str(what))]
        db = self._retrieve_database()
        if db is None:
            return
        matches = [t for t in db.findall("channel/item") if self._torrent_filter(t)]
        with concurrent.futures.ThreadPoolExecutor(self._WORKERS) as executor:
            futures = [
                executor.submit(self.resolve_search_result, torrent, n < self._MAX_DETAILS)
                for n, torrent in enumerate(matches)
            ]
            for future in concurrent.futures.as_completed(futures):
                try:
                    result = future.result()
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    print(f"academictorrents: {exc}", file=sys.stderr)
                    continue
                if self.output:
                    prettyPrinter(result)
