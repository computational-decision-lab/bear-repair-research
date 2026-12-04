"""Failure-preservation checks for the new sandbox execution mechanism."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('bear_runtime', Path(__file__).resolve().parents[1]/'architecture/runtime.py')
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(['git','init','-q',str(self.root)],check=True)
        (self.root/'code.py').write_text('def answer():\n    return 1\n')
        subprocess.run(['git','add','.'],cwd=self.root,check=True)
        subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','baseline'],cwd=self.root,check=True)
        self.state={'read_versions':{}}

    def args(self, **kwargs):
        return argparse.Namespace(path='code.py',start=None,end=None,sha=None,old=None,new=None,content=None,**kwargs)

    def read(self):
        runtime.read(self.root,self.state,self.args())

    def test_rejects_fragment_that_previously_destroyed_a_file(self):
        self.read()
        source=(self.root/'code.py').read_bytes()
        args=self.args()
        args.start=1;args.end=2;args.content='    return 42\n'
        with self.assertRaises(SyntaxError):
            runtime.edit(self.root,self.state,args)
        self.assertEqual((self.root/'code.py').read_bytes(),source)

    def test_rejects_stale_read_and_protected_tests(self):
        self.read()
        (self.root/'code.py').write_text('def answer():\n    return 9\n')
        args=self.args();args.old='return 9';args.new='return 42'
        with self.assertRaisesRegex(ValueError,'stale'):
            runtime.edit(self.root,self.state,args)
        (self.root/'tests').mkdir()
        with self.assertRaisesRegex(ValueError,'protected'):
            runtime.path_in(self.root,'tests/test_code.py',editing=True)

    def test_successful_splice_preserves_rest_and_invalidates_test(self):
        self.read()
        self.state['last_test']={'source_version':runtime.fingerprint(runtime.source_snapshot(self.root)),'status':'pass'}
        args=self.args();args.start=2;args.end=2;args.content='    return 42\n'
        runtime.edit(self.root,self.state,args)
        self.assertEqual((self.root/'code.py').read_text(),'def answer():\n    return 42\n')
        result=runtime.review(self.root,self.state)
        self.assertTrue(result['nonempty_patch'])
        self.assertFalse(result['test_is_current'])

    def test_test_runner_rolls_back_source_mutations(self):
        args=argparse.Namespace(code="from pathlib import Path; Path('code.py').write_text('invalid code')",target=None)
        before=(self.root/'code.py').read_bytes()
        result=runtime.test(self.root,self.state,args,False)
        self.assertEqual(result['exit_code'],125)
        self.assertEqual((self.root/'code.py').read_bytes(),before)

    def test_async_definition_is_searchable(self):
        (self.root/'async_code.py').write_text('async def receive_packet():\n    return 2\n')
        results=runtime.search(self.root,'receive_packet',ast_view=True)
        self.assertTrue(any(x['symbol']=='receive_packet' and x['async'] for x in results))


if __name__=='__main__':
    unittest.main()
