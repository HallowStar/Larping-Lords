# SortLah — Larping Lords

SortLah combines a laptop camera, DeepSeek through Tuas AI, Python routing and an ESP32 turn-and-tilt tray.

- [Software setup and current category rules](software/README.md)
- [Live-demo checklist](software/DEMO_CHECKLIST.md)
- [ESP32 connection, commands and recovery](software/ESP32_INTEGRATION.md)
- [Hardware build and assembly](hardware/README.md)

## Start on another computer

From the repository root, using Python (the app was tested with Python 3.13):

```sh
cd software
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env locally and enter your TUAS_API_KEY.
.venv/bin/python server.py
```

Open **http://127.0.0.1:5173/#camera** in Chrome. The server listens only on this computer. A phone used as a webcam must already be connected through Camo or another supported computer-webcam source; it does not open the app directly from the phone.

Auto identify and Auto sort are selected by default. You must still start the camera, save a genuinely empty reference and connect USB before physical sorting can work. Close Arduino Serial Monitor while the app uses USB. Test one item at a time.

These are demo routing rules, not verified deposit-scheme eligibility or real-world recycling certification. Software checks do not confirm physical servo movement or correct delivery into a bin. See the demo checklist for the remaining rehearsal.
