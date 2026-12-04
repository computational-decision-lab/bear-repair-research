import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('audit_evidence', ROOT/'scripts/audit_evidence.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class EvidenceAuditTests(unittest.TestCase):
    def test_nested_class_members_map_to_their_module(self):
        graph = {'nodes': [
            {'id':'src.pkg.module.Outer','text':'class Outer:\n    pass'},
            {'id':'src.pkg.module.Outer.Inner','text':'class Inner:\n    pass'},
            {'id':'src.pkg.module.Outer.Inner.validate','text':'def validate(self):\n    return 1'},
        ]}
        index = audit.graph_index(graph)
        self.assertEqual(index[0], ['pkg.module'])
        self.assertEqual(audit.canonical_module('src/pkg/__init__.py'), 'pkg')

    def test_reference_labels_do_not_change_retrieval_ranking(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'graphs').mkdir()
            graph={'nodes':[
                {'id':'pkg.alpha.validate','text':'def validate(payload):\n    return payload'},
                {'id':'pkg.beta.redirect','text':'def redirect(location):\n    return location'},
            ],'edges':[]}
            (root/'graphs/pkg_abc.json').write_text(json.dumps(graph))
            tasks=[]
            for instance,path in [('a','pkg/alpha.py'),('b','pkg/beta.py')]:
                tasks.append({'instance_id':instance,'repo':'org/pkg','base_commit':'abc',
                              'problem_statement':'validate payload','patch':'+++ b/'+path+'\n'})
            (root/'tasks.jsonl').write_text('\n'.join(json.dumps(t) for t in tasks))
            out=root/'output'
            subprocess.run([sys.executable,str(ROOT/'scripts/audit_evidence.py'),'--data',str(root),'--output',str(out)],
                           capture_output=True,text=True,check=True)
            rows=json.loads((out/'per_task.json').read_text())
            self.assertEqual(rows[0]['top10_modules'],rows[1]['top10_modules'])
            self.assertTrue(rows[0]['changed_module_hit_at_1'])
            self.assertFalse(rows[1]['changed_module_hit_at_1'])


if __name__=='__main__':unittest.main()
