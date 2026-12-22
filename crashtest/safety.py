"""URL checks. Audience submissions may only point at public websites,
never at this laptop or the local network."""
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeUrl(ValueError):
    pass


def normalise(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise UnsafeUrl("Please enter a website address.")
    if len(url) > 300:
        raise UnsafeUrl("That address is too long.")
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeUrl("Only http and https websites can be tested.")
    host = parts.hostname or ""
    if host != "localhost" and "." not in host.strip(".") and ":" not in host:
        raise UnsafeUrl("That doesn't look like a website address.")
    if parts.username or parts.password:
        raise UnsafeUrl("Addresses with passwords are not allowed.")
    return url


def is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified):
            return False
    return True


def check_public(raw: str) -> str:
    """Normalise a submitted URL and make sure it resolves to a public address."""
    url = normalise(raw)
    host = urlsplit(url).hostname
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".localhost"):
        raise UnsafeUrl("Local addresses can't be submitted.")
    if not is_public_host(host):
        raise UnsafeUrl("That website couldn't be found (or isn't public).")
    return url
