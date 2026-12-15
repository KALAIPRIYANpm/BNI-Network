#!/bin/bash
# Double-click this file to start the platform on your Mac.
# First time: right-click > Open (macOS asks to confirm files downloaded from the internet).
# First run installs everything and loads demo data (needs internet, about 1 minute).

cd "$(dirname "$0")/backend" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "  Python is not installed. Download it from https://www.python.org/downloads/"
  echo "  then double-click this file again."
  read -r -p "Press Enter to close..."
  exit 1
fi

if [ ! -f ".venv/bin/activate" ]; then
  echo "Setting up for the first time..."
  python3 -m venv .venv
fi
source .venv/bin/activate

echo "Installing / checking requirements..."
if ! python -m pip install -q -r requirements.txt; then
  echo "Could not install requirements. Check your internet connection."
  read -r -p "Press Enter to close..."
  exit 1
fi

export SECRET_KEY=local-dev-key-change-in-production
export OTP_DEV_MODE=1
PORT=5055   # 5000 is often used by macOS AirPlay

if [ ! -f "instance/network.db" ]; then
  echo "Loading demo data..."
  flask --app wsgi seed-demo
fi

echo ""
echo "=============================================================="
echo "  Website:      http://localhost:$PORT"
echo "  Admin panel:  http://localhost:$PORT/admin"
echo "  Member app:   http://localhost:$PORT/app   (phone 9000000001)"
echo "  Login:        admin@example.com  /  ChangeMe123"
echo ""
echo "  Keep this window open. Close it (or press Ctrl+C) to stop."
echo "=============================================================="
echo ""

(sleep 4 && open "http://localhost:$PORT/admin") &
flask --app wsgi run --host 0.0.0.0 --port $PORT
