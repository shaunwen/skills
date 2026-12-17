import json
import math
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "learn-and-note" / "scripts"))

from buzan_mindmap import MAX_WORD_TILT_DEG, MindMap  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


def spec_with(branches):
    return {"center": {"title": "TOPIC", "icon": "💡"}, "branches": branches}


def three_branches():
    return [
        {"word": "alpha", "icon": "🅰", "children": [{"word": "one", "children": [{"word": "deep"}]}, {"word": "two"}]},
        {"word": "beta", "children": [{"word": "three"}]},
        {"word": "gamma", "children": [{"word": "four"}, {"word": "five"}]},
    ]


class BuzanMindMapTest(unittest.TestCase):
    def test_render_is_well_formed_svg_holding_every_word(self):
        # GIVEN a map with three branches, sub-branches and one twig
        mind_map = MindMap(spec_with(three_branches()))

        # WHEN it is rendered
        root = ET.fromstring(mind_map.render())

        # THEN the SVG parses and every key word is drawn
        drawn = " ".join(root.itertext())
        for word in ["TOPIC", "ALPHA", "BETA", "GAMMA", "one", "two", "three", "four", "five", "deep"]:
            self.assertIn(word, drawn)

    def test_each_main_branch_gets_its_own_colour(self):
        # GIVEN a map with three main branches and no colours set
        mind_map = MindMap(spec_with(three_branches()))

        # WHEN it is rendered
        mind_map.render()

        # THEN the three branches have three different colours
        self.assertEqual(len({branch.color for branch in mind_map.branches}), 3)

    def test_branches_split_clockwise_between_right_and_left(self):
        # GIVEN a map with three main branches
        mind_map = MindMap(spec_with(three_branches()))

        # WHEN the sides are worked out
        right, left = mind_map.sides()

        # THEN the first two sit on the right and the last on the left
        self.assertEqual([b.word for b in right], ["ALPHA", "BETA"])
        self.assertEqual([b.word for b in left], ["GAMMA"])

    def test_view_box_contains_the_far_ends_of_both_sides(self):
        # GIVEN a map with a long word on the left side
        branches = three_branches()
        branches[2]["children"].append({"word": "extraordinarily-long-word"})
        mind_map = MindMap(spec_with(branches))

        # WHEN it is rendered
        root = ET.fromstring(mind_map.render())

        # THEN the view box reaches past the drawn bounds on every side
        x, y, width, height = (float(v) for v in root.get("viewBox").split())
        self.assertLess(x, mind_map.bounds.x0)
        self.assertGreater(x + width, mind_map.bounds.x1)
        self.assertLess(y, mind_map.bounds.y0)
        self.assertGreater(y + height, mind_map.bounds.y1)

    def test_spec_round_trips_through_metadata(self):
        # GIVEN a map spec
        spec = spec_with(three_branches())

        # WHEN it is rendered
        root = ET.fromstring(MindMap(spec).render())

        # THEN the SVG metadata holds the same spec
        self.assertEqual(json.loads(root.find(f"{SVG}metadata").text), spec)

    def test_wordy_line_is_reported(self):
        # GIVEN a branch whose label is a sentence
        branches = three_branches()
        branches[0]["children"][0]["word"] = "this is a whole sentence"

        # WHEN the map is checked
        warnings = MindMap(spec_with(branches)).warnings()

        # THEN the wordy label is named
        self.assertEqual(len(warnings), 1)
        self.assertIn("this is a whole sentence", warnings[0])

    def test_too_few_main_branches_is_reported(self):
        # GIVEN a map with two main branches
        mind_map = MindMap(spec_with(three_branches()[:2]))

        # WHEN the map is checked
        warnings = mind_map.warnings()

        # THEN the branch count is reported
        self.assertEqual(len(warnings), 1)
        self.assertIn("2 main branches", warnings[0])

    def test_two_word_line_is_reported(self):
        # GIVEN a sub-branch labelled with two words
        branches = three_branches()
        branches[1]["children"][0]["word"] = "cold plunge"

        # WHEN the map is checked
        warnings = MindMap(spec_with(branches)).warnings()

        # THEN that label is reported as breaking the one-word rule
        self.assertEqual(len(warnings), 1)
        self.assertIn("cold plunge", warnings[0])

    def test_main_branch_words_stay_close_to_upright(self):
        # GIVEN a map with eight main branches, so the outer ones leave the centre steeply
        branches = [{"word": f"branch{n}", "children": [{"word": "a"}, {"word": "b"}, {"word": "c"}]} for n in range(8)]
        mind_map = MindMap(spec_with(branches))

        # WHEN it is rendered
        mind_map.render()

        # THEN the line each main word sits on never tilts far from horizontal, and reads left to right
        for branch in mind_map.branches:
            path = branch.word_path
            for (x0, y0), (x1, y1) in zip(path, path[1:]):
                self.assertGreater(x1, x0)
                tilt = math.degrees(math.atan2(abs(y1 - y0), x1 - x0))
                self.assertLessEqual(tilt, MAX_WORD_TILT_DEG + 4)

    def test_link_draws_a_dashed_arrow_between_two_branches(self):
        # GIVEN a map with a link from a twig to another main branch
        spec = spec_with(three_branches())
        spec["links"] = [{"from": "alpha/one/deep", "to": "GAMMA", "label": "feeds"}]

        # WHEN it is rendered
        root = ET.fromstring(MindMap(spec).render())

        # THEN one dashed link line, one arrowhead and the label are drawn
        classes = [element.get("class") for element in root.iter()]
        self.assertEqual(classes.count("bzm-link"), 1)
        self.assertEqual(classes.count("bzm-arrow"), 1)
        self.assertIn("feeds", " ".join(root.itertext()))

    def test_link_to_a_missing_branch_is_an_error(self):
        # GIVEN a link whose target does not exist
        spec = spec_with(three_branches())
        spec["links"] = [{"from": "alpha", "to": "delta"}]

        # WHEN it is rendered
        # THEN rendering fails and names the missing branch
        with self.assertRaisesRegex(ValueError, "delta"):
            MindMap(spec).render()


if __name__ == "__main__":
    unittest.main()
