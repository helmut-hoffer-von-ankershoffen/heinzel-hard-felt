"""The short beside an article: every article has one, a new one gets its own by itself, and none changes later."""

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import clip  # noqa: E402
import essay  # noqa: E402

T = {k: k for k in "clip_film clip_by clip_album es_sound_on es_sound_off es_youtube_track es_whole_night".split()}


def film(album: str, *tags: str) -> dict:
    more = f"https://latent-heinzels.com{{lang}}/{album}/"
    return {"album": album, "title": "T", "film": "https://latent-heinzels.com/media/a.mp4", "still": "/favicon.svg", "youtube": "https://www.youtube.com/watch?v=V", "more": more, "way": "album", "tags": list(tags)}


def post(slug: str, day: str, *tags: str) -> SimpleNamespace:
    return SimpleNamespace(slug=slug, date=date.fromisoformat(day), tags=list(tags))


class Clips(unittest.TestCase):
    def setUp(self) -> None:
        self.kept = clip._RAW, essay._RAW, essay._TUBE
        essay._RAW = {"an-essay": {"no": 5, "title": "Summit", "film": "https://latent-heinzels.com/media/film-05-1a2b3c4d.mp4"}}
        essay._TUBE = {"5": "https://www.youtube.com/watch?v=S&list=L"}
        clip._RAW = {"front": [], "films": {"a": film("snow", "safety"), "b": film("snow", "safety", "agents")}, "nights": {"night-05": ["breakthroughs"]}, "articles": {"first": "b"}}
        self.posts = [post("third", "2026-12-03", "safety"), post("second", "2026-12-02", "safety"), post("first", "2026-12-01", "agents"), post("an-essay", "2026-12-02")]

    def tearDown(self) -> None:
        clip._RAW, essay._RAW, essay._TUBE = self.kept

    def test_every_article_has_one_and_no_essay(self) -> None:
        self.assertEqual(clip.chosen(self.posts), {"first": "b", "second": "a", "third": "a"})
        self.assertNotIn("an-essay", clip.chosen(self.posts))

    def test_a_later_article_changes_no_earlier_one(self) -> None:
        before = clip.chosen(self.posts)
        after = clip.chosen([post("fourth", "2026-12-04", "music"), post("fifth", "2026-12-05", "breakthroughs"), *self.posts])
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertEqual(after["fourth"], "night-05")  # no tag fits: the least used of all
        self.assertEqual(after["fifth"], "night-05")

    def test_a_new_album_comes_first_everywhere_and_no_page_changes(self) -> None:
        pages = [clip.place(p.slug, T, "de") for p in self.posts]
        clip._RAW["films"] |= {"new-1": film("new", "safety"), "new-2": film("new", "music")}
        self.assertEqual(clip.chosen(self.posts)["first"], "b")  # its films are there, and it is not in front: what was chosen holds
        clip._RAW["front"] = ["new"]
        self.assertEqual({k[:4] for k in clip.chosen(self.posts).values()}, {"new-"})
        self.assertEqual([clip.place(p.slug, T, "de") for p in self.posts], pages)

    def test_the_list_and_the_empty_place(self) -> None:
        said = json.loads(clip.listing(self.posts))
        self.assertEqual(said["articles"], clip.chosen(self.posts))
        self.assertEqual(set(said["films"]), {"a", "b"})  # only what stands somewhere
        self.assertEqual(clip.films()["night-05"]["still"], "/images/essays/film-05.jpg?v=1a2b3c4d")
        self.assertEqual(clip.films()["night-05"]["more"], "https://latent-heinzels.com{lang}/stay-close-until-we-see-the-light/movie/5/")
        empty = clip.place("first", T, "de")
        self.assertIn('data-lang="de"', empty)
        self.assertIn("hidden", empty)
        self.assertNotIn("http", empty)
        self.assertEqual(clip.place("an-essay", T, "en"), "")

    def test_form(self) -> None:
        clip.films = lambda real=clip.films: {k: v | {"still": "/favicon.svg"} for k, v in real().items()}
        self.addCleanup(setattr, clip, "films", clip.films.__defaults__[0])
        good, slugs, tags = clip._RAW, {"first", "an-essay"}, {"safety", "agents", "breakthroughs"}
        clip.check(slugs, tags)
        bad = {"a": film("snow", "safety") | {"youtube": "https://example.org/"}}
        for wrong in ({"articles": {"nowhere": "a"}}, {"articles": {"an-essay": "a"}}, {"articles": {"first": "z"}}, {"nights": {"night-06": []}}, {"front": ["none"]}, {"films": bad}, {"films": {"b": film("snow", "nothing")}}):
            clip._RAW = good | wrong
            with self.assertRaises(SystemExit, msg=str(wrong)):
                clip.check(slugs, tags)

    def test_the_real_list_is_whole(self) -> None:
        clip._RAW, essay._RAW, essay._TUBE = self.kept
        tags = {line.split()[-1] for line in (clip.ROOT / "tags.yaml").read_text(encoding="utf-8").splitlines() if line.startswith("- slug:")}
        clip.check(set(clip._RAW["articles"]), tags)
        self.assertGreater(len(clip._RAW["films"]), 20)


if __name__ == "__main__":
    unittest.main()
