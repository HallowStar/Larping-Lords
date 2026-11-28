# SortLah — Larping Lords

SortLah is a smart-bin retrofit prototype from Larping Lords. It combines a phone or laptop camera, DeepSeek through Tuas AI, Python routing and an ESP32-controlled turn-and-tilt tray.

## The problem

Drink containers and other recyclable materials can end up mixed with everyday rubbish when people use the nearest litter bin. Separating them later is difficult, and eligible drink containers can lose their potential deposit-return value. SortLah addresses the need to separate useful materials at the point of disposal without asking people to choose among several openings.

## Our solution

SortLah is designed to fit a sorting mechanism inside an existing litter bin. An item lands on an inspection tray; a camera identifies it, and two servos direct it into **Deposit**, **Recyclables** or **General** compartments. The goal is to recover containers and recyclable materials before they mix with general waste, using a familiar single-opening bin.

| Stream | Current demo examples |
| --- | --- |
| Deposit | Drink cans and single-use plastic drink bottles |
| Recyclables | Reusable plastic bottles, paper/cardboard, glass jars/bottles, food tins, rigid plastic containers, household plastic bottles and drink cartons |
| General | Wrappers, bags, tissues, transit cards and other unsupported or unidentified objects |

## How it works

1. **Detect:** the browser compares the inspection area with a saved empty view and waits for an item to settle.
2. **Identify:** a cropped photo goes to DeepSeek through Tuas AI. It reports foreground object names, types, counts and visible safety evidence; the prompt instructs it to ignore fixed floor/background features.
3. **Categorise:** Python maps the identified type to a destination. Names remain separate from routing types, so an unsupported object can still be displayed as “Ceramic mug.”
4. **Check:** the app requires a current single-item capture and a ready USB controller. Count mismatches, hands, hazards, valuables or faults can pause movement.
5. **Sort and rearm:** Python sends `SORT D`, `SORT R` or `SORT G` to the ESP32. One servo turns the tray when needed; the other tips it and returns it level. The camera waits for an empty area before the next drop.

## Prototype scope

The current automatic path handles **one item at a time**. Mixed-item separation, automatic unsticking and bin-fullness sensing are not implemented. Its type-based demo rules ignore cleanliness, contents, deposit marks and barcode visibility; they do not certify actual deposit eligibility or recycling acceptance. Final camera/servo reliability and delivery into each bin still require physical rehearsal. The separate Demo lab is a simulation.

Concept reference: [SortLah Design Blueprint, Rev D](https://claude.ai/artifact/Tbv3Y7CW6SN8hegNoSHxak). The current software guides below describe the implemented demo behavior where it differs from the original proposal.

## Build and run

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

See the demo checklist for the remaining physical rehearsal.
