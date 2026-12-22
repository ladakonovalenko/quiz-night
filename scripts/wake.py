"""Wakes the API before a game and waits until it answers (audit A-06).

A free Render web service sleeps after 15 minutes without traffic and needs about a
minute to start. Run this 3-5 minutes before the evening, so the first team does not
wait on a loading page:

    python scripts/wake.py --api https://<your-service>.onrender.com

Exit code 0 = the API answered /health with status "ok"; 1 = it did not within --timeout.
Requires: httpx (in backend/requirements-dev.txt).
"""

import argparse
import sys
import time

import httpx


def wake(
    client: httpx.Client, api: str, timeout: float, interval: float, sleep=time.sleep
) -> float | None:
    """Polls GET /health until it says ok. Returns the seconds it took, or None on timeout."""
    started = time.monotonic()
    attempt = 0
    while True:
        attempt += 1
        elapsed = time.monotonic() - started
        try:
            response = client.get(f"{api}/health", timeout=15)
            if response.status_code == 200 and response.json().get("status") == "ok":
                return elapsed
            print(f"  [{elapsed:5.1f} s] attempt {attempt}: HTTP {response.status_code}, waiting…")
        except (httpx.HTTPError, ValueError) as error:
            print(f"  [{elapsed:5.1f} s] attempt {attempt}: {type(error).__name__}, waiting…")
        if time.monotonic() - started + interval > timeout:
            return None
        sleep(interval)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8000", help="API base URL")
    parser.add_argument(
        "--timeout", type=float, default=180, help="give up after this many seconds"
    )
    parser.add_argument("--interval", type=float, default=5, help="seconds between attempts")
    args = parser.parse_args()
    api = args.api.rstrip("/")

    print(f"Waking {api} …")
    with httpx.Client(follow_redirects=True) as client:
        took = wake(client, api, args.timeout, args.interval)
    if took is None:
        print(
            f"FAILED: no healthy answer in {args.timeout:.0f} s. "
            "Check the Render dashboard (Logs, Events)."
        )
        return 1
    print(f"OK: the API is awake ({took:.1f} s). Open the host page now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
