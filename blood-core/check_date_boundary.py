"""Black-box Gregorian date boundary checks for the native Blood CLI."""
import datetime as dt
import subprocess
import sys

def valid_date(number):
    try:
        dt.date(number // 10000, number // 100 % 100, number % 100)
        return True
    except ValueError:
        return False

def expected(kind, active, expires, today):
    if not valid_date(today) or (active and expires != 0 and not valid_date(expires)):
        return None
    if not active:
        return "inactive"
    if expires and expires < today:
        return {"temporary": "expired-temporary", "hard": "review-hard"}.get(kind, "active")
    return "active"

def main(binary):
    cases = [
        (True, 20260230, 20261231), (True, 20261301, 20261231),
        (True, 20260431, 20261231), (True, 19000229, 20261231),
        (True, 20000229, 20261231), (True, 20240229, 20261231),
        (True, 20261231, 20261231), (True, 20270101, 20261231),
        (True, 0, 20261231), (True, 10101, 20261231),
        (True, 99991231, 20261231), (True, 100000101, 20261231),
        (True, 20261231, 0), (True, 20261231, 20260230),
        (False, 20260230, 20261231), (False, 0, 20261231),
        (False, 0, 0), (True, 20261200, 20261231),
    ]
    failures = []
    for kind in ("hard", "preference", "temporary", "hypothesis"):
        for active, expiry, today in cases:
            want = expected(kind, active, expiry, today)
            args = [binary, kind, str(active).lower(), str(expiry), str(today)]
            result = subprocess.run(args, capture_output=True, text=True, check=False)
            got = result.stdout.strip()
            if (want is None and (result.returncode == 0 or got)) or (
                want is not None and (result.returncode != 0 or got != want)
            ):
                failures.append((args[1:], want, result.returncode, got))
    if failures:
        for failure in failures:
            print(failure)
        print(f"{len(failures)} failures / {4 * len(cases)}")
        return 1
    print(f"{4 * len(cases)}/{4 * len(cases)} date-boundary cases passed")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
