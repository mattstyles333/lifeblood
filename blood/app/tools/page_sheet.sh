#!/bin/sh
# The real interface over the real scene at 1080x2340: page_sheet.sh <look> <page> [options], or all <look>. --help.
exec python3 "$(dirname "$0")/page_sheet.py" "$@"
