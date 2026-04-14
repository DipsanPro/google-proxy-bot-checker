"""
Proxy Parser Module
Handles reading, parsing, validation, and deduplication of proxy lists.
Supports multiple formats: ip:port, ip:port:user:pass, protocol://ip:port
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Set, Tuple


@dataclass
class Proxy:
    """Represents a single proxy with all parsed components."""
    host: str
    port: int
    proxy_type: str  # http, https, socks4, socks5
    username: Optional[str] = None
    password: Optional[str] = None
    raw: str = ""  # Original string for output

    @property
    def proxy_url(self) -> str:
        """Build the full proxy URL for use with requests library."""
        if self.username and self.password:
            return f"{self.proxy_type}://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"{self.proxy_type}://{self.host}:{self.port}"

    @property
    def display(self) -> str:
        """Short display format: host:port"""
        return f"{self.host}:{self.port}"


# Regex patterns for proxy format detection
# Matches: ip:port, hostname:port
_SIMPLE_PATTERN = re.compile(
    r'^([a-zA-Z0-9.-]+):(\d{1,5})$'
)
# Matches: ip:port:user:pass or hostname:port:user:pass
# Username allows alphanumerics, hyphens, underscores (common in residential proxy usernames)
_AUTH_PATTERN = re.compile(
    r'^([a-zA-Z0-9.-]+):(\d{1,5}):([a-zA-Z0-9_-]+):(.+)$'
)
# Matches: protocol://ip:port or protocol://ip:port:user:pass
_URL_PATTERN = re.compile(
    r'^(https?|socks4|socks5)://([a-zA-Z0-9.-]+):(\d{1,5})(?::([a-zA-Z0-9_-]+):(.+))?$'
)

SUPPORTED_TYPES = {'http', 'https', 'socks4', 'socks5'}


def parse_proxy_line(line: str) -> Optional[Proxy]:
    """
    Parse a single proxy line into a Proxy object.
    
    Supported formats:
      - 192.168.1.1:8080           (defaults to http)
      - 192.168.1.1:8080:user:pass
      - http://192.168.1.1:8080
      - socks5://192.168.1.1:1080:user:pass
    
    Returns Proxy object on success, None on failure.
    """
    line = line.strip()
    if not line or line.startswith('#'):
        return None

    # Try URL-style pattern first (most specific)
    url_match = _URL_PATTERN.match(line)
    if url_match:
        proto, host, port, user, passwd = url_match.groups()
        port_int = int(port)
        if port_int < 1 or port_int > 65535:
            return None
        proxy_type = proto.lower()
        if proxy_type not in SUPPORTED_TYPES:
            return None
        return Proxy(
            host=host,
            port=port_int,
            proxy_type=proxy_type,
            username=user,
            password=passwd,
            raw=line
        )

    # Try auth pattern (ip:port:user:pass)
    auth_match = _AUTH_PATTERN.match(line)
    if auth_match:
        host, port, user, passwd = auth_match.groups()
        port_int = int(port)
        if port_int < 1 or port_int > 65535:
            return None
        return Proxy(
            host=host,
            port=port_int,
            proxy_type='http',  # Default to http when no protocol specified
            username=user,
            password=passwd,
            raw=line
        )

    # Try simple pattern (ip:port)
    simple_match = _SIMPLE_PATTERN.match(line)
    if simple_match:
        host, port = simple_match.groups()
        port_int = int(port)
        if port_int < 1 or port_int > 65535:
            return None
        return Proxy(
            host=host,
            port=port_int,
            proxy_type='http',  # Default to http when no protocol specified
            raw=line
        )

    return None


def detect_proxy_types(proxies: List[Proxy]) -> dict:
    """
    Analyze a list of proxies and count how many of each type exist.
    Returns a dict like {'http': 100, 'https': 50, 'socks5': 30}.
    """
    counts = {}
    for p in proxies:
        counts[p.proxy_type] = counts.get(p.proxy_type, 0) + 1
    return counts


def load_proxies(filepath: str) -> Tuple[List[Proxy], dict]:
    """
    Load proxies from a file, parse them, remove duplicates, and return.
    
    Returns:
        Tuple of (list of Proxy objects, type distribution dict)
        
    Raises:
        FileNotFoundError: If the proxy file doesn't exist
        ValueError: If no valid proxies found
    """
    seen: Set[Tuple[str, int, str, Optional[str]]] = set()  # Track (host, port, type, username) for dedup
    proxies: List[Proxy] = []
    skipped = 0

    with open(filepath, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue

            proxy = parse_proxy_line(line)
            if proxy is None:
                skipped += 1
                continue

            # Deduplicate by (host, port, type, username) — username matters for residential proxies
            key = (proxy.host, proxy.port, proxy.proxy_type, proxy.username)
            if key in seen:
                skipped += 1
                continue

            seen.add(key)
            proxies.append(proxy)

    if not proxies:
        raise ValueError(f"No valid proxies found in '{filepath}'. "
                         f"Skipped {skipped} invalid lines.")

    type_dist = detect_proxy_types(proxies)
    return proxies, type_dist
