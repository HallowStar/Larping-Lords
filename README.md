# Larping-Lords
## Hardware
Hardware files and setup steps: see [hardware/README.md](hardware/README.md)

## Vision app and ESP32 control

The operator app, Tuas computer vision and USB bridge are in [software/](software/README.md).

```sh
cd software
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# Set TUAS_API_KEY in software/.env (see .env.example).
.venv/bin/python server.py
```

Open http://127.0.0.1:5173/. Follow the [ESP32 integration guide](software/ESP32_INTEGRATION.md) to connect USB and test a live sort. Automatic sorting starts off.

Recognition changes and evaluation limits are documented in [vision routing improvements](software/VISION_ROUTING_IMPROVEMENTS.md).
