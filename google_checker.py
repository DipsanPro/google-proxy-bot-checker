"""
Google Checker Module
Core logic for testing proxies against Google search.
Detects bot/CAPTCHA warnings, unusual traffic pages, and connection failures.
"""

import random
import time
import re
from typing import Tuple, Optional

import requests
from requests.exceptions import ProxyError, ConnectionError, Timeout, RequestException

from user_agents import USER_AGENTS
from proxy_parser import Proxy


# Google search URL for testing
GOOGLE_SEARCH_URL = "https://www.google.com/search?q=test"

# Bot detection indicators - checked against page content and metadata
BOT_DETECTION_PATTERNS = [
    re.compile(r"unusual traffic", re.IGNORECASE),
    re.compile(r"captcha", re.IGNORECASE),
    re.compile(r"recaptcha", re.IGNORECASE),
    re.compile(r"automated requests", re.IGNORECASE),
    re.compile(r"robot", re.IGNORECASE),
    re.compile(r"verify you( |')re human", re.IGNORECASE),
    re.compile(r"prove you( |')re not a robot", re.IGNORECASE),
]

BOT_TITLE_PATTERNS = [
    re.compile(r"sorry", re.IGNORECASE),
    re.compile(r"blocked", re.IGNORECASE),
    re.compile(r"security check", re.IGNORECASE),
]


def check_proxy(proxy: Proxy, timeout: int = 10,
                verbose: bool = False) -> Tuple[str, float, str, int]:
    """
    Test a single proxy against Google search and classify the result.
    
    Args:
        proxy: Proxy object to test
        timeout: Request timeout in seconds
        verbose: Whether to print verbose output (used internally)
    
    Returns:
        Tuple of (status, response_time_ms, reason, http_status_code)
        - status: 'clean', 'flagged', or 'dead'
        - response_time_ms: Time taken in milliseconds (0 if dead)
        - reason: Description of detection reason (empty if clean/dead)
        - http_status_code: HTTP response code (0 if connection failed)
    
    Detection Logic:
        1. Send GET request to Google search through the proxy
        2. Check for URL redirect to /sorry/ (CAPTCHA redirect)
        3. Check HTTP status code 429 (Too Many Requests)
        4. Check page title for "Sorry" or "Blocked"
        5. Check page content for bot detection keywords
        6. If none match → proxy is CLEAN
    """
    start_time = time.time()
    
    # Random delay before request to avoid burst patterns
    time.sleep(random.uniform(0.1, 0.5))

    # Build proxy dict for requests library
    proxies_dict = {
        'http': proxy.proxy_url,
        'https': proxy.proxy_url,
    }

    # Pick a random User-Agent to appear as different browsers
    headers = {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
    }

    try:
        # Make the request through the proxy
        response = requests.get(
            GOOGLE_SEARCH_URL,
            proxies=proxies_dict,
            timeout=timeout,
            headers=headers,
            allow_redirects=True,  # Follow redirects to detect /sorry/ pages
            verify=False,  # Disable SSL verification for proxy compatibility
        )

        elapsed_ms = (time.time() - start_time) * 1000
        status_code = response.status_code

        # --- Detection checks ---

        # Check 1: URL redirect to /sorry/ (Google's CAPTCHA page)
        if '/sorry/' in response.url or 'sorry' in response.url.split('/')[-1]:
            return ('flagged', elapsed_ms, 'redirected to /sorry/ (CAPTCHA page)', status_code)

        # Check 2: HTTP 429 Too Many Requests
        if status_code == 429:
            return ('flagged', elapsed_ms, 'HTTP 429 Too Many Requests', status_code)

        # Check 3: Page title contains bot detection keywords
        title_match = _extract_title(response.text)
        if title_match:
            for pattern in BOT_TITLE_PATTERNS:
                if pattern.search(title_match):
                    return ('flagged', elapsed_ms, f'title contains "{title_match}"', status_code)

        # Check 4: Page content contains bot detection patterns
        for pattern in BOT_DETECTION_PATTERNS:
            if pattern.search(response.text):
                # Extract a short reason from the matched text
                match = pattern.search(response.text)
                snippet = match.group(0)[:40] if match else "bot detection"
                return ('flagged', elapsed_ms, snippet, status_code)

        # Check 5: Very short response might indicate a block page
        # (Google normally returns a full page)
        if len(response.text) < 500 and status_code == 200:
            # Could be a minimal block page - check more carefully
            if any(kw in response.text.lower() for kw in ['blocked', 'denied', 'error']):
                return ('flagged', elapsed_ms, 'suspicious short response', status_code)

        # No detection → proxy is clean
        return ('clean', elapsed_ms, '', status_code)

    except (ProxyError, ConnectionError) as e:
        # Proxy is unreachable or refused connection
        return ('dead', 0, f'connection failed: {type(e).__name__}', 0)

    except Timeout:
        # Proxy didn't respond in time
        return ('dead', 0, 'timeout', 0)

    except RequestException as e:
        # Other request-level errors
        return ('dead', 0, f'request error: {type(e).__name__}', 0)

    except Exception as e:
        # Catch-all for unexpected errors
        return ('dead', 0, f'error: {type(e).__name__}', 0)


def _extract_title(html: str) -> Optional[str]:
    """Extract the <title> tag content from HTML response."""
    match = re.search(r'<title[^>]*>([^<]+)</title>', html, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None
