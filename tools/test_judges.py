"""Which model gave which score (judges.py, ruling 330): derived, never typed, and readable however many models come.

`python3 tools/test_judges.py --page OUT.html` writes the figures for invented data of five generations, to look at.
"""

import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import judges  # noqa: E402
import scores  # noqa: E402

WORDS = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
PLACES = {"team_href": "/team/", "rubric_href": "/rubric/", "scorecard_href": "/x/", "the_box_href": "/x/"}
MODELS = (("Claude Fable 5.2", "f52"), ("Claude Opus 5.6", "o56"), ("Claude Opus 6", "o6"), ("Claude Opus 6.5", "o65"), ("Claude Fable 7", "f7"))
STAND_IN = ("Claude Opus 5.5", "o55")


def labels(lang: str = "en") -> dict[str, str]:
    return WORDS[lang] | PLACES | {"lang": lang}


def judging(post: str, model: tuple[str, str], day: date, total: int, at: int, role: str = "precision") -> scores.Judging:
    marks = dict.fromkeys(scores.CRITERIA, total // 7)
    for c in scores.CRITERIA[: total % 7]:
        marks[c] += 1
    return scores.Judging(post, role, *model, "1.2", day.isoformat(), 1, marks, dict.fromkeys(marks, ""), total, "", at)


def invented(generations: int = 5, each: int = 14, looked: int | None = None) -> tuple[list[scores.Judging], list[judges.Article]]:
    """Articles and scores of nobody: a new model every `each` articles, one night's stand-in in each stretch, and every
    new model looking back at all older articles (the newest only at the first `looked`)."""
    out, articles, day = [], [], date(2026, 11, 29)
    for g in range(generations):
        older = list(articles)
        for n in range(each):
            i = len(articles)
            articles.append(judges.Article(f"a{i}", day.isoformat(), f"An invented article, number {i + 1}", f"/a{i}/"))
            model = STAND_IN if n == each // 2 else MODELS[g]
            out.append(judging(f"a{i}", model, day, 31 - g + (i * 7 % 4) - 1, len(out)))
            if n == each // 2 + 1 and (looked is None or g < generations - 1):  # the model in the seat, on the stand-in's article
                out.append(judging(f"a{i - 1}", MODELS[g], day, 30 - g, len(out)))
            for a in older[: looked if g == generations - 1 and looked is not None else None][n * 4 : n * 4 + 4]:
                out.append(judging(a.slug, MODELS[g], day, 30 - g + (int(a.slug[1:]) * 5 % 4), len(out)))
            day += timedelta(1)
    return out, articles


def spans(svg: str) -> list[tuple[float, float, float]]:
    """Where each model's name in a drawing begins and ends, and its line."""
    found = re.findall(r'<text class="jd-name( jd-name-end)?" x="([\d.-]+)" y="(\d+)">([^<]*)<', svg)
    return [((float(x) - 6 * len(t), float(x)) if end else (float(x), float(x) + 6 * len(t))) + (float(y),) for end, x, y, t in found]


class WhoJudged(unittest.TestCase):
    def test_the_real_scorecard_of_christmas_2026(self) -> None:
        card = scores.load(ROOT / "scorecard.yaml")
        js = [j for j in card.judgings if j.date <= "2026-12-23"]
        judge = judges.Judge(js, "precision", [judges.Article(p, "2026-12-01", p, "/") for p in {j.post for j in js}])
        self.assertEqual([s.model for s in judge.seats], ["Claude Fable 5.2", "Claude Opus 5.6"])
        self.assertEqual({judge.name[m]: n for m, n in judge.standins.items()}, {"Claude Opus 5.5": 4})
        first = {a.slug: j for a, j in zip(judge.articles, judge.first, strict=True)}
        self.assertFalse([p for p, j in first.items() if j.model == "Claude Opus 5.6" and j.date < "2026-12-22"])
        self.assertEqual((first["on-a-very-old-problem"].model, first["on-a-very-old-problem"].total), ("Claude Fable 5.2", 30))
        self.assertEqual(first["number-theory-goes-back-a-model"].model, "Claude Fable 5.2")  # looked back on the same day
        shared, gens = judge.same()
        self.assertEqual((len(shared), [round(v, 1) for _, v in gens]), (19, [4.4, 4.0]))
        self.assertEqual(judges.progress(judge, labels()), "")
        self.assertEqual(len(judges.Judge(js, "recall", judge.articles).seats), 1)

    def test_the_score_of_the_day_is_the_round_the_article_came_out_with(self) -> None:
        card = scores.load(ROOT / "scorecard.yaml")
        rounds = json.loads((ROOT / "scorecard-history.yaml").read_text(encoding="utf-8"))["posts"]
        for h in rounds:
            if h.get("rounds_continued") or not h.get("published_judging"):
                continue  # the two of the first evening came out with a later round than the one kept there
            for j in h["published_judging"]["judges"]:
                role = j.get("role") or ("recall" if "haiku" in j["model_id"] else "precision")
                js = card.rounds(h["post"], role)
                if js:
                    total = sum(s["score"] for s in j["scores"].values())
                    day = judges.on_day(js)
                    self.assertEqual((day.model_id, day.total), (j["model_id"], total), h["post"])

    def test_a_record_without_its_model_or_day_stops_the_build(self) -> None:
        good = {"post": "a", "role": "precision", "model": "M", "model_id": "m", "date": "2026-12-01", "kind": "final"}
        self.assertEqual(judges.problems([good]), [])
        self.assertEqual(judges.problems(json.loads((ROOT / "scorecard.yaml").read_text(encoding="utf-8"))["records"]), [])
        for key in ("model", "model_id", "date", "post", "role"):
            self.assertIn(f"no {key}", judges.problems([{**good, key: ""}])[0])
        self.assertIn("no date", judges.problems([{**good, "date": "yesterday"}])[0])
        self.assertIn("called", judges.problems([good, {**good, "model": "N"}])[0])
        self.assertIn("by the model of its day", judges.problems([{**good, "kind": "backscore"}])[0])
        self.assertIn("does not say", judges.problems([good, {**good, "model": "N", "model_id": "n"}])[0])


class Figures(unittest.TestCase):
    def test_five_generations_stay_two_lines_and_five_marks(self) -> None:
        js, articles = invented()
        judge = judges.Judge(js, "precision", articles)
        self.assertEqual([s.model for s in judge.seats], [m for m, _ in MODELS])
        self.assertEqual([s.start for s in judge.seats], [0, 14, 28, 42, 56])
        self.assertEqual(judge.standins, {"o55": 5})
        for narrow in (False, True):
            svg = judges.over_time(judge, labels(), 4.0, narrow=narrow)
            ET.fromstring(svg)
            seen = re.sub(r'<g class="jd-old">.*?</g>', "", svg)
            self.assertEqual((svg.count('<g class="jd-old">'), seen.count("<polyline")), (3, 2))
            self.assertEqual(svg.count('class="jd-seat"'), 5)
            for one, two in combinations(spans(svg), 2):
                self.assertTrue(one[2] != two[2] or one[1] < two[0] or two[1] < one[0], (one, two))
        shared, gens = judge.same()
        self.assertEqual((len(shared), len(gens)), (14, 5))
        self.assertIn("jd-all", judges.figures(judge, labels(), 4.0))
        self.assertEqual(len({judge.shape[m] for m in judge.shape}), 6)

    def test_a_look_back_under_way_says_how_far_it_is(self) -> None:
        js, articles = invented(3, 12, looked=7)
        judge = judges.Judge(js, "precision", articles)
        self.assertEqual(judge.newest.model, "Claude Opus 6")
        self.assertIn("7 of 25", judges.figures(judge, labels(), 4.0))  # 24 older articles and the night of a stand-in
        self.assertEqual([s.model for s, _ in judge.same()[1]], ["Claude Fable 5.2", "Claude Opus 5.6"])  # not compared before it has them all
        self.assertIn("has not looked back", "".join(judges.said(judge, 20, labels())))

    def test_a_judge_who_never_changed_has_one_line_and_one_sentence(self) -> None:
        js, articles = invented(1, 9)
        js = [j for j in js if j.model_id != "o55"]
        judge = judges.Judge(js, "precision", articles)
        page = judges.figures(judge, labels(), 4.0)
        self.assertIn("same model since the first day", page)
        self.assertNotIn("jd-gens", page)
        self.assertNotIn("jd-seat", page)

    def test_every_language_has_every_word(self) -> None:
        js, articles = invented(4, 9, looked=5)
        for lang in WORDS:
            page = judges.figures(judges.Judge(js, "precision", articles), labels(lang), 4.0)
            self.assertNotIn("{", page)


def page() -> str:
    js, articles = invented()
    late, more = invented(4, 9, looked=7)
    figures = "".join(
        f'<section class="quality box-front"><h2 class="frame-head">{head}</h2><div class="judge">'
        f'{judges.headline(j, labels(), "")}<div class="judge-figs">{judges.figures(j, labels(), 4.0)}</div></div></section>'
        for head, j in (
            ("INVENTED DATA: five generations", judges.Judge(js, "precision", articles)),
            ("INVENTED DATA: a look back under way", judges.Judge(late, "precision", more)),
        )
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Invented data</title><link rel="stylesheet" href="/style.css"></head><body><main>{figures}</main><script src="/judges.js"></script></body></html>"""


if __name__ == "__main__":
    if sys.argv[1:2] == ["--page"]:
        Path(sys.argv[2]).write_text(page(), encoding="utf-8")
    else:
        unittest.main()
