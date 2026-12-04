#!/usr/bin/env python3
"""Plot diagnostic conformance and observed phase budgets without efficacy claims."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def save(fig, directory, name, sources, caption):
    directory.mkdir(parents=True, exist_ok=True)
    for suffix in ['pdf', 'png', 'svg']:
        target = directory / (name + '.' + suffix)
        if target.exists():
            raise FileExistsError('Preserve earlier figure snapshots: ' + str(target))
        fig.savefig(target, bbox_inches='tight', dpi=220)
    metadata = {'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sources}, 'caption': caption,
                'interpretation': 'Descriptive registered fixture counts or observed phase timing; no repair or causal benefit inferred.'}
    (directory / (name + '.meta.json')).write_text(json.dumps(metadata, indent=2) + '\n')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'pdf.fonttype': 42, 'ps.fonttype': 42})
    conformance = ROOT / 'results/evidence_contract_v1/conformance_v1.json'
    result = json.loads(conformance.read_text())
    templates = result['plan']['cases_per_family']
    comparators = result['plan']['comparators']
    matrix = np.array([[result['summary']['case_templates'][t]['accepted'][c]
                        for c in comparators] for t in templates])
    fig, ax = plt.subplots(figsize=(6.9, 5.4))
    ax.imshow(matrix, cmap='Blues', vmin=0, vmax=4, aspect='auto')
    ax.set_xticks(range(4), ['Exit zero', 'Source call\n+ exit zero', 'v4 transition', 'Added\ncontract'])
    ax.set_yticks(range(len(templates)), [t.replace('_', ' ') for t in templates])
    ax.xaxis.tick_top()
    ax.tick_params(axis='both', length=0, pad=7)
    for row in range(len(templates)):
        for col in range(4):
            ax.text(col, row, f'{matrix[row, col]}/4', ha='center', va='center',
                    color='white' if matrix[row, col] >= 3 else '#172b4d')
    for boundary in [3.5, 12.5]:
        ax.axhline(boundary, color='#242424', linewidth=1.5)
    ax.text(3.55, 1.5, 'Supported\npositives', va='center', fontsize=9)
    ax.text(3.55, 8, 'Mechanical\nnegatives', va='center', fontsize=9)
    ax.text(3.55, 14, 'Known limits /\nunsupported', va='center', fontsize=9)
    ax.set_xlim(-.5, 5)
    ax.set_title('Certificates by designed template (four related return families)', pad=48, fontsize=10)
    for spine in ax.spines.values():
        spine.set_visible(False)
    save(fig, args.output, 'assertion_conformance', [conformance],
         'All sixteen designed templates, each instantiated in four related typed-return families. Dark cells mean a comparator accepts the check, not that the acceptance is correct. Wrong requirements and cancellation still pass; helper checks abstain. Counts are not independent repair trials or general accuracy.')

    paths = [ROOT / ('results/architecture_v1/sequential_' + model + '_phase_budget_v1.json')
             for model in ['e4b', '12b']]
    figures = [json.loads(p.read_text()) for p in paths]
    labels, active, remaining = [], [], []
    for model, data in zip(['E4B', '12B'], figures):
        for policy in ['staged_history', 'staged_compact']:
            row = data['summary'][policy]
            labels.append(model + (' full history' if policy.endswith('_history') else ' compact history'))
            active.append(row['verifier_observed'])
            remaining.append(row['median_remaining_at_first_observed_verifier_event_s'])
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.5), gridspec_kw={'width_ratios': [1, 1.2]}, sharey=True)
    positions = np.arange(4)
    colors = ['#567892', '#70a6a1', '#567892', '#70a6a1']
    axes[0].barh(positions, active, color=colors, height=.55)
    axes[0].set_xlim(0, 7)
    axes[0].set_xticks([0, 2, 4, 6])
    axes[0].set_yticks(positions, labels)
    axes[0].invert_yaxis()
    for y, count in zip(positions, active):
        axes[0].text(count + .12, y, f'{count}/6', va='center', fontsize=9)
    axes[0].set_xlabel('Assignments with verifier events')
    axes[1].scatter(remaining, positions, c=colors, s=55, zorder=3)
    for y, value in zip(positions, remaining):
        axes[1].text(value + 7, y, f'{value:.1f}s', va='center', fontsize=9)
    axes[1].set_xlim(0, 220)
    axes[1].set_xticks([0, 60, 120, 180])
    axes[1].set_xlabel('Median remaining seconds\nat first recorded verifier event')
    for ax in axes:
        ax.tick_params(axis='y', length=0)
        ax.grid(axis='x', alpha=.18)
        ax.set_axisbelow(True)
    fig.suptitle('Observed phase activation under the same 240-second task cap', fontsize=10)
    fig.tight_layout()
    save(fig, args.output, 'phase_budget', paths,
         'All six assigned tasks per policy and model. Remaining time is conditional on an observed verifier event, recorded after its first completed model response; it is not the exact phase start. This is descriptive and does not identify a causal model or architecture effect.')


if __name__ == '__main__':
    main()
