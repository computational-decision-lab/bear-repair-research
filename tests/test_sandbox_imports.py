"""Exercise source import precedence with a conflicting installed package."""
import importlib.util
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / 'scripts/sandbox_checks.py'
spec = importlib.util.spec_from_file_location('sandbox_checks', path)
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


class SandboxImportTests(unittest.TestCase):
    def test_src_package_wins_over_host_without_changing_source(self):
        with tempfile.TemporaryDirectory(prefix='bear import ') as directory:
            root = Path(directory)
            workspace = root / 'workspace'
            source = workspace / 'src' / 'example_target'
            host = root / 'site-packages' / 'example_target'
            for folder, value in [(source, 'workspace'), (host, 'host')]:
                folder.mkdir(parents=True)
                (folder / '__init__.py').write_text('origin = ' + repr(value))

            class SubprocessManager:
                sandboxes = {'test': {'workspace': workspace}}

                def exec(self, sandbox_id, command, **kwargs):
                    env = dict(os.environ, PYTHONPATH=str(host.parent))
                    return subprocess.check_output(['/bin/bash', '-c', command],
                                                   cwd=workspace, env=env, text=True).strip()

            manager = SubprocessManager()
            command = shlex.quote(sys.executable) + " -c 'import example_target; print(example_target.origin)'"
            self.assertEqual(manager.exec('test', command), 'host')
            checks.configure_source_imports(manager)
            self.assertEqual(manager.exec('test', command), 'workspace')
            self.assertEqual((source / '__init__.py').read_text(), "origin = 'workspace'")
