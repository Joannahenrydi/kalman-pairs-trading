import subprocess
import sys
import unittest
from pathlib import Path

from verify import check, random_stream

BINARY = Path(sys.argv.pop(1))


class BookTests(unittest.TestCase):
    def test_fifo_and_crossing(self):
        rows = check(
            BINARY,
            [
                ("L", 9, "S", 101, 3),
                ("L", 2, "S", 101, 4),
                ("L", 4, "S", 102, 2),
                ("L", 1, "B", 102, 5),
                ("M", 5, "B", 0, 10),
            ],
        )
        self.assertEqual(rows[3], "OK 0 101 9:1:101:3 2:1:101:2")
        self.assertEqual(rows[4], "OK 0 0 2:5:101:2 4:5:102:2")

    def test_cancel_partial_and_reject(self):
        rows = check(
            BINARY,
            [
                ("L", 1, "B", 100, 7),
                ("L", 2, "B", 100, 2),
                ("M", 3, "S", 0, 1),
                ("C", 1, "-", 0, 0),
                ("C", 1, "-", 0, 0),
                ("L", 1, "B", 102, 1),
                ("L", 8, "S", 99, -1),
                ("L", 9, "S", 99, 5),
            ],
        )
        self.assertEqual(rows[4:7], ["REJECT 100 0"] * 3)
        self.assertEqual(rows[-1], "REST S 9 99 3")

    def test_malformed(self):
        self.assertEqual(
            subprocess.run([str(BINARY.resolve())], check=False, input=b"L bad\n").returncode, 2
        )

    def test_random(self):
        check(BINARY, list(random_stream(20000)))


if __name__ == "__main__":
    unittest.main()
