#!/usr/bin/env python3
"""Show every reviewed issue and arm, together with repair yield and cost."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if any(args.output.with_suffix(s).exists() for s in ['.png', '.pdf', '.svg', '.json']):
        raise FileExistsError('Use a new figure version')
    data = json.loads(args.analysis.read_text())
    manifest = json.loads((args.directory / 'run_manifest.json').read_text())
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    if not data['review_complete'] or data['manifest_sha256'] != digest(args.directory / 'run_manifest.json'):
        raise ValueError('Only a complete reviewed matching execution may be plotted')
    plan = manifest['plan']
    tasks = [r['instance_id'] for r in plan['tasks']]
    policies = plan['policies']
    rows = {(r['instance_id'], r['policy']): r for r in data['rows']}
    if len(rows) != len(tasks) * len(policies):
        raise ValueError('Missing or duplicate assignment')
    statuses = ['agent_no_patch', 'rejected', 'accepted']
    if any(r['status'] not in statuses for r in rows.values()):
        raise ValueError('Unresolved outcomes need explicit handling before plotting')
    matrix = [[statuses.index(rows[t, p]['status']) for p in policies] for t in tasks]
    labels = {'fixed': 'Fixed', 'official_prompt': 'Official prompt',
              'staged_history': 'Full history', 'staged_compact': 'Compact history',
              'budget_fixed_256': 'Fixed / 256', 'budget_compact_256': 'Compact / 256'}
    colors = ['#E8E8E8', '#D55E00', '#0072B2']
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9,
                         'pdf.fonttype': 42, 'svg.fonttype': 'none',
                         'axes.spines.top': False, 'axes.spines.right': False})
    fig = plt.figure(figsize=(10, max(4.7, .255 * len(tasks) + 1.7)), layout='constrained')
    grid = fig.add_gridspec(2, 2, width_ratios=[1.25, 1])
    ax = fig.add_subplot(grid[:, 0])
    ax.imshow(matrix, cmap=ListedColormap(colors), vmin=0, vmax=2, aspect='auto')
    ax.set_xticks(range(len(policies)), [labels.get(p, p.replace('_', ' ')) for p in policies],
                  rotation=25, ha='right')
    ax.set_yticks(range(len(tasks)), tasks)
    for i, task in enumerate(tasks):
        for j, policy in enumerate(policies):
            symbol = {'accepted': '+', 'rejected': 'x', 'agent_no_patch': '.'}[rows[task, policy]['status']]
            ax.text(j, i, symbol, ha='center', va='center', fontsize=12,
                    color='white' if symbol != '.' else '#333333')
    ax.set_title('Every registered issue and workflow')
    totals = fig.add_subplot(grid[0, 1])
    costs = fig.add_subplot(grid[1, 1])
    accepted = [sum(rows[t, p]['status'] == 'accepted' for t in tasks) for p in policies]
    seconds = [sum(rows[t, p]['agent_phase_seconds_including_setup'] for t in tasks) for p in policies]
    for target, values, title in [(totals, accepted, 'Externally accepted source patches'),
                                  (costs, [s / 60 for s in seconds], 'Observed agent minutes')]:
        target.barh(range(len(policies)), values, color='#6A6A6A', height=.55)
        target.set_yticks(range(len(policies)), [labels.get(p, p.replace('_', ' ')) for p in policies])
        target.invert_yaxis()
        target.set_title(title)
        target.grid(axis='x', alpha=.18)
        target.set_axisbelow(True)
        target.set_xlim(0, (len(tasks) if target is totals else max(values)) * 1.25 + .3)
        for i, value in enumerate(values):
            label = str(int(value)) + '/' + str(len(tasks)) if target is totals else f'{value:.1f}'
            target.annotate(label, (value, i), xytext=(4, 0), textcoords='offset points', va='center')
    fig.legend(handles=[Patch(facecolor=c, label=s) for c, s in
                        zip(colors, ['No patch', 'Rejected patch', 'Accepted patch'])],
               loc='outside lower center', ncol=3, frameon=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ['.png', '.pdf', '.svg']:
        fig.savefig(args.output.with_suffix(suffix), dpi=200)
    plt.close(fig)
    args.output.with_suffix('.json').write_text(json.dumps({
        'analysis_sha256': digest(args.analysis),
        'manifest_sha256': digest(args.directory / 'run_manifest.json'),
        'tasks': tasks, 'policies': policies, 'all_assignments': len(rows),
        'caption': 'All registered assignments in this reviewed cohort. Colors/symbols indicate independent patch acceptance, rejected patches or no patch. Costs include observed agent setup/cleanup and exclude external validation. No subset or activation filter is used; issue dependence and paired uncertainty require separate analysis.'}, indent=2) + '\n')
    print(args.output)


if __name__ == '__main__':
    main()
