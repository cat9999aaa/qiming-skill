import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import unittest
from reforge.route import next_model

class RoutingTest(unittest.TestCase):
    def test_repeat_failure_and_missing_model(self):
        e={"task":"t","model":"a","fingerprint":"same-root","kind":"reasoning_error","progress":False}
        self.assertEqual(next_model([e,e],["a","b"]),"b")
        self.assertIsNone(next_model([e,e|{"model":None}],["a","b"]))
        self.assertIsNone(next_model([e,e|{"fingerprint":"different"}],["a","b"]))
    def test_non_reasoning_error_is_not_model_switch(self):
        for kind in ["environment_error","required_control","expected_redirect","missing_business_input"]:
            e={"task":"t","model":"a","fingerprint":"same-root","kind":kind,"progress":False}
            self.assertIsNone(next_model([e,e],["a","b"]))
        e={"task":"t","model":"a","fingerprint":"same-root","kind":"reasoning_error","progress":False}
        self.assertIsNone(next_model([e,e|{"progress":True}],["a","b"]))
