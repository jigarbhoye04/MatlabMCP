import unittest

import numpy as np

from tool_output import bound_array, bound_text


class ToolOutputTests(unittest.TestCase):
    def test_keeps_small_arrays_in_the_existing_format(self):
        self.assertEqual(bound_array(np.array([[1.0, 2.0, 3.0]]), 3), {"value": [1.0, 2.0, 3.0]})
        self.assertEqual(bound_array(np.array([[True]]), 1), {"value": True})

    def test_previews_large_arrays_in_matlab_linear_index_order(self):
        self.assertEqual(
            bound_array(np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]), 3),
            {"value": [1.0, 4.0, 2.0], "truncated": True, "size": [2, 3], "numel": 6},
        )

    def test_keeps_text_within_the_limit(self):
        self.assertEqual(bound_text("abc", 3), {"text": "abc", "truncated": False})

    def test_keeps_the_beginning_and_end_of_long_text(self):
        self.assertEqual(
            bound_text("a" * 50 + "b" * 50, 40),
            {"text": "aaa\n... [93 characters omitted] ...\nbbbb", "truncated": True, "total_chars": 100},
        )

    def test_never_returns_more_than_the_limit(self):
        cases = [(length, limit) for length in (2, 10, 99) for limit in range(1, length)]
        cases += [(100_000, limit) for limit in (1, 32, 33, 34, 35, 20_000, 99_999)]
        for length, limit in cases:
            self.assertLessEqual(len(bound_text("x" * length, limit)["text"]), limit, (length, limit))


if __name__ == "__main__":
    unittest.main()
