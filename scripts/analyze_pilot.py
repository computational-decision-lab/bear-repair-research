#!/usr/bin/env python3
"""Exploratory paired repair statistics; never manufacture missing outcomes."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random

from pilot_results import summarize


def analyze(rows, plan, qualification):
    result = summarize(rows, qualification)
    pairs = result['valid_paired_tasks']
    result['analysis_plan'] = plan
    if not pairs:
        result['repair_comparison'] = None
        result['interpretation'] = 'No complete valid pairs; no repair-rate comparison is available.'
        return result
    n = len(pairs)
    outcomes = Counter((p['fixed'], p['bear']) for p in pairs)
    fixed_only = outcomes[(True, False)]
    bear_only = outcomes[(False, True)]
    discordant = fixed_only + bear_only
    exact_p = min(1., 2 * sum(math.comb(discordant, i) for i in range(min(fixed_only, bear_only) + 1))
                  / 2**discordant) if discordant else 1.
    deltas = [int(p['bear']) - int(p['fixed']) for p in pairs]
    rng = random.Random(plan['bootstrap']['seed'])
    draws = sorted(sum(rng.choice(deltas) for _ in range(n)) / n
                   for _ in range(plan['bootstrap']['replicates']))
    result['repair_comparison'] = {
        'complete_pairs': n,
        'fixed_accepted': sum(p['fixed'] for p in pairs),
        'bear_accepted': sum(p['bear'] for p in pairs),
        'both_accepted': outcomes[(True, True)], 'neither_accepted': outcomes[(False, False)],
        'fixed_only': fixed_only, 'bear_only': bear_only,
        'difference_bear_minus_fixed': sum(deltas)/n,
        'exploratory_paired_bootstrap_95_percentile': [draws[int(.025*(len(draws)-1))],
                                                     draws[int(.975*(len(draws)-1))]],
        'two_sided_exact_mcnemar_p': exact_p,
    }
    result['interpretation'] = plan['interpretation']
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path)
    parser.add_argument('--plan', type=Path, default=Path('configs/analysis_plan.json'))
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('results/pilot/paired_analysis.json'))
    args = parser.parse_args()
    report = analyze(json.loads(args.runs.read_text()), json.loads(args.plan.read_text()),
                     json.loads(args.qualification.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
