import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import unittest
from reforge.audit import analyze, normalize

class AuditTests(unittest.TestCase):
    def test_repeat_same_workflow_scope(self):
        sample = {"task":"T1","scope":"dev:checkout","kind":"workflow_approval","minutes":2}
        result = analyze([sample, sample | {"minutes":3}])
        self.assertEqual(result["duplicate_workflow_requests"], 1)
        self.assertEqual(result["avoidable_minutes_estimate"], 3)
    def test_required_control_never_classified_redundant(self):
        sample = {"task":"T1","scope":"dev:checkout","kind":"required_control","minutes":2}
        result = analyze([sample,sample])
        self.assertEqual(result["duplicate_workflow_requests"],0)
        self.assertEqual(result["required_controls"],2)
    def test_scope_change_is_new(self):
        sample = {"task":"T1","scope":"dev:checkout","kind":"workflow_approval"}
        self.assertEqual(analyze([sample,sample | {"scope":"prod:checkout"}])["duplicate_workflow_requests"],0)
    def test_ignores_unlisted_fields(self):
        clean = normalize({"task":"T1","scope":"dev","kind":"workflow_approval","secret":"x"})
        self.assertNotIn("secret",clean)
    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize({"task":"T1","scope":"dev","kind":"provider_denial_override"})
    def test_task_change_is_new(self):
        a={"task":"T1","scope":"dev","kind":"workflow_approval"}
        self.assertEqual(analyze([a,a|{"task":"T2"}])["duplicate_workflow_requests"],0)
    def test_input_validation(self):
        with self.assertRaises(ValueError): normalize({"task":"T1","scope":"dev","kind":"workflow_approval","minutes":-1})
