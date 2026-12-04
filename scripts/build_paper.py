#!/usr/bin/env python3
"""Build the PDF/LaTeX from the same Markdown used for Kaggle Writeup."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, default=ROOT / 'kaggle_writeup.md')
parser.add_argument('--output-dir', type=Path, default=ROOT / 'manuscript')
args = parser.parse_args()
OUT = args.output_dir.resolve()
OUT.mkdir(parents=True, exist_ok=True)
source = args.source.resolve()
text = source.read_text()
words = len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", text))
if words > 3000:
    raise ValueError(f'Writeup exceeds 3000 words: {words}')
lines = text.splitlines()
title = lines[0].removeprefix('# ')
subtitle = lines[2].strip('*')
body = '\n'.join(lines[4:]) + '\n'
body = body.replace('manuscript/figures/localization_proxy.png', 'figures/localization_proxy.pdf')
body = body.replace('manuscript/figures/definition_coverage.png', 'figures/definition_coverage.pdf')
# Revision-specific figures live beside the PDF. Keep the Kaggle PNG links in
# the Markdown while using their vector counterparts for the local manuscript.
for figure in (OUT / 'figures').glob('*.pdf'):
    body = body.replace('figures/' + figure.stem + '.png', 'figures/' + figure.name)
body_path = OUT / 'paper_body.md'
body_path.write_text(body)
pandoc = shutil.which('pandoc')
if not pandoc:
    candidate = ROOT / 'vendor/pandoc/pypandoc/files/pandoc'
    if candidate.is_file(): pandoc = str(candidate)
if not pandoc:
    raise RuntimeError('Install pandoc or pypandoc_binary to build LaTeX')
target = OUT / 'bear_paper.tex'
subprocess.run([pandoc, str(body_path), '--from=gfm+tex_math_dollars+implicit_figures', '--to=latex',
                '--standalone', '--syntax-highlighting=none',
                '--shift-heading-level-by=-1',
                '--metadata', 'title=' + title, '--metadata', 'subtitle=' + subtitle,
                '--metadata', 'author=colinwangasia', '--metadata', 'date=12 November 2026',
                '-V', r'header-includes=\usepackage{float}',
                '-V', 'documentclass=article', '-V', 'fontsize=11pt',
                '-V', 'geometry=margin=1in', '-V', 'colorlinks=true',
                '-o', str(target)], check=True)
# Keep each research figure beside its explanation; floating a large figure to
# the next page can otherwise split an unrelated provenance paragraph.
target.write_text(target.read_text().replace(r'\begin{figure}', r'\begin{figure}[H]'))
for _ in range(2):
    completed = subprocess.run(['pdflatex', '-interaction=nonstopmode', '-halt-on-error', target.name],
                               cwd=OUT, capture_output=True, text=True)
    (OUT / 'build_stdout.txt').write_text(completed.stdout + '\n' + completed.stderr)
    if completed.returncode:
        print(completed.stdout[-6000:])
        raise RuntimeError('LaTeX build failed; see ' + str(OUT / 'build_stdout.txt'))
manifest = {'title': title, 'word_count_wordlike_including_references': words,
            'whitespace_word_count': len(text.split()),
            'markdown_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'pdf_sha256': hashlib.sha256((OUT / 'bear_paper.pdf').read_bytes()).hexdigest()}
(OUT / 'build_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
with zipfile.ZipFile(OUT / 'bear_latex_source.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    z.write(target, 'bear_paper.tex')
    if (OUT / 'references.bib').exists(): z.write(OUT / 'references.bib', 'references.bib')
    for path in sorted((OUT / 'figures').glob('*.pdf')): z.write(path, 'figures/' + path.name)
print(json.dumps(manifest, indent=2))
