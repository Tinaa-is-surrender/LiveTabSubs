import unittest

import numpy as np

import pyannote_vad

R = pyannote_vad.RATE


class PyannoteVADTest(unittest.TestCase):
    def test_mask_to_regions(self):
        n = 10 * R
        m = np.zeros(100, bool)
        m[10:30] = True
        m[33:40] = True
        m[60:61] = True
        r = pyannote_vad.mask_to_regions(m, n)
        self.assertEqual([(x["start"] / R, x["end"] / R) for x in r], [(0.9, 4.1)])
        self.assertEqual(pyannote_vad.mask_to_regions(np.zeros(5, bool), n), [])


if __name__ == "__main__":
    unittest.main()
