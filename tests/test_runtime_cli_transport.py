"""Exercise JSON transport, syntax feedback and validation freshness end to end."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RUNTIME=Path(__file__).resolve().parents[1]/'architecture/runtime_v4.py'


class CliTransportTests(unittest.TestCase):
    def test_quoted_multiline_edit_preserves_source_and_test_freshness(self):
        with tempfile.TemporaryDirectory() as temporary:
            top=Path(temporary)
            root=top/'repo';root.mkdir()
            state=top/'state';state.mkdir()
            source=root/'demo_impl.py'
            source.write_text("def answer():\n    return 'old\\nvalue'\n")
            subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','add','.'],cwd=root,check=True)
            subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base'],cwd=root,check=True)
            def invoke(payload):
                result=subprocess.run([sys.executable,str(RUNTIME)],cwd=root,
                    env={**os.environ,'BEAR_WORKSPACE':str(root),'TMPDIR':str(state)},
                    input=json.dumps(payload),capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout)
            invoke({'op':'read','path':'demo_impl.py'})
            before=source.read_bytes()
            rejected=invoke({'op':'edit','path':'demo_impl.py','start':1,'end':2,'content':'    return 42\n'})
            self.assertEqual(rejected['error_type'],'IndentationError')
            self.assertIn('unchanged_source_near_error',rejected)
            self.assertEqual(source.read_bytes(),before)
            changed=invoke({'op':'edit','path':'demo_impl.py','old':"'old\\nvalue'",'new':"'new\\nvalue'"})
            self.assertTrue(changed['changed'])
            checked=invoke({'op':'test','code':"from demo_impl import answer\nassert answer() == 'new\\nvalue'"})
            self.assertEqual(checked['exit_code'],0,checked)
            self.assertTrue(invoke({'op':'review'})['test_is_current'])
            invoke({'op':'edit','path':'demo_impl.py','old':"'new\\nvalue'",'new':"'newer\\nvalue'"})
            self.assertFalse(invoke({'op':'review'})['test_is_current'])


if __name__=='__main__':
    unittest.main()
