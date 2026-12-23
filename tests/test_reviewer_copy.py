import os
import unittest

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, SKILL  # noqa: E402


def body(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---\n"):
        text = text[text.index("\n---\n", 4) + 5:]
    return text.strip()


class ReviewerCopy(unittest.TestCase):
    def test_skill_copy_matches_agent_body(self):
        agent = body(os.path.join(PLUGIN, "agents", "qc-critic.md"))
        copy = body(os.path.join(SKILL, "references", "qc-critic.md"))
        self.assertEqual(copy, agent, "references/qc-critic.md drifted from agents/qc-critic.md")


if __name__ == "__main__":
    unittest.main()
