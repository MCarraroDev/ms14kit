"""Self-checks that need no Multisim data. Run: python -m unittest discover tests"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from msdecomp import explode, uncompress
from ms14edit import decode, spice_float
from gen_cir import to_cir


class SelfCheck(unittest.TestCase):
    def test_explode_blast_vector(self):
        # test stream from blast.c: expands to "AIAIAIAIAIAIA"
        self.assertEqual(explode(bytes([0x00, 0x04, 0x82, 0x24, 0x25, 0x8F, 0x80, 0x7F])),
                         b"AIAIAIAIAIAIA")

    def test_uncompress_rejects_non_blob(self):
        with self.assertRaises(ValueError):
            uncompress(b"\x00" * 16)

    def test_decode_strings(self):
        self.assertEqual(decode("&ASC10k"), "10k")
        self.assertEqual(decode("&UNI10k_uc103a9"), "10k\u03a9")

    def test_spice_float(self):
        self.assertAlmostEqual(spice_float("4.7k"), 4700)
        self.assertAlmostEqual(spice_float("2.2meg"), 2.2e6)
        self.assertAlmostEqual(spice_float("100n"), 1e-7)

    def test_to_cir_passive(self):
        c = {"title": "divider", "parts": [
            {"ref": "V1", "nodes": ["in", "0"], "value": "DC 10"},
            {"ref": "R1", "nodes": ["in", "out"], "value": "1k"},
            {"ref": "R2", "nodes": ["out", "0"], "value": "1k"}]}
        cir = to_cir(c)
        self.assertIn("R1 in out 1k", cir)
        self.assertTrue(cir.rstrip().endswith(".end"))

    def test_to_cir_rejects_duplicate_ref(self):
        c = {"parts": [{"ref": "R1", "nodes": ["a", "0"], "value": "1k"},
                       {"ref": "R1", "nodes": ["b", "0"], "value": "1k"}]}
        with self.assertRaises(ValueError):
            to_cir(c)


if __name__ == "__main__":
    unittest.main()
