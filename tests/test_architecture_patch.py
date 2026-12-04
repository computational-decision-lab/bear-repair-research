"""The diff interface rejects a whole malformed proposal before publication."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

SPEC=importlib.util.spec_from_file_location('bear_runtime_v3',Path(__file__).resolve().parents[1]/'architecture/runtime_v3.py')
runtime=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(runtime)


class MultiFilePatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        subprocess.run(['git','init','-q',str(self.root)],check=True)
        for name in ['first.py','second.py']:
            (self.root/name).write_text('def value():\n    return 1\n')
        self.state={'read_versions':{}}
        for name in ['first.py','second.py']:
            runtime.read(self.root,self.state,argparse.Namespace(path=name,start=None,end=None))

    def patch(self,invalid=False):
        return '\n'.join('diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n@@ -1,2 +1,2 @@\n def value():\n-    return 1\n+{1}\n'.format(name,'    return (' if invalid and name=='second.py' else '    return 2')
                         for name in ['first.py','second.py'])

    def test_invalid_second_file_leaves_both_sources_unchanged(self):
        before={p.name:p.read_bytes() for p in self.root.glob('*.py')}
        with self.assertRaises(SyntaxError):
            runtime.apply_patch(self.root,self.state,argparse.Namespace(patch=self.patch(invalid=True)))
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.glob('*.py')})

    def test_valid_two_file_diff_changes_both_and_refreshes_versions(self):
        result=runtime.apply_patch(self.root,self.state,argparse.Namespace(patch=self.patch()))
        self.assertTrue(result['changed'])
        for name in ['first.py','second.py']:
            self.assertIn('return 2',(self.root/name).read_text())
            self.assertEqual(self.state['read_versions'][name],runtime.digest((self.root/name).read_bytes()))

    def test_stale_file_prevents_patch(self):
        (self.root/'second.py').write_text('def value():\n    return 9\n')
        before=(self.root/'first.py').read_bytes()
        with self.assertRaisesRegex(ValueError,'stale'):
            runtime.apply_patch(self.root,self.state,argparse.Namespace(patch=self.patch()))
        self.assertEqual((self.root/'first.py').read_bytes(),before)


if __name__=='__main__':
    unittest.main()
