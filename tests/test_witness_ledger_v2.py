"""A stale pyc must not impersonate the current repository source version."""
import importlib.util
import os
from pathlib import Path
import py_compile
import tempfile
import unittest


def load(name):
    spec = importlib.util.spec_from_file_location(name,
        Path(__file__).resolve().parents[1]/('architecture/'+name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BytecodeRegressionTests(unittest.TestCase):
    def test_same_size_restored_mtime_executes_current_bytes(self):
        old, fixed = load('witness_ledger_v2'), load('witness_ledger_v3')
        with tempfile.TemporaryDirectory() as temporary:
            top = Path(temporary)
            repo = top/'repo'; repo.mkdir()
            source = repo/'demo.py'
            source.write_text('def value():\n    return 1\n')
            py_compile.compile(str(source),doraise=True)
            stat = source.stat()
            source.write_text('def value():\n    return 2\n')
            os.utime(source,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            witness = top/'check.py'
            witness.write_text('from demo import value\nassert value() == 2\n')
            stale = old.execute(repo,witness)
            current = fixed.execute(repo,witness)
            self.assertEqual(stale['exception'],'AssertionError')
            self.assertTrue(stale['source_function_site_count'])
            self.assertEqual(current['status'],'passed')
            self.assertTrue(current['source_function_site_count'])
