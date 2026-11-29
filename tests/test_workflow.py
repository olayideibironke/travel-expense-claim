import hashlib, json, tempfile, unittest
from pathlib import Path
from src.process_claims import process
ROOT=Path(__file__).resolve().parents[1]
class WorkflowTest(unittest.TestCase):
 def test_outputs_validate_and_chain(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'out'; process(Path(d)/'inputs',out); snaps=sorted(out.glob('[0-9][0-9]-*.json')); prev=None
   for p in snaps:
    doc=json.loads(p.read_text()); self.assertEqual(doc['schema_version'],'travel-claim-snapshot/2'); self.assertEqual(doc['predecessor'],prev); self.assertIn('claims',doc); self.assertIn('issues',doc)
    prev={'path':str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
   self.assertEqual(len(snaps),4)
if __name__=='__main__': unittest.main()
