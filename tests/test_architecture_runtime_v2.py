"""Regression fixtures for source-size and stale-bytecode validation gaps."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SPEC=importlib.util.spec_from_file_location('bear_runtime_v2',Path(__file__).resolve().parents[1]/'architecture/runtime_v2.py')
runtime=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class VerificationVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        subprocess.run(['git','init','-q',str(self.root)],check=True)
        (self.root/'code.py').write_text('def answer():\n    return 1\n')
        subprocess.run(['git','add','.'],cwd=self.root,check=True)
        subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','baseline'],cwd=self.root,check=True)

    def test_version_includes_large_implementation_files(self):
        path=self.root/'large.py'
        path.write_text('#'+('x'*(1024*1024))+'\nx=1\n')
        before=runtime.fingerprint(runtime.source_snapshot(self.root))
        path.write_text(path.read_text().replace('x=1','x=2'))
        self.assertNotEqual(before,runtime.fingerprint(runtime.source_snapshot(self.root)))

    def test_equal_length_edit_with_restored_mtime_runs_current_source(self):
        source=self.root/'code.py'
        source.write_text('def answer():\n    return 2\n')
        state={'read_versions':{}}
        args=argparse.Namespace(code='from code import answer\nassert answer() == 2',target=None)
        first=runtime.test(self.root,state,args,False)
        self.assertEqual(first['exit_code'],0)
        metadata=source.stat()
        source.write_text('def answer():\n    return 3\n')
        os.utime(source,ns=(metadata.st_atime_ns,metadata.st_mtime_ns))
        result=runtime.test(self.root,state,args,False)
        self.assertNotEqual(result['exit_code'],0)
        self.assertGreaterEqual(result['modified_source_bytecode_caches_moved'],1)


if __name__=='__main__':
    unittest.main()
