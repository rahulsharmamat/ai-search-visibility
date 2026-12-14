import unittest

from asv import robots


class RobotsTest(unittest.TestCase):
    def test_exact_token_not_substring(self):
        # urllib.robotparser would let the Applebot group decide for Applebot-Extended.
        groups = robots.parse("User-agent: Applebot\nAllow: /\n\nUser-agent: *\nDisallow: /\n")
        self.assertTrue(robots.can_fetch(groups, "Applebot"))
        self.assertFalse(robots.can_fetch(groups, "Applebot-Extended"))

    def test_named_group_beats_star_and_is_case_insensitive(self):
        groups = robots.parse("User-agent: *\nDisallow: /\n\nuser-agent: gptbot\nDisallow:\n")
        self.assertTrue(robots.can_fetch(groups, "GPTBot"))
        self.assertFalse(robots.can_fetch(groups, "ClaudeBot"))

    def test_longest_match_wins_and_allow_wins_ties(self):
        groups = robots.parse("User-agent: *\nDisallow: /blog\nAllow: /blog/public\nAllow: /x\nDisallow: /x\n")
        self.assertFalse(robots.can_fetch(groups, "Any", "/blog/draft"))
        self.assertTrue(robots.can_fetch(groups, "Any", "/blog/public/post"))
        self.assertTrue(robots.can_fetch(groups, "Any", "/x"))

    def test_wildcards_and_end_anchor(self):
        groups = robots.parse("User-agent: *\nDisallow: /*.pdf$\n")
        self.assertFalse(robots.can_fetch(groups, "Any", "/files/deck.pdf"))
        self.assertTrue(robots.can_fetch(groups, "Any", "/files/deck.pdf?v=2"))

    def test_grouped_agents_and_comments(self):
        text = "User-agent: GPTBot  # training\nUser-agent: CCBot\nDisallow: / # all\n"
        groups = robots.parse(text)
        self.assertFalse(robots.can_fetch(groups, "GPTBot"))
        self.assertFalse(robots.can_fetch(groups, "CCBot"))
        self.assertTrue(robots.can_fetch(groups, "OAI-SearchBot"))

    def test_empty_file_allows_everything(self):
        self.assertTrue(robots.can_fetch(robots.parse(""), "ClaudeBot"))


if __name__ == "__main__":
    unittest.main()
