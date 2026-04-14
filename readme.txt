GOOGLE PROXY BOT DETECTION CHECKER
===================================

Overview
--------
This tool checks a list of proxies by sending a Google search request through
each proxy. It classifies proxies as:
- CLEAN   (works and does not trigger bot detection)
- FLAGGED (works but triggers CAPTCHA/bot warning)
- DEAD    (failed to connect or timed out)

Features
--------
- Multithreaded checking for speed
- Supports http, https, socks4, socks5 proxies
- Random User-Agent rotation
- Verbose mode for per-proxy details
- Recheck only flagged proxies
- Export results to CSV

Requirements
------------
- Python 3.8+
- See requirements.txt for dependencies

Install
-------
1) Create and activate a virtual environment (optional)
2) Install dependencies:
   pip install -r requirements.txt

Usage
-----
Run with defaults:
  python checker.py

Common options:
  python checker.py -f proxies.txt
  python checker.py -t 100
  python checker.py -timeout 15
  python checker.py --verbose
  python checker.py --recheck flagged
  python checker.py --csv

Proxy Formats
-------------
The input file supports these formats (one per line):
- ip:port
- ip:port:user:pass
- protocol://ip:port
- protocol://ip:port:user:pass

Examples:
  192.168.1.1:8080
  192.168.1.1:8080:user:pass
  http://192.168.1.1:8080
  socks5://192.168.1.1:1080:user:pass

Output
------
Results are saved under the results/ directory:
- clean_proxies.txt
- flagged_proxies.txt
- dead_proxies.txt
- results.csv (only if --csv is used)

Notes
-----
- Some proxies may be marked FLAGGED due to Google rate limits.
- Timeout and thread count can be tuned based on your proxy quality and CPU.
- SSL verification is disabled for proxy compatibility.

Disclaimer
----------
Use this tool responsibly and in accordance with Google and network policies.
