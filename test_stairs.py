import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from stairs import Diagnostics, Pilot, VERSION


class PilotTests(unittest.TestCase):
    def test_edge_confirmation(self):
        pilot = Pilot()
        self.assertEqual(pilot.filter_marks([(579, 630)], 2), [])
        self.assertEqual(pilot.filter_marks([(580, 635)], 2.03), [(580, 635)])

    def test_fast_reversal(self):
        pilot = Pilot()
        self.assertEqual(pilot.smooth(166, 1, "circle"), 98)
        self.assertEqual(pilot.smooth(-18, 1.04, "circle"), 0)
        self.assertEqual(pilot.smooth(-18, 1.16, "circle"), -18)

    def test_round_rotation(self):
        frame = np.zeros((1068, 602, 4), np.uint8)
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(4):
                debug = Diagnostics()
                debug.record(frame, 0, sent=0, frame_id=1)
                debug.save(folder, str(index), [602, 1068])
            for index, name in enumerate(("third", "previous", "last"), 1):
                with zipfile.ZipFile(folder / (name + "-round.zip")) as archive:
                    summary = json.loads(archive.read("summary.json"))
                    self.assertEqual(summary["reason"], str(index))
                    self.assertEqual(summary["version"], VERSION)
                    self.assertIn("scores.png", archive.namelist())
