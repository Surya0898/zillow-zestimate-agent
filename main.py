"""
main.py
-------
Command-line entry point for the Zillow Zestimate Agent.

Usage:
    python main.py "1401 Ivywood Dr, Springfield, IL 62704"
    python main.py "19 Pinehurst Dr, Springfield, IL 62704" -v
"""

import argparse
import logging

from zillow_agent import ZillowEstimateAgent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


def main():
    parser = argparse.ArgumentParser(
        description="Fetch the current Zillow Zestimate for a US property address."
    )
    parser.add_argument(
        "address",
        nargs="?",
        default=None,
        help='Full US property address e.g. "1401 Ivywood Dr, Springfield, IL 62704"',
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show detailed logs for each strategy attempted",
    )
    args = parser.parse_args()

    if not args.address:
        parser.print_help()
        return

    agent = ZillowEstimateAgent(verbose=args.verbose)

    print(f"\n{'─' * 60}")
    print(f"Address  : {args.address}")
    try:
        result = agent.get_zestimate(args.address)
        print(f"Zestimate: {result['formatted']}")
        print(f"Source   : {result['source']}")
    except ValueError as e:
        print(f"  {e}")
    print(f"{'─' * 60}\n")


if __name__ == "__main__":
    main()
