"""Source-import and runtime provenance checks for local subprocess evaluation.

This is a development-backend adaptation, not a change to competition scoring.
It changes the command environment only; repository and test files stay intact.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shlex
import sys

SOURCE_IMPORT_POLICY = 'workspace_source_first_v1'


def configure_source_imports(manager):
    if type(manager).__name__ != 'SubprocessManager':
        raise TypeError('This adapter is specific to the subprocess development backend')
    if getattr(manager, '_bear_source_imports', False):
        return
    original_exec = manager.exec

    def source_exec(sandbox_id, command, **kwargs):
        workspace = manager.sandboxes[sandbox_id]['workspace'].resolve()
        paths = [workspace / 'src', workspace] if (workspace / 'src').is_dir() else [workspace]
        source_path = os.pathsep.join(map(str, paths))
        command = 'export PYTHONPATH=' + shlex.quote(source_path) + '\n' + command
        return original_exec(sandbox_id, command, **kwargs)

    manager.exec = source_exec
    manager._bear_source_imports = True


def environment_identity(runtime_file):
    runtime = json.loads(Path(runtime_file).read_text())
    identity = {
        'python': sys.version,
        'distributions': sorted((d.metadata['Name'].lower(), d.version)
                                for d in importlib.metadata.distributions()),
        'official_wheels': sorted(runtime['official_wheels']),
        'runtime_wheels': runtime['wheels'],
        'test_dependencies': runtime['test_dependencies'],
        'source_import_policy': SOURCE_IMPORT_POLICY,
        'adapter_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return digest, identity
