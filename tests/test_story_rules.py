"""Tests for Story Book Rules S1-S9."""
from __future__ import annotations

from app.services.content.story_rules import build_story_pages


def test_story_rules_s1_to_s9():
    stories = [
        {
            "title": "The Kind Elephant",
            "text": (
                "An elephant lived in a green forest. "
                "One hot day, a little bird lost its nest. "
                "The elephant carefully lifted the nest back to the tree. "
                "The bird sang a happy song and thanked the elephant."
            ),
            "moral": "Kindness brings joy to everyone.",
            "characters": [
                {
                    "name": "elephant",
                    "species": "grey elephant",
                    "colors": "soft grey",
                    "clothing": "blue scarf",
                    "size": "large",
                }
            ],
            "vocabulary": ["forest", "carefully", "lifted", "thanked"],
        },
        {
            "title": "The Clever Ant",
            "text": "An ant found a grain of rice. She carried it home before the rain.",
            "moral": "Work steadily and plan ahead.",
            "characters": [{"name": "ant", "species": "small red ant", "size": "tiny"}],
            "vocabulary": ["grain", "carried", "rain"],
        },
    ]

    result = build_story_pages(stories, grade="Grade 2", language="English")
    pages = result["pages"]
    reports = result["stories"]

    # S9: Two stories start on separate pages
    assert len(reports) == 2
    assert reports[1]["start_page"] > reports[0]["end_page"]

    # S2: Story beat pages have NO key_words, did_you_know, or moral
    beat_pages = [p for p in pages if "story_beat" in p["components"]]
    assert len(beat_pages) >= 3
    for bp in beat_pages:
        assert "key_words" not in bp["components"]
        assert "did_you_know" not in bp["components"]
        assert "moral" not in bp["components"]
        # S5: Wordless illustration prompt
        assert "NO TEXT" in bp["illustration_prompt"]

    # S4: Consistent character description copied into every beat mentioning elephant
    elephant_beats = [p for p in beat_pages if "elephant" in p["text"].lower()]
    assert len(elephant_beats) >= 2
    for eb in elephant_beats:
        assert "blue scarf" in eb["illustration_prompt"]
        assert "soft grey" in eb["illustration_prompt"]

    # S7: Post-story Think About It + Moral & Retell pages exist for each story
    assert sum(1 for p in pages if "think_about_it" in p["components"]) == 2
    assert sum(1 for p in pages if "moral" in p["components"] and "retell_order" in p["components"]) == 2
