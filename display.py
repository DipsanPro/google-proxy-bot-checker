"""
Display Module
Handles all terminal output: progress bar, colorized results, summaries, and formatting.
Uses colorama for cross-platform colored terminal output.
"""

import time
import sys
from typing import Optional

from colorama import init, Fore, Back, Style

# Initialize colorama for Windows compatibility
init(autoreset=True)


class Colors:
    """Convenience wrapper for colorama color codes."""
    GREEN = Fore.GREEN
    RED = Fore.RED
    YELLOW = Fore.YELLOW
    CYAN = Fore.CYAN
    MAGENTA = Fore.MAGENTA
    WHITE = Fore.WHITE
    DIM = Fore.LIGHTBLACK_EX
    BOLD = Style.BRIGHT
    RESET = Style.RESET_ALL


def colorize(text: str, color: str) -> str:
    """Wrap text with color codes."""
    return f"{color}{text}{Colors.RESET}"


def format_time(seconds: float) -> str:
    """Format seconds into human-readable duration: 'Xm Ys' or 'Xs'."""
    if seconds < 60:
        return f"{seconds:.0f}s"
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes}m {secs}s"


def format_percentage(count: int, total: int) -> str:
    """Calculate and format percentage."""
    if total == 0:
        return "0%"
    pct = (count / total) * 100
    return f"{pct:.0f}%"


class ProgressBar:
    """
    Real-time progress display for proxy checking.
    Updates in-place using carriage returns for a live-updating terminal output.
    """

    def __init__(self, total: int, verbose: bool = False):
        self.total = total
        self.tested = 0
        self.clean = 0
        self.flagged = 0
        self.dead = 0
        self.verbose = verbose
        self.start_time = time.time()
        self.last_update = 0  # Throttle updates to avoid flicker

    def update(self, proxy_display: str, status: str, response_time_ms: float,
               reason: str = ""):
        """
        Update progress after testing a single proxy.
        
        Args:
            proxy_display: Display string for the proxy (e.g. "1.2.3.4:8080")
            status: One of 'clean', 'flagged', 'dead'
            response_time_ms: Response time in milliseconds (or None for timeout)
            reason: Detection reason for flagged proxies
        """
        # Increment counters
        self.tested += 1
        if status == 'clean':
            self.clean += 1
        elif status == 'flagged':
            self.flagged += 1
        elif status == 'dead':
            self.dead += 1

        # Build status line
        status_tag = self._build_status_tag(proxy_display, status, response_time_ms, reason)

        # Calculate timing info
        elapsed = time.time() - self.start_time
        remaining = self._estimate_remaining(elapsed)

        # Build the progress bar
        bar_width = 30
        if self.total > 0:
            filled = int(bar_width * self.tested / self.total)
        else:
            filled = 0
        bar = '█' * filled + '░' * (bar_width - filled)

        # Counters display
        counts = (f"{Colors.GREEN}✅{self.clean}{Colors.RESET} | "
                  f"{Colors.YELLOW}⚠️ {self.flagged}{Colors.RESET} | "
                  f"{Colors.RED}❌{self.dead}{Colors.RESET}")

        # Time display
        time_display = (f"⏱️ {format_time(elapsed)}"
                        f" | ETA: {format_time(remaining) if remaining > 0 else '--'}")

        # Build full line
        line = (f"\r{Colors.BOLD}[{self.tested}/{self.total}]{Colors.RESET} "
                f"{Colors.DIM}{bar}{Colors.RESET} "
                f"({counts}) "
                f"{time_display}    \n"  # Newline so status lines stack
                f"{status_tag}")

        # Write to terminal (carriage return to overwrite)
        sys.stdout.write(f"\r{' ' * 120}\r")  # Clear line
        sys.stdout.write(status_tag + "  ")  # Status on its own line
        sys.stdout.write(f"\r{Colors.BOLD}[{self.tested}/{self.total}]{Colors.RESET} ")
        sys.stdout.write(f"{Colors.DIM}{bar}{Colors.RESET} ")
        sys.stdout.write(f"({counts}) ")
        sys.stdout.write(f"{time_display}    ")
        sys.stdout.flush()

        self.last_update = time.time()

    def _build_status_tag(self, proxy_display: str, status: str,
                          response_time_ms: float, reason: str = "") -> str:
        """Build the colored status tag for a single proxy result."""
        time_str = f"{response_time_ms:.0f}ms" if response_time_ms else "timeout"

        if status == 'clean':
            return (f"\n{Colors.GREEN}[CLEAN]   ✅ {proxy_display} ({time_str}){Colors.RESET}")
        elif status == 'flagged':
            reason_str = f" - Reason: {reason}" if reason else ""
            return (f"\n{Colors.YELLOW}[FLAGGED] ⚠️  {proxy_display} ({time_str}){reason_str}{Colors.RESET}")
        else:  # dead
            return (f"\n{Colors.RED}[DEAD]    ❌ {proxy_display} ({time_str}){Colors.RESET}")

    def _estimate_remaining(self, elapsed: float) -> float:
        """Estimate remaining time based on current average speed."""
        if self.tested == 0:
            return 0
        avg_per_proxy = elapsed / self.tested
        remaining_proxies = self.total - self.tested
        return avg_per_proxy * remaining_proxies

    def finish(self):
        """Print final newline after progress bar completes."""
        sys.stdout.write("\n")
        sys.stdout.flush()


def print_summary(total: int, clean: int, flagged: int, dead: int,
                  elapsed: float, results_dir: str):
    """
    Print the final summary box after all proxies are tested.
    """
    width = 44
    border = "═" * width

    print(f"\n{Colors.BOLD}{Colors.CYAN}{border}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.CYAN}  📊 Proxy Test Results{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.CYAN}{border}{Colors.RESET}")
    print(f"{Colors.WHITE}  Total Tested:  {total}{Colors.RESET}")

    # Clean
    clean_pct = format_percentage(clean, total)
    print(f"  {Colors.GREEN}✅ Clean:{Colors.RESET}     {clean:>6} ({clean_pct}){Colors.RESET}")

    # Flagged
    flagged_pct = format_percentage(flagged, total)
    print(f"  {Colors.YELLOW}⚠️  Flagged:{Colors.RESET}   {flagged:>6} ({flagged_pct}){Colors.RESET}")

    # Dead
    dead_pct = format_percentage(dead, total)
    print(f"  {Colors.RED}❌ Dead:{Colors.RESET}      {dead:>6} ({dead_pct}){Colors.RESET}")

    print(f"  {Colors.WHITE}⏱️  Time:{Colors.RESET}       {format_time(elapsed)}{Colors.RESET}")
    print(f"  {Colors.WHITE}📁 Results:{Colors.RESET}     {results_dir}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.CYAN}{border}{Colors.RESET}")


def print_verbose(proxy_display: str, status: str, response_time_ms: float,
                  reason: str = "", response_code: int = 0):
    """Print detailed per-proxy verbose output."""
    time_str = f"{response_time_ms:.0f}ms" if response_time_ms else "N/A"

    print(f"\n{Colors.DIM}{'─' * 50}{Colors.RESET}")
    print(f"  Proxy:     {proxy_display}")
    print(f"  Status:    {status.upper()}")
    print(f"  Time:      {time_str}")
    if response_code:
        print(f"  HTTP Code: {response_code}")
    if reason:
        print(f"  Reason:    {reason}")
    print(f"{Colors.DIM}{'─' * 50}{Colors.RESET}")


def print_header(text: str):
    """Print a section header."""
    width = 50
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'═' * width}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.CYAN}  {text}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'═' * width}{Colors.RESET}")


def print_info(message: str):
    """Print an info message."""
    print(f"{Colors.CYAN}ℹ️  {message}{Colors.RESET}")


def print_warning(message: str):
    """Print a warning message."""
    print(f"{Colors.YELLOW}⚠️  {message}{Colors.RESET}")


def print_error(message: str):
    """Print an error message."""
    print(f"{Colors.RED}❌ {message}{Colors.RESET}")


def print_success(message: str):
    """Print a success message."""
    print(f"{Colors.GREEN}✅ {message}{Colors.RESET}")
