import unittest

from matlab_session import select_shared_matlab_session


class SharedMatlabSessionTests(unittest.TestCase):
    def test_selects_each_named_session_regardless_of_discovery_order(self):
        sessions = ("AgentC", "AgentA", "AgentB")
        for requested_name in ("AgentA", "AgentB", "AgentC"):
            with self.subTest(requested_name=requested_name):
                self.assertEqual(
                    select_shared_matlab_session(sessions, requested_name),
                    requested_name,
                )

    def test_implicitly_selects_the_only_shared_session(self):
        self.assertEqual(select_shared_matlab_session(("AgentA",), None), "AgentA")

    def test_no_session_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "No shared MATLAB sessions found"):
            select_shared_matlab_session((), None)

    def test_multiple_sessions_require_an_explicit_name(self):
        with self.assertRaisesRegex(ValueError, "--matlab-session NAME"):
            select_shared_matlab_session(("AgentA", "AgentB"), None)

    def test_explicit_name_never_falls_back_to_the_only_session(self):
        for requested_name in ("AgentB", "agenta", ""):
            with (
                self.subTest(requested_name=requested_name),
                self.assertRaisesRegex(ValueError, "No shared MATLAB session named"),
            ):
                select_shared_matlab_session(("AgentA",), requested_name)
