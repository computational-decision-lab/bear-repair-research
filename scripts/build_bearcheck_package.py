#!/usr/bin/env python3
"""Build a dependency-free source package around the already frozen diagnostics."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def build(output):
    if output.exists():
        raise FileExistsError("Preserve earlier package versions")
    source = ROOT / "resources/bearcheck_package"
    payload = {str(p.relative_to(source)): p.read_bytes()
               for p in sorted(source.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
    implementations = ["assertion_contract.py", "witness_contract_v1.py", "witness_ledger_v4.py"]
    hashes = {}
    for name in implementations:
        raw = (ROOT / "architecture" / name).read_bytes()
        payload["bearcheck/_impl/" + name] = raw
        hashes[name] = hashlib.sha256(raw).hexdigest()
    payload["bearcheck/_impl/__init__.py"] = b""
    payload["bearcheck/implementation_manifest.json"] = (json.dumps(hashes, indent=2) + "\n").encode()
    payload["README.md"] = (ROOT / "docs/BEARCHECK_PACKAGE.md").read_bytes()
    payload["reproduce.py"] = (ROOT / "resources/reproduce_contract_resource.py").read_bytes()
    payload["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    citation = (ROOT / "resources/evidence_contract_v1/CITATION.cff").read_text()
    payload["CITATION.cff"] = citation.replace('version: "0.3.0"', 'version: "0.3.3"').encode()
    # Generic examples and registered fixtures; never include official raw data.
    for name in ["examples/assertion_contract_demo.py", "tests/test_assertion_contract.py",
                 "scripts/run_evidence_conformance.py", "configs/evidence_contract_conformance_v1.json",
                 "results/evidence_contract_v1/conformance_v1.json"]:
        payload[name] = (ROOT / name).read_bytes()
    # Preserve original paths for the unchanged, directly executable fixtures.
    for name in implementations:
        payload["architecture/" + name] = (ROOT / "architecture" / name).read_bytes()
    payload["architecture/bear_witness_settings.json"] = b'{"compare_baseline": true}\n'
    manifest = {"created_utc": datetime.now(timezone.utc).isoformat(), "version": "0.3.3",
                "scope": "Prepared private source package; no release, semantic oracle or repair superiority claim.",
                "files": {name: {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
                          for name, raw in sorted(payload.items())}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(payload.items()):
            archive.writestr(name, raw)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
    return {"archive": str(output), "bytes": output.stat().st_size,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "payloads": len(payload)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    print(json.dumps(build(parser.parse_args().output), indent=2))


if __name__ == "__main__":
    main()
