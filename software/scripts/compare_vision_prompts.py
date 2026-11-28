"""Paired paid Tuas comparison; no hardware calls. Run from software/."""
import argparse
import ast
import json
from pathlib import Path
import statistics
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tuas_client import TuasAI, MODEL
from vision import PROMPT, PROMPT_VERSION, prepare_image, parse_observation, suggest_destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True, help='Previous vision.py snapshot')
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/description-comparison.json')
    args = parser.parse_args()
    # Fail before the comparison if the local API key is missing.
    with TuasAI(max_retries=0):
        pass
    tree = ast.parse(args.before.read_text())
    old = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == 'PROMPT' for t in node.targets))
    cases = json.loads((ROOT/'samples/vision/manifest.json').read_text())['samples']
    report = {'model': MODEL, 'after_prompt_version': PROMPT_VERSION,
              'scope': 'One paired request per development fixture; alternating arm order; fresh API client in both arms; no retries, no hardware. Not held-out accuracy or a causal latency guarantee.', 'cases': []}
    for i, case in enumerate(cases):
        image, _ = prepare_image((ROOT/case['file']).read_bytes())
        row = {'id':case['id'], 'title':case['title'], 'expected_kind':case['expected_type']}
        arms = [('before',old),('after',PROMPT)]
        if i % 2: arms.reverse()
        for arm,prompt in arms:
            started = time.monotonic()
            try:
                with TuasAI(max_retries=0) as api:
                    raw = api.describe_image(image,'image/jpeg',prompt)
                elapsed = time.monotonic()-started
                obs = parse_observation(raw)
                decision = suggest_destination(obs)
                row[arm] = {'seconds':round(elapsed,3), 'response_characters':len(raw),
                            'description_characters':len(obs.description), 'kind':obs.primary_item,
                            'category':decision['category'], 'status':decision['action'],
                            'kind_matches_label':obs.primary_item == case['expected_type'],
                            'observation':obs.model_dump(), 'decision':decision}
            except Exception as e:
                row[arm] = {'seconds':round(time.monotonic()-started,3), 'error':type(e).__name__}
            print(case['id'],arm,json.dumps({k:v for k,v in row[arm].items() if k not in {'observation','decision'}}),flush=True)
        report['cases'].append(row)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    summary = {}
    for arm in ['before','after']:
        valid = [r[arm] for r in report['cases'] if 'error' not in r[arm]]
        summary[arm] = {'valid':len(valid),'total':len(cases),
                        'median_seconds':round(statistics.median(r['seconds'] for r in valid),3) if valid else None,
                        'median_response_characters':statistics.median(r['response_characters'] for r in valid) if valid else None,
                        'kind_matches':sum(r['kind_matches_label'] for r in valid)}
    summary['changed_category_or_status'] = [r['id'] for r in report['cases'] if all('error' not in r[a] for a in ['before','after'])
        and any(r['before'][k]!=r['after'][k] for k in ['category','status'])]
    report['summary'] = summary
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('SUMMARY',json.dumps(summary),flush=True)
    return 0 if all(summary[a]['valid'] == len(cases) for a in ['before','after']) else 1


if __name__ == '__main__': raise SystemExit(main())
