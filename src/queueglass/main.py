"""Launcher — starts the collector thread and the NiceGUI dashboard."""

import argparse
import os
import sys
import threading

from queueglass import getSlurmData, liveDashboard, parseData


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target", required=True, help="SSH target, e.g. user@cluster-hostname"
    )
    parser.add_argument("--cache-dir", default="cached")
    parser.add_argument(
        "--interval", type=int, default=getSlurmData.DEFAULT_INTERVAL
    )
    parser.add_argument("--days", type=int, default=getSlurmData.DEFAULT_DAYS)
    parser.add_argument(
        "--full-every", type=int, default=getSlurmData.DEFAULT_FULL_EVERY
    )
    parser.add_argument(
        "--timeout", type=int, default=getSlurmData.DEFAULT_TIMEOUT
    )
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--address", default="127.0.0.1")
    parser.add_argument(
        "--ssh-login",
        action="store_true",
        help="authenticate interactively first and keep a ControlMaster open",
    )
    args = parser.parse_args(argv)

    if args.ssh_login:
        try:
            getSlurmData.prime_ssh(args.target)
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(
            f"authenticated {args.target}; collector will reuse the ControlMaster",
            flush=True,
        )

    parseData.ensure_private_dir(args.cache_dir)
    stop = threading.Event()

    def run_collector():
        try:
            collector = getSlurmData.Collector(
                target=args.target,
                cache_dir=args.cache_dir,
                interval=args.interval,
                days=args.days,
                full_every=args.full_every,
                timeout=args.timeout,
            )
            collector.run(stop)
        except Exception as exc:  # noqa: BLE001
            print(f"collector stopped: {exc}", file=sys.stderr, flush=True)
            stop.set()

    collector_thread = threading.Thread(
        target=run_collector, name="collector", daemon=True
    )
    collector_thread.start()

    liveDashboard.configure(args.cache_dir)
    print(
        f"dashboard: {liveDashboard.dashboard_url(args.address, args.port)}",
        flush=True,
    )
    try:
        liveDashboard.run(host=args.address, port=args.port)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        collector_thread.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
