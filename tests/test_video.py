import unittest
from unittest import mock

from backend.app import handle
from backend.modules import video


class VideoTests(unittest.TestCase):
    def test_video_uses_shared_scoring(self):
        d = handle("/api/analyze", {"name": "Asha", "resume": "Skills\nPython, SQL", "role": "Backend Engineer"})
        sid = {"session": d["session"]}
        with mock.patch.object(video, "start", return_value="a1"), mock.patch.object(video, "delete"):
            handle("/api/video/start", sid)
            from backend.app import SESSIONS
            q = SESSIONS[d["session"]]["video_plan"][0]["question"]
            msgs = [{"sender": "ai", "message": q}, {"sender": "user", "message": "I used it because it is reliable."}]
            with mock.patch.object(video, "transcript", return_value=msgs):
                out = handle("/api/video/finish", sid)
        self.assertEqual(out["mode"], "video")
        self.assertEqual(len(out["report"]["questions"]), 1)
        self.assertTrue(out["report"]["partial"])

    def test_empty_name_rejected(self):
        with self.assertRaises(ValueError):
            handle("/api/analyze", {"name": " ", "resume": "Skills\nPython", "role": "Backend Engineer"})
