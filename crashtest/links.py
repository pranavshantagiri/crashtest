"""Check a page's links in parallel, gently (at most MAX_LINKS requests)."""
import http.client
import socket
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from .safety import is_public_host

MAX_LINKS = 25
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 CrashTest/2.0")
# Codes that usually mean "we don't talk to scripts", not "this page is gone".
AMBIGUOUS = {400, 401, 403, 405, 406, 429, 999}


def _status(url: str) -> int | str | None:
    """HTTP status, or "not found" if the site doesn't exist. None if we can't tell:
    a slow or fussy server is not proof that a link is broken."""
    status = _try(url)
    if status is None or isinstance(status, int) and status >= 500:
        time.sleep(1)
        status = _try(url)
    return status


def _try(url: str) -> int | str | None:
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                return resp.status
        except urllib.error.HTTPError as err:
            if method == "HEAD" and err.code in (400, 403, 404, 405, 501):
                continue  # some servers reject HEAD: try GET once
            return err.code
        except urllib.error.URLError as err:
            return "site not found" if isinstance(err.reason, socket.gaierror) else None
        except (OSError, ValueError, ssl.SSLError, http.client.HTTPException):
            return None
    return None


def check(found: list[dict], page_url: str) -> dict:
    page_host = urlsplit(page_url).hostname or ""
    page_is_local = not is_public_host(page_host) if page_host else False
    same = [l for l in found if l.get("sameOrigin")]
    other = [l for l in found if not l.get("sameOrigin")]
    # Mostly the site's own pages, plus a few external ones.
    chosen = (same[:MAX_LINKS - 5] + other[:5])[:MAX_LINKS]
    if len(chosen) < MAX_LINKS:
        chosen += [l for l in same + other if l not in chosen][:MAX_LINKS - len(chosen)]
    # Never let a public page make us probe private addresses.
    if not page_is_local:
        chosen = [l for l in chosen if is_public_host(urlsplit(l["url"]).hostname or "")]

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda l: _status(l["url"]), chosen))

    broken, unverified = [], 0
    for link, status in zip(chosen, statuses):
        if status is None or status in AMBIGUOUS:
            unverified += 1
        elif not isinstance(status, int) or status >= 400:
            broken.append({"url": link["url"], "text": link["text"], "status": status})
    return {"found": len(found), "checked": len(chosen), "broken": broken, "unverified": unverified}
