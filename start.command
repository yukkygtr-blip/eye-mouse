#!/bin/bash
# Sets up a private Python environment on the first run, then starts the tool.
cd "$(dirname "$0")" || exit 1

fail() {
  printf '\n%s\n' "$1"
  exit 1
}

if [ ! -f .venv/ready ]; then
  [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] || fail "This tool needs a Mac with Apple silicon (M1 or later)."
  [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 13 ] || fail "This tool needs macOS 13 or later."

  # The python3 that comes with macOS is too old, so it is not in this list.
  python=""
  for candidate in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 \
                   /usr/local/bin/python3 $(which -a python3 | grep -v '^/usr/bin/'); do
    if "$candidate" -c 'import sys, platform; sys.exit(not (sys.version_info >= (3, 10) and platform.machine() == "arm64"))' 2>/dev/null; then
      python="$candidate"
      break
    fi
  done
  [ -n "$python" ] || fail "Python 3.10 or later is required: https://www.python.org/downloads/"

  echo "Installing. This takes a few minutes the first time..."
  "$python" -m venv .venv &&
    .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt ||
    fail "Installation failed. Check the messages above and your internet connection, then open start.command again."
  echo ok > .venv/ready
fi

exec .venv/bin/python main.py "$@"
