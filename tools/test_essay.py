"""Essays: the form is held, each comes on its day by itself, and the page has its track, its film and its bets."""

import os
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import essay  # noqa: E402

FOUR = {"en": "a", "de": "b", "fr": "c", "zh": "d"}
WORDS = "track nth set play pause seek film sound_on sound_off whole_night whole_set youtube youtube_track bets bets_note decides series all hear_night hear_set out coming".split()


def entry(no: int, **over: object) -> dict:
    bet = {"bet": FOUR, "odds": 65, "decides": "https://www.example.org/count", "silent": FOUR}
    row = {"no": no, "online": "2026-12-24", "teased": False, "title": "T", "place": FOUR, "audio": "https://latent-heinzels.com/media/x.mp3", "seconds": 362, "bets": [bet, bet | {"decides": ""}]}
    return row | over


def post(slug: str, day: str) -> SimpleNamespace:
    v = SimpleNamespace(title=slug.title(), description="One line.", author="Ada", hero_alt="")
    return SimpleNamespace(slug=slug, date=date.fromisoformat(day), versions=dict.fromkeys(FOUR, v), path=lambda lang: f"/{lang}/{slug}/")


class Essays(unittest.TestCase):
    def setUp(self) -> None:
        essay._TUBE = {"0": "https://www.youtube.com/playlist?list=L", "1": "https://www.youtube.com/watch?v=V&list=L", "8": "https://youtu.be/F?t=1547"}
        essay._RAW = {"opening": entry(0, teased=True), "one": entry(1), "eight": entry(8, teased=True, film="https://latent-heinzels.com/media/film-08-1a2b3c4d.mp4", film_seconds=69, film_shows="A yard.")}
        self.t = {f"es_{k}": f"{k} {{n}}" for k in WORDS}
        self.posts = [post("eight", "2026-12-28"), post("one", "2026-12-25"), post("opening", "2026-12-24"), post("article", "2026-12-23")]
        self.day("2026-12-24")

    def tearDown(self) -> None:
        os.environ.pop("HARD_FELT_TODAY", None)

    def day(self, today: str) -> None:
        os.environ["HARD_FELT_TODAY"] = today

    def lists(self) -> list[str]:
        return [p.slug for p in essay.posts_of(self.posts)]

    def test_form(self) -> None:
        slugs = {p.slug for p in self.posts}
        essay.check(slugs)
        for wrong in ({"no": 8}, {"no": 15}, {"extra": 1}, {"online": "2026-12-25"}, {"place": {"en": "a"}}, {"bets": [entry(1)["bets"][0] | {"odds": 100}]}):
            essay._RAW["one"] = entry(1) | wrong
            with self.assertRaises(SystemExit, msg=str(wrong)):
                essay.check(slugs)
        essay._RAW = {"nowhere": entry(1)}
        with self.assertRaises(SystemExit):
            essay.check(slugs)

    def test_each_comes_on_its_day_by_itself(self) -> None:
        self.assertEqual(self.lists(), ["opening", "article"])
        self.day("2026-12-25")
        self.assertEqual(self.lists(), ["one", "opening", "article"])
        self.day("2026-12-31")
        self.assertEqual(self.lists(), ["eight", "one", "opening", "article"])

    def test_an_essay_never_leads_the_front_page(self) -> None:
        self.assertEqual([p.slug for p in essay.first(essay.posts_of(self.posts))], ["article", "opening"])

    def test_the_true_day_for_search_engines(self) -> None:
        self.assertEqual([str(essay.online(p)) for p in self.posts], ["2026-12-24"] * 3 + ["2026-12-23"])

    def test_only_the_teased_stand_on_the_front_page_before_their_day(self) -> None:
        html = essay.band(self.posts, self.t, "en", lambda d, _: d.isoformat(), lambda p, alt: "")
        self.assertIn("/en/opening/", html)
        self.assertIn("/en/eight/", html)
        self.assertNotIn("/en/one/", html)
        self.assertEqual([p.slug for p in essay.teased(self.posts)], ["opening", "eight"])
        self.day("2026-12-28")  # all teased are out and in the list below; a row of them would run oldest first and fail the build
        self.assertEqual(essay.band(self.posts, self.t, "en", lambda d, _: d.isoformat(), lambda p, alt: ""), "")

    def test_the_day_s_essay_waits_in_a_template_until_the_evening_s_build(self) -> None:
        html = essay.due(self.posts, lambda name: "1", lambda p: f"<li>{p.slug}</li>")
        self.assertEqual(html.count("<template"), 2)
        self.assertLess(html.index('data-essay-day="2026-12-25"'), html.index('data-essay-day="2026-12-28"'))
        self.assertIn("/essay-due.js", html)
        self.day("2026-12-31")
        self.assertEqual(essay.due(self.posts, str, str), "")

    def test_the_list_out_and_coming(self) -> None:
        html = essay.overview(self.posts, self.t, "de", lambda d, _: d.isoformat(), lambda p, alt: "")
        self.assertLess(html.index("/de/opening/"), html.index("es_coming"))
        self.assertLess(html.index("es_coming"), html.index("/de/one/"))
        self.assertNotIn('datetime="2026-12-28"', html)  # a day to come is a plan, no date of a page
        self.day("2027-01-01")
        self.assertNotIn("es_coming", essay.overview(self.posts, self.t, "de", lambda d, _: d.isoformat(), lambda p, alt: ""))

    def test_the_page(self) -> None:
        html = essay.player("eight", self.t, "de")
        self.assertIn("latent-heinzels.com/de/stay-close-until-we-see-the-light/8/", html)
        self.assertIn("6:02", html)
        self.assertIn('preload="none"', html)
        body = essay.with_film("".join(f"<p>{n}</p>\n" for n in range(9)), "eight", self.t, "en")
        self.assertLess(body.index("<p>2</p>"), body.index("es-film"))
        self.assertLess(body.index("es-film"), body.index("<p>4</p>"))
        self.assertIn("/movie/8/", body)
        self.assertIn("/images/essays/film-08.jpg?v=1a2b3c4d", body)
        said = essay.film_ld(self.posts[0], self.t, "en", "https://hard-felt.com")[0]
        self.assertEqual((said["@type"], said["duration"]), ("VideoObject", "PT69S"))
        self.assertEqual(essay.film_ld(self.posts[3], self.t, "en", ""), [])
        self.assertNotIn(" src=", body.split("<noscript>")[0].split("<video")[1])  # nothing loads before it is seen
        self.assertIn("/movie/1/", essay.film("one", self.t, "en"))
        self.assertNotIn("<video", essay.film("one", self.t, "en"))
        self.assertEqual(essay.bets("one", self.t, "zh").count("<li"), 2)
        self.assertIn(">example.org<", essay.bets("one", self.t, "zh"))

    def test_one_button_to_youtube_and_nothing_loaded_from_there(self) -> None:
        for slug, words, address in (("one", "youtube_track", "https://www.youtube.com/watch?v=V&amp;list=L"), ("opening", "youtube", "https://www.youtube.com/playlist?list=L")):
            figure = essay.film(slug, self.t, "de")
            self.assertEqual(figure.count("youtu"), 2)  # its address and its word
            self.assertIn(f'<a class="es-tube" target="_blank" rel="noopener" href="{address}">', figure)
            self.assertIn(f"</svg>{words} {{n}}</a>", figure)
        essay._TUBE.pop("1")
        with self.assertRaises(SystemExit):
            essay.check({"opening", "one", "eight"})

    def test_an_article_stays_as_it_is(self) -> None:
        self.assertEqual([essay.player("article", self.t, "en"), essay.bets("article", self.t, "en"), essay.series_line("article", self.t, "en"), essay.head_tags("article", str)], [""] * 4)
        self.assertEqual(essay.with_film("<p>x</p>\n", "article", self.t, "en"), "<p>x</p>\n")


if __name__ == "__main__":
    unittest.main()
