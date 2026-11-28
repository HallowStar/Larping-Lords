"""Test actual Tuas image recognition; filenames/expected labels never enter prompts."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openai import APIConnectionError, APIStatusError
from tuas_client import MODEL, TuasAI
from vision import recognize_image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, help="One local JPEG, PNG or WebP image")
    parser.add_argument("--samples", action="store_true", help="Run the visually reviewed local test fixtures")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/vision-results.json")
    args = parser.parse_args()
    if bool(args.image) == args.samples:
        parser.error("Choose either --image FILE or --samples")
    cases = json.loads((ROOT / "samples/vision/manifest.json").read_text())["samples"] if args.samples else [{"id": "local-image", "file": str(args.image.resolve())}]
    report = {"model": MODEL, "created_at": datetime.now(timezone.utc).isoformat(),
              "scope": "Small image-recognition smoke test, not representative accuracy or physical sorting. Expected labels and filenames are not sent to the model.", "results": []}
    with TuasAI(max_retries=0) as client:
        for case in cases:
            path = ROOT / case["file"]
            record = {"id": case["id"], "file": case["file"]}
            try:
                payload = path.read_bytes()
                record["source_sha256"] = hashlib.sha256(payload).hexdigest()
                record.update(recognize_image(payload, client))
                if "expected_type" in case:
                    record["expected_type"] = case["expected_type"]
                    record["type_matches"] = record["observation"]["primary_item"] == case["expected_type"]
                print(f'{case["id"]}: {record["observation"]["primary_item"]} -> {record["decision"]["category"]} ({record["elapsed_seconds"]:.2f}s)', flush=True)
                print('  ' + record['observation']['description'], flush=True)
            except APIStatusError as error:
                record["error"] = f"Tuas HTTP {error.status_code}; no accepted result."
                print(f'{case["id"]}: {record["error"]}', flush=True)
            except APIConnectionError:
                record["error"] = "Tuas connection failed."
            except (ValueError, RuntimeError, OSError) as error:
                record["error"] = str(error)
            report["results"].append(record)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n")
    checked = [row for row in report["results"] if "type_matches" in row]
    succeeded = [row for row in report["results"] if "elapsed_seconds" in row]
    report["summary"] = {"requests": len(cases), "validated_results": len(succeeded),
                         "correct_object_types": sum(row["type_matches"] for row in checked),
                         "labelled_cases": len(checked),
                         "median_seconds": statistics.median(row["elapsed_seconds"] for row in succeeded) if succeeded else None}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["summary"], indent=2))
    print("Saved:", args.output)
    return 0 if len(succeeded) == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
