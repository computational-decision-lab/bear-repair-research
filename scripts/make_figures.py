#!/usr/bin/env python3
"""Regenerate standalone scientific figures from measured JSON records."""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'manuscript/figures'
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10, 'axes.spines.top':False,
                     'axes.spines.right':False, 'pdf.fonttype':42, 'svg.fonttype':'none', 'axes.titleweight':'bold'})
summary = json.loads((ROOT / 'results/evidence_audit/summary.json').read_text())
fig, ax = plt.subplots(figsize=(6.6,3.6), layout='constrained')
colors = ['#0072B2','#D55E00','#009E73','#666666']
for (repo, stats), color in zip(summary['by_repo'].items(), colors):
    total = stats['tasks']
    values = [stats['changed_module_hits'][str(k)] / total * 100 for k in [1,5,10]]
    label = f"{repo.split('/')[-1]} (n={total})"
    if total == 1:label += ', descriptive only'
    ax.plot([1,5,10],values,marker='o',label=label,color=color,lw=1.8)
ax.set(xlabel='Number of retrieved modules (K)',ylabel='Changed-module hit (%)',xticks=[1,5,10],ylim=(0,105),
       title='Issue-only localization proxy on public code graphs')
ax.grid(axis='y', alpha=.18)
ax.legend(fontsize=8, loc='lower right')
for ext in ['pdf','svg','png']:
    fig.savefig(OUT / f'localization_proxy.{ext}',dpi=220)
plt.close(fig)

records = [json.loads((ROOT / 'results/evidence_audit/source_snapshot.json').read_text())]
extra = ROOT / 'results/evidence_audit/fastapi_14479_source_snapshot.json'
if extra.is_file():records.append(json.loads(extra.read_text()))
fig, axes = plt.subplots(1,len(records),figsize=(3.6*len(records),3.5),squeeze=False,layout='constrained')
for ax,record in zip(axes[0],records):
    keys = ['class','sync_function','async_function']
    counts = [record['coverage'].get(k,{'source_definitions':0,'ids_present_in_graph':0}) for k in keys]
    rates = [100*c['ids_present_in_graph']/max(c['source_definitions'],1) for c in counts]
    ax.bar(range(3),rates,color=['#666666','#0072B2','#D55E00'],width=.6)
    for i,(rate,c) in enumerate(zip(rates,counts)):
        ax.text(i,max(rate,0)+3,f"{c['ids_present_in_graph']}/{c['source_definitions']}",ha='center',fontsize=9)
    ax.set(xticks=range(3),xticklabels=['Classes','Sync defs','Async defs'],ylim=(0,115),
           title=record['instance_id'],ylabel='Source definition IDs present in graph (%)')
    ax.grid(axis='y',alpha=.15)
for ext in ['pdf','svg','png']:
    fig.savefig(OUT / f'definition_coverage.{ext}',dpi=220)
plt.close(fig)
print('Generated localization_proxy and definition_coverage in PDF/SVG/PNG.')
