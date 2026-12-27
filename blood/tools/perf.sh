#!/bin/sh
# The performance table of this tree, or before/after with --base <tree>. --help.
exec nice -n 12 python3 "$(dirname "$0")/perf.py" "$@"
