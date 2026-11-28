#!/bin/zsh
cd -- "$(dirname -- "$0")" || exit 1
if [[ -x .venv/bin/python ]]; then
  .venv/bin/python server.py --open
else
  python3 server.py --open
fi
result=$?
if [[ $result != 0 ]]; then
  read -r '?Press Return to close.'
fi
exit $result
