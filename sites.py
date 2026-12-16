from urllib.parse import urlparse


def site_kind(url: str) -> str:
    """Returns 'grab', 'geniuspos' or 'generic' based on the hostname."""
    host = (urlparse(url or "").hostname or "").lower()
    if host == "grab.com" or host.endswith(".grab.com"):
        return "grab"
    if host == "geniuspos.com.my" or host.endswith(".geniuspos.com.my"):
        return "geniuspos"
    return "generic"


def origin_of(url: str) -> str:
    p = urlparse(url or "")
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}/"
    return ""
