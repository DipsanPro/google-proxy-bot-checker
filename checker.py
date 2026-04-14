#!/usr/bin/env python3
"""
Google Proxy Bot Detection Checker
===================================
Tests proxies against Google search to detect if they trigger
a bot/CAPTCHA warning. Classifies proxies as CLEAN, FLAGGED, or DEAD.

Usage:
    python checker.py                     # Use defaults
    python checker.py -f proxies.txt      # Custom input file
    python checker.py -t 100              # 100 concurrent threads
    python checker.py -timeout 15         # 15s timeout per proxy
    python checker.py --verbose           # Show detailed per-proxy results
    python checker.py --recheck flagged   # Recheck only flagged proxies
    python checker.py --csv               # Export results to CSV

Author: Proxy Checker Bot
Version: 1.0.0
"""

import argparse
import csv
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import List, Dict, Any

# Suppress only requests InsecureRequestWarning (we disable SSL verify for proxies)
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Import project modules
from proxy_parser import load_proxies, Proxy
from google_checker import check_proxy
from display import (
    ProgressBar, print_summary, print_verbose, print_header,
    print_info, print_warning, print_error, print_success, Colors
)


# Default configuration
DEFAULT_INPUT_FILE = "proxies.txt"
DEFAULT_THREADS = 50
DEFAULT_TIMEOUT = 10
RESULTS_DIR = "results"


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments using argparse."""
    parser = argparse.ArgumentParser(
        description="Google Proxy Bot Detection Checker - Test proxies against Google search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python checker.py                         Run with defaults
  python checker.py -f my_proxies.txt       Use custom proxy file
  python checker.py -t 100                  Use 100 threads
  python checker.py -timeout 15             Set 15s timeout
  python checker.py --verbose               Show per-proxy details
  python checker.py --recheck flagged       Recheck flagged proxies only
  python checker.py --csv                   Export results to CSV
        """
    )

    parser.add_argument(
        '-f', '--file',
        type=str,
        default=DEFAULT_INPUT_FILE,
        help=f'Path to proxy input file (default: {DEFAULT_INPUT_FILE})'
    )
    parser.add_argument(
        '-t', '--threads',
        type=int,
        default=DEFAULT_THREADS,
        help=f'Number of concurrent threads (default: {DEFAULT_THREADS})'
    )
    parser.add_argument(
        '-timeout',
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f'Request timeout in seconds per proxy (default: {DEFAULT_TIMEOUT})'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Show detailed per-proxy results'
    )
    parser.add_argument(
        '--recheck',
        type=str,
        choices=['flagged'],
        help='Recheck only proxies with the given status from a previous run'
    )
    parser.add_argument(
        '--csv',
        action='store_true',
        help='Export results to CSV file in results directory'
    )

    return parser.parse_args()


def save_results(clean: List[Proxy], flagged: List[Proxy], dead: List[Proxy],
                 results_dir: str):
    """
    Save categorized proxy results to text files in the results directory.
    
    Creates:
        clean_proxies.txt    - Proxies that passed without bot detection
        flagged_proxies.txt  - Proxies that triggered CAPTCHA/bot warning
        dead_proxies.txt     - Proxies that failed to connect
    """
    os.makedirs(results_dir, exist_ok=True)

    # Write clean proxies
    with open(os.path.join(results_dir, "clean_proxies.txt"), 'w', encoding='utf-8') as f:
        for p in clean:
            f.write(f"{p.raw}\n")

    # Write flagged proxies
    with open(os.path.join(results_dir, "flagged_proxies.txt"), 'w', encoding='utf-8') as f:
        for p in flagged:
            f.write(f"{p.raw}\n")

    # Write dead proxies
    with open(os.path.join(results_dir, "dead_proxies.txt"), 'w', encoding='utf-8') as f:
        for p in dead:
            f.write(f"{p.raw}\n")


def save_csv_results(results: List[Dict[str, Any]], results_dir: str):
    """
    Export all results to a CSV file.
    
    Columns: proxy, type, status, response_time_ms, reason, timestamp
    """
    os.makedirs(results_dir, exist_ok=True)
    csv_path = os.path.join(results_dir, "results.csv")

    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'proxy', 'type', 'status', 'response_time_ms', 'reason', 'timestamp'
        ])
        writer.writeheader()
        writer.writerows(results)

    return csv_path


def load_flagged_proxies(results_dir: str) -> List[Proxy]:
    """
    Load previously flagged proxies from results/flagged_proxies.txt for rechecking.
    Re-parses them into Proxy objects for re-testing.
    """
    from proxy_parser import parse_proxy_line

    flagged_path = os.path.join(results_dir, "flagged_proxies.txt")
    if not os.path.exists(flagged_path):
        print_error(f"No flagged proxies file found at: {flagged_path}")
        sys.exit(1)

    proxies = []
    with open(flagged_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                proxy = parse_proxy_line(line)
                if proxy:
                    proxies.append(proxy)

    if not proxies:
        print_error("No valid proxies found in flagged_proxies.txt")
        sys.exit(1)

    return proxies


def run_checker(proxies: List[Proxy], threads: int, timeout: int,
                verbose: bool) -> tuple:
    """
    Run the proxy checking process with multithreading.
    
    Uses ThreadPoolExecutor to test proxies concurrently.
    Handles graceful shutdown on Ctrl+C, saving partial results.
    
    Args:
        proxies: List of Proxy objects to test
        threads: Number of concurrent threads
        timeout: Request timeout per proxy
        verbose: Whether to print verbose per-proxy output
    
    Returns:
        Tuple of (clean_proxies, flagged_proxies, dead_proxies, all_results, elapsed_time)
    """
    clean: List[Proxy] = []
    flagged: List[Proxy] = []
    dead: List[Proxy] = []
    all_results: List[Dict[str, Any]] = []

    progress = ProgressBar(total=len(proxies), verbose=verbose)

    try:
        with ThreadPoolExecutor(max_workers=threads) as executor:
            # Submit all proxy checks to the thread pool
            future_to_proxy = {
                executor.submit(check_proxy, proxy, timeout, verbose): proxy
                for proxy in proxies
            }

            for future in as_completed(future_to_proxy):
                proxy = future_to_proxy[future]
                try:
                    status, response_time_ms, reason, http_code = future.result()

                    # Categorize the proxy
                    if status == 'clean':
                        clean.append(proxy)
                    elif status == 'flagged':
                        flagged.append(proxy)
                    else:
                        dead.append(proxy)

                    # Record result for CSV export
                    all_results.append({
                        'proxy': proxy.display,
                        'type': proxy.proxy_type,
                        'status': status,
                        'response_time_ms': round(response_time_ms, 1),
                        'reason': reason,
                        'timestamp': datetime.now().isoformat()
                    })

                    # Print verbose output if enabled
                    if verbose:
                        print_verbose(proxy.display, status, response_time_ms,
                                      reason, http_code)

                    # Update progress bar
                    progress.update(proxy.display, status, response_time_ms, reason)

                except Exception as e:
                    # Handle unexpected errors during proxy check
                    dead.append(proxy)
                    all_results.append({
                        'proxy': proxy.display,
                        'type': proxy.proxy_type,
                        'status': 'dead',
                        'response_time_ms': 0,
                        'reason': f'unexpected error: {type(e).__name__}',
                        'timestamp': datetime.now().isoformat()
                    })
                    progress.update(proxy.display, 'dead', 0, 'unexpected error')

    except KeyboardInterrupt:
        # Graceful handling of Ctrl+C - save partial results
        print(f"\n\n{Colors.YELLOW}⚠️  Interrupted by user. Saving partial results...{Colors.RESET}")
        progress.finish()

    elapsed = time.time() - progress.start_time
    progress.finish()

    return clean, flagged, dead, all_results, elapsed


def main():
    """Main entry point for the proxy checker."""
    args = parse_args()

    # Print header
    print_header("🔍 Google Proxy Bot Detection Checker")
    print_info(f"Version: 1.0.0")
    print()

    # Determine which proxies to test
    if args.recheck == 'flagged':
        print_info("Rechecking flagged proxies from previous run...")
        proxies = load_flagged_proxies(RESULTS_DIR)
        input_file = f"{RESULTS_DIR}/flagged_proxies.txt"
    else:
        input_file = args.file
        # Check if input file exists
        if not os.path.exists(input_file):
            print_error(f"Proxy file not found: {input_file}")
            print_info("Place your proxies in 'proxies.txt' or specify with -f flag")
            sys.exit(1)

        # Load and parse proxies
        print_info(f"Loading proxies from: {input_file}")
        try:
            proxies, type_dist = load_proxies(input_file)
        except ValueError as e:
            print_error(str(e))
            sys.exit(1)
        except FileNotFoundError:
            print_error(f"File not found: {input_file}")
            sys.exit(1)

        # Show proxy type distribution
        type_summary = ", ".join(f"{k.upper()}: {v}" for k, v in type_dist.items())
        print_info(f"Loaded {len(proxies)} unique proxies ({type_summary})")

    # Configuration summary
    print_info(f"Threads: {args.threads}")
    print_info(f"Timeout: {args.timeout}s per proxy")
    print_info(f"Verbose: {'Yes' if args.verbose else 'No'}")
    print()

    # Confirmation before starting
    total = len(proxies)
    print_info(f"Starting check of {total} proxies against Google...")
    print(f"{Colors.DIM}Press Ctrl+C to stop (partial results will be saved){Colors.RESET}\n")

    # Run the checker
    clean, flagged, dead, all_results, elapsed = run_checker(
        proxies, args.threads, args.timeout, args.verbose
    )

    # Print final summary
    print_summary(
        total=len(clean) + len(flagged) + len(dead),
        clean=len(clean),
        flagged=len(flagged),
        dead=len(dead),
        elapsed=elapsed,
        results_dir=RESULTS_DIR
    )

    # Save results to text files
    save_results(clean, flagged, dead, RESULTS_DIR)
    print_success(f"Results saved to {RESULTS_DIR}/")

    # Export to CSV if requested
    if args.csv and all_results:
        csv_path = save_csv_results(all_results, RESULTS_DIR)
        print_success(f"CSV exported to: {csv_path}")

    print()


if __name__ == "__main__":
    main()
