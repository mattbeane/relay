#!/usr/bin/env python3
"""Run Relay directly from a checkout, without installing packages."""
import sys

if sys.version_info < (3, 10):
    sys.exit("Relay needs Python 3.10 or newer.")

from relay_app.cli import main

if __name__ == "__main__":
    sys.exit(main())
