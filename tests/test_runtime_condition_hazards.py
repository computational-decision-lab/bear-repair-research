"""Reject the AST-valid boolean tuple corruption seen in a real model patch."""
import argparse
import ast
import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC=importlib.util.spec_from_file_location('runtime_v5',Path(__file__).resolve().parents[1]/'architecture/runtime_v5.py')
runtime=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class BooleanConditionTests(unittest.TestCase):
    def test_rejects_tuple_nested_in_or_and_preserves_original_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            source='def validate(value):\n    assert isinstance(value, int) or isinstance(value, float)\n'
            target=root/'code.py';target.write_text(source)
            old='isinstance(value, float)'
            new='(isinstance(value, float), "a numeric value is required")'
            # It parses successfully and would stop raising for a string.
            ast.parse(source.replace(old,new))
            state={'read_versions':{'code.py':runtime.digest(source.encode())}}
            args=argparse.Namespace(path='code.py',sha=None,old=old,new=new,start=None,end=None,content=None)
            with self.assertRaisesRegex(runtime.InvalidConditionError,'always truthy'):
                runtime.edit(root,state,args)
            self.assertEqual(target.read_text(),source)

    def test_allows_type_tuples_assert_messages_and_unchanged_old_hazards(self):
        source='def validate(value):\n    assert isinstance(value, (int, float)), "numeric required"\n'
        runtime.validate_proposal('code.py',source,source.replace('numeric required','a number is required'))
        existing='def old(value):\n    if (value, 1):\n        return 1\n\ndef other():\n    return 2\n'
        runtime.validate_proposal('code.py',existing,existing.replace('return 2','return 3'))


if __name__=='__main__':
    unittest.main()
