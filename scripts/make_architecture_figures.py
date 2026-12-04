#!/usr/bin/env python3
"""Plot reviewed architecture outcomes, without pooling reused issues."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('analysis',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    data = json.loads(args.analysis.read_text())
    if not data['review_complete']:
        raise ValueError('Only plot completed reviewed comparisons')
    policies = list(data['aggregates'])
    counts = [sum(r['policy']==p for r in data['rows']) for p in policies]
    accepted = [data['aggregates'][p]['outcomes'].get('accepted',0) for p in policies]
    seconds = [data['aggregates'][p]['total_observed_agent_seconds_including_setup'] for p in policies]
    labels = [p.replace('official_prompt','Official prompt').replace('staged_','Staged ').replace('_',' ').capitalize() for p in policies]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'pdf.fonttype':42,
        'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    fig, axes = plt.subplots(1,2,figsize=(8.3,3.8),layout='constrained')
    colors = ['#6A6A6A','#0072B2','#D55E00','#009E73'][:len(policies)]
    y = list(range(len(policies)))
    for ax, values, xlabel in zip(axes,[accepted,[s/60 for s in seconds]],
        ['Externally accepted repairs','Total observed agent minutes']):
        ax.barh(y,values,color=colors,height=.62)
        ax.set(yticks=y,yticklabels=labels,xlabel=xlabel)
        ax.invert_yaxis();ax.grid(axis='x',alpha=.17);ax.set_axisbelow(True)
    axes[0].set_xlim(0,max(counts)+.4)
    axes[0].set_xticks(range(max(counts)+1))
    axes[1].set_xlim(0,max(seconds)/60*1.28)
    for i,(a,n,s) in enumerate(zip(accepted,counts,seconds)):
        axes[0].text(a+.13,i,f'{a}/{n}',va='center')
        axes[1].text(s/60+.15,i,f'{s/60:.2f}',va='center')
    fig.suptitle('Delivered workflows: repair yield and execution cost',fontsize=12)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    for suffix in ['pdf','svg','png']:
        fig.savefig(args.output.with_suffix('.'+suffix),dpi=200)
    plt.close(fig)
    record={'analysis':str(args.analysis),'analysis_sha256':hashlib.sha256(args.analysis.read_bytes()).hexdigest(),
        'caption':'All assignments from one reviewed equal-budget model round. Same six development issues are reused across architecture search; these bars do not estimate generalization or independent repeated samples. Agent time includes setup/cleanup, excludes external patch validation. Phase activation, passing local checks and external repair acceptance are separate endpoints.',
        'policies':{p:{'accepted':a,'assigned':n,'observed_agent_seconds':s} for p,a,n,s in zip(policies,accepted,counts,seconds)}}
    args.output.with_suffix('.json').write_text(json.dumps(record,indent=2)+'\n')
    print(str(args.output))


if __name__=='__main__':
    main()
