"""Prove that tools/check_languages.py fails when a language falls behind.

Run:  python3 -m unittest tools/test_check_languages.py  (after the build; standard library only).
The tests copy the built tree's text files into a temporary directory; each breaks one thing the way it breaks in real
life (a key dropped from German, a French page not built, the mark gone from the German navigation, a class changed
in Chinese, a translation of a post missing, a German date that became a list) and asserts that the check reports
it. One test runs the whole check on the real tree and asserts that it passes.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_languages as cl

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = cl.ROOT
TEXT = {".html", ".xml", ".json", ".yaml", ".md"}
POST = "no-lock-named"
POST_FILE = "2026-12-05-no-lock-named.md"


QUOTED = "2026-12-07-a-week-to-check.md"


def copy_tree(to: Path) -> None:
    """The sources and the built site without pictures, audio or history."""

    def skip(directory: str, names: list[str]) -> list[str]:
        top = Path(directory) == ROOT
        out = [n for n in names if top and n in {".git", "images", "infra", "drafts", "node_modules", "http:", "parts"}]
        return out + [n for n in names if (Path(directory) / n).is_file() and Path(n).suffix not in TEXT]

    shutil.copytree(ROOT, to, ignore=skip, dirs_exist_ok=True)


class Broken(unittest.TestCase):
    """Every way a language can fall behind is reported."""

    pristine: Path
    holder: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        """Copy the tree once; each test breaks that copy and puts it back."""
        cls.holder = tempfile.TemporaryDirectory()
        cls.pristine = Path(cls.holder.name) / "pristine"
        copy_tree(cls.pristine)

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove the copies."""
        cls.holder.cleanup()

    def setUp(self) -> None:
        """Break the one copy; whatever a test changes is put back after it."""
        self.root = self.pristine
        self.allow = self.root / "tools" / "language_allow.yaml"
        self.saved: dict[Path, bytes] = {}
        self.addCleanup(self.restore)

    def restore(self) -> None:
        """Put back every file a test changed or removed."""
        for path, content in self.saved.items():
            path.write_bytes(content)

    def keep(self, rel: str) -> Path:
        """Remember a file as it was."""
        path = self.root / rel
        self.saved.setdefault(path, path.read_bytes())
        return path

    def remove(self, rel: str) -> None:
        """Delete one file."""
        self.keep(rel).unlink()

    def edit(self, rel: str, change: Callable[[str], str]) -> None:
        """Change one file; a change that changes nothing is a broken test."""
        path = self.keep(rel)
        before = path.read_text(encoding="utf-8")
        after = change(before)
        self.assertNotEqual(before, after, f"the test did not change {rel}")
        path.write_text(after, encoding="utf-8")

    def edit_json(self, rel: str, change: Callable[[object], None]) -> None:
        """Change one JSON file in place."""

        def apply(text: str) -> str:
            data = json.loads(text)
            change(data)
            return json.dumps(data, ensure_ascii=False, indent=1)

        self.edit(rel, apply)

    def found(self, only: str = "^$") -> list[str]:
        """The problems, as printed; by default no page's structure is compared, so a test of the sources is quick."""
        problems = cl.check(self.root, self.allow, 3, only)
        return [f"{where}: [{kind}] {problem}" for where, kind, problem in problems.lines]

    def assert_reported(self, found: list[str], where: str, kind: str, part: str = "") -> None:
        """One of the problems names this file and class (and says this)."""
        hits = [x for x in found if x.startswith(f"{where}: [{kind}]") and part in x]
        self.assertTrue(hits, f"expected {where}: [{kind}] {part!r} in:\n" + "\n".join(found[:20]))

    # --- the copy itself -----------------------------------------------------------------------------------------

    def test_the_untouched_copy_passes(self) -> None:
        """Whatever the other tests find comes from what they broke."""
        self.assertEqual(self.found(only=""), [])

    # --- sources ---------------------------------------------------------------------------------------------------

    def test_key_dropped_from_german(self) -> None:
        """i18n.json: a key in three languages only."""
        self.edit_json("i18n.json", lambda d: d["de"].pop("nav_s_about"))
        self.assert_reported(self.found(), "i18n.json", "missing-key", "nav_s_about: not in de")

    def test_key_added_to_english_only(self) -> None:
        """i18n.json: a new English text that nobody translated."""
        self.edit_json("i18n.json", lambda d: d["en"].update(new_line="A new line"))
        self.assert_reported(self.found(), "i18n.json", "missing-key", "new_line: not in de, fr, zh")

    def test_empty_value(self) -> None:
        """i18n.json: a French text left empty."""
        self.edit_json("i18n.json", lambda d: d["fr"].update(about=" "))
        self.assert_reported(self.found(), "i18n.json", "empty", "about: fr")

    def test_sentence_left_in_english(self) -> None:
        """i18n.json: a long sentence copied, not translated; a name or an address may be the same."""
        self.edit_json("i18n.json", lambda d: d["zh"].update(tagline=d["en"]["tagline"]))
        found = self.found()
        self.assert_reported(found, "i18n.json", "untranslated", "tagline: zh")
        self.assertFalse([x for x in found if "letters_address" in x])

    def test_placeholder_lost(self) -> None:
        """i18n.json: the German lost the {when} the build fills in."""
        self.edit_json("i18n.json", lambda d: d["de"].update(upd_short=d["de"]["upd_short"].replace("{when}", "")))
        self.assert_reported(self.found(), "i18n.json", "placeholder", "upd_short: de")

    def test_bio_without_chinese(self) -> None:
        """authors.yaml: a text held per language lacks one."""
        self.edit_json("authors.yaml", lambda d: d[0]["name_meaning"].pop("zh"))
        self.assert_reported(self.found(), "authors.yaml[0].name_meaning", "missing-language", "no zh")

    def test_crab_line_without_french(self) -> None:
        """worry-or-sweep.yaml: an edition's line in three languages."""
        self.edit_json("worry-or-sweep.yaml", lambda d: d[0]["entries"][0]["line"].pop("fr"))
        self.assert_reported(self.found(), "worry-or-sweep.yaml[0].entries[0].line", "missing-language", "no fr")

    def test_box_with_fewer_german_lines(self) -> None:
        """box.yaml: the critics' exchange is one line shorter in German."""
        self.edit_json("box.yaml", lambda d: d[0]["lines"]["de"].pop())
        self.assert_reported(self.found(), "box.yaml[0].lines", "shape", "de")

    def test_translation_entry_without_german(self) -> None:
        """data/translations.yaml: an English-only text with no German."""
        self.edit_json("data/translations.yaml", lambda d: d[0].pop("de"))
        self.assert_reported(self.found(), "data/translations.yaml[0]", "missing-language", "no de")

    def test_headline_without_translation(self) -> None:
        """worry-or-sweep.yaml: a new outside headline nobody translated."""
        self.edit_json("worry-or-sweep.yaml", lambda d: d[0]["entries"][0].update(headline="A headline from today"))
        self.assert_reported(self.found(), "worry-or-sweep.yaml", "missing-language", "A headline from today")

    def test_timeline_event_without_translation(self) -> None:
        """data/timeline-i18n.yaml: an event that is on the timeline in English only."""
        self.edit_json("data/timeline-i18n.yaml", lambda d: d.pop(next(iter(d))))
        self.assert_reported(self.found(), "data/timeline-i18n.yaml", "missing-language", "no translation of the event")

    def test_tag_without_french_name(self) -> None:
        """tags.yaml: a tag's name in three languages."""
        self.edit("tags.yaml", lambda s: re.sub(r"\n  name_fr: [^\n]*", "", s, count=1))
        self.assert_reported(self.found(), "tags.yaml:frontier-models", "missing-language", "no name_fr")

    def test_post_translation_dropped(self) -> None:
        """posts/: an article in three languages."""
        self.remove(f"posts/fr/{POST_FILE}")
        self.assert_reported(self.found(), f"posts/fr/{POST_FILE}", "missing-file")

    def test_post_translation_with_another_date(self) -> None:
        """posts/: a translation that changes what is not words."""
        self.edit(f"posts/de/{POST_FILE}", lambda s: s.replace("date: 2026-12-05", "date: 2026-12-06", 1))
        self.assert_reported(self.found(), f"posts/de/{POST_FILE}", "frontmatter", "date")

    def test_post_translation_without_a_source_note(self) -> None:
        """posts/: a translation that drops a footnote."""
        self.edit(f"posts/zh/{POST_FILE}", lambda s: s.replace("[[1]]", "", 1))
        self.assert_reported(self.found(), f"posts/zh/{POST_FILE}", "sources")

    def test_page_translation_dropped(self) -> None:
        """pages/: About, the rubric and the legal pages exist per language."""
        self.remove("pages/zh/about.md")
        self.remove("pages/de/rubric.md")
        self.remove("pages/legal/fr/privacy.html")
        found = self.found()
        self.assert_reported(found, "pages/zh/about.md", "missing-file")
        self.assert_reported(found, "pages/de/rubric.md", "missing-file")
        self.assert_reported(found, "pages/legal/fr/privacy.html", "missing-file")

    # --- the built site --------------------------------------------------------------------------------------------

    def test_built_french_page_deleted(self) -> None:
        """A page that exists in three languages."""
        self.remove("fr/about/index.html")
        self.assert_reported(self.found(), "fr/about/index.html", "missing-page", "not in fr")

    def test_article_not_published_in_chinese(self) -> None:
        """An article in fewer than four languages: no page, no feed entry."""
        self.remove(f"zh/{POST}/index.html")
        # the article's own entry, wherever it stands: newer articles go above it
        entry = rf'<entry>(?:(?!</entry>).)*?<link[^>]*/zh/{POST}/".*?</entry>'
        self.edit("zh/feed.xml", lambda s: re.sub(entry, "", s, count=1, flags=re.DOTALL))
        found = self.found()
        self.assert_reported(found, f"zh/{POST}/index.html", "unpublished")
        self.assert_reported(found, "zh/feed.xml", "unpublished", POST)

    def test_sitemap_without_a_language(self) -> None:
        """The sitemap names three language versions of a page."""
        self.edit(
            "sitemap.xml", lambda s: re.sub(r'\n\s*<xhtml:link rel="alternate" hreflang="fr"[^>]*>', "", s, count=1)
        )
        self.assert_reported(self.found(), "sitemap.xml", "alternates")

    def test_page_head_without_an_alternate(self) -> None:
        """A page whose head does not name its Chinese version."""
        self.edit("de/about/index.html", lambda s: re.sub(r'<link rel="alternate" hreflang="zh-Hans"[^>]*>', "", s))
        self.assert_reported(self.found(), "de/about/index.html", "alternates")

    def test_german_page_without_the_navigation_row(self) -> None:
        """The German page lacks the row that stays at the top: what the owner saw on 6 December 2026."""
        self.edit("de/index.html", lambda s: re.sub(r'<div class="sitebar">.*?</nav>\s*</div>', "", s, flags=re.DOTALL))
        found = self.found(only="^index.html$")
        self.assert_reported(found, "de/index.html", "navigation", ".sitebar")
        self.assert_reported(found, "de/index.html", "structure")

    def test_german_navigation_without_its_mark(self) -> None:
        """The mark at the left of the row is gone from the German page."""
        self.edit("de/index.html", lambda s: re.sub(r'<img class="nav-mark"[^>]*>', "", s))
        self.assert_reported(self.found(only="^index.html$"), "de/index.html", "navigation", ".nav-home mark")

    def test_navigation_cannot_be_allowed(self) -> None:
        """No entry of the allow list silences the navigation check."""
        self.edit("de/index.html", lambda s: re.sub(r'<img class="nav-mark"[^>]*>', "", s))
        self.edit_json(
            "tools/language_allow.yaml",
            lambda d: d["drop_subtrees"].append(
                {"selector": "div.sitebar", "langs": ["en", "de", "fr", "zh"], "reason": "x"}
            ),
        )
        self.assert_reported(self.found(only="^index.html$"), "de/index.html", "navigation")

    def test_french_navigation_with_one_item_less(self) -> None:
        """The same items in the same order in every language."""
        self.edit("fr/about/index.html", lambda s: re.sub(r'<a href="/fr/timeline/"[^>]*>.*?</a>', "", s, count=1))
        self.assert_reported(self.found(only="^about/"), "fr/about/index.html", "navigation", "not the English page's")

    def test_language_switch_marks_the_wrong_language(self) -> None:
        """The switch on a German page marks German."""
        self.edit("de/about/index.html", lambda s: s.replace('lang="de" aria-current="page"', 'lang="de"', 1))
        self.assert_reported(self.found(only="^about/"), "de/about/index.html", "navigation", "own language")

    def test_class_changed_in_chinese(self) -> None:
        """One class differs on the Chinese page."""
        self.edit(f"zh/{POST}/index.html", lambda s: s.replace('class="post-body"', 'class="post-body zh-body"', 1))
        self.assert_reported(self.found(only=POST), f"zh/{POST}/index.html", "structure", "zh-body")

    def test_the_set_is_linked_in_the_pages_own_language(self) -> None:
        """A place of the band's DJ set is one target in four languages; the wrong language is another one."""
        norm = cl.Urls(set()).norm
        self.assertEqual(norm("https://latent-heinzels.com/stay-close-until-we-see-the-light/8/", "en"), norm("https://latent-heinzels.com/de/stay-close-until-we-see-the-light/8/", "de"))
        self.assertNotEqual(norm("https://latent-heinzels.com/stay-close-until-we-see-the-light/8/", "en"), norm("https://latent-heinzels.com/stay-close-until-we-see-the-light/8/", "de"))
        self.assertEqual(norm("https://latent-heinzels.com/stay-close-until-we-see-the-light/movie/8/", "en"), norm("https://latent-heinzels.com/zh/stay-close-until-we-see-the-light/movie/8/", "zh"))

    def test_german_date_became_a_list(self) -> None:
        """A German date at the start of a paragraph ("5. Dezember ...") rendered as an ordered list."""
        self.edit(
            f"de/{POST}/index.html",
            lambda s: re.sub(
                r"<p>Am 5\. Dezember (.*?)</p>", r'<ol start="5"><li>Dezember \1</li></ol>', s, count=1, flags=re.DOTALL
            ),
        )
        found = self.found(only=POST)
        self.assert_reported(found, f"de/{POST}/index.html", "structure", "ol [start=5]")

    def test_listen_button_missing_in_french(self) -> None:
        """The reader's tag is gone from the French article."""
        self.edit(
            f"fr/{POST}/index.html",
            lambda s: re.sub(r'<p class="otto-slot[^>]*>.*?</p>', "", s, count=1, flags=re.DOTALL),
        )
        self.assert_reported(self.found(only=POST), f"fr/{POST}/index.html", "structure", "otto-slot")

    def test_lead_image_missing_in_chinese(self) -> None:
        """The article's picture is gone from the Chinese page."""
        self.edit(
            f"zh/{POST}/index.html",
            lambda s: re.sub(r'<figure class="hero".*?</figure>', "", s, count=1, flags=re.DOTALL),
        )
        self.assert_reported(self.found(only=POST), f"zh/{POST}/index.html", "structure", "figure.hero")

    def test_footnote_missing_in_german(self) -> None:
        """A source note is gone from the German article."""
        self.edit(f"de/{POST}/index.html", lambda s: re.sub(r'<sup class="cite">.*?</sup>', "", s, count=1))
        self.assert_reported(self.found(only=POST), f"de/{POST}/index.html", "structure", "sup")

    def test_byline_and_tag_missing_in_french(self) -> None:
        """The author's line and one tag are gone from the French article."""
        self.edit(
            f"fr/{POST}/index.html", lambda s: re.sub(r'<p class="byline">.*?</p>', "", s, count=1, flags=re.DOTALL)
        )
        self.edit(
            f"fr/{POST}/index.html",
            lambda s: re.sub(r'<li><a class="chip" href="/fr/tags/safety/">.*?</li>', "", s, count=1),
        )
        found = self.found(only=POST)
        self.assert_reported(found, f"fr/{POST}/index.html", "structure", "byline")
        self.assert_reported(found, f"fr/{POST}/index.html", "structure", "li ")

    def test_quotations_left_in_english(self) -> None:
        """The German article carries the English article's quotations as they stand (22 December 2026)."""
        english = (self.root / "posts" / QUOTED).read_text(encoding="utf-8")
        said = [q for q in re.findall(r'"([^"]{12,}?)"', cl.running(english)) if len(q.split()) > cl.LONG_WORDS][:20]
        self.edit(f"posts/de/{QUOTED}", lambda s: s.replace("\n## ", "\n" + "".join(f"„{q}“ " for q in said) + "\n\n## ", 1))
        self.assert_reported(self.found(), f"posts/de/{QUOTED}", "quotations", "still in English")

    def test_a_later_change_never_reached_the_french(self) -> None:
        """The English "How this was made" got the totals of two more rounds; the French did not (15 December 2026)."""
        self.edit(f"posts/{QUOTED}", lambda s: s.rstrip() + " The desk's rounds gave 41 and 39, then 41 and 38.\n")
        self.assert_reported(self.found(), f"posts/fr/{QUOTED}", "numbers", "41")

    def test_translation_note_missing(self) -> None:
        """A translated article ends "How this was made" with the note that it is a translation."""

        def drop_last_item(s: str) -> str:
            start = s.index('<details class="how-made"')
            end = s.index("</details>", start)
            last = s.rindex("<li>", start, end)
            return s[:last] + s[s.index("</li>", last) + 5 :]

        self.edit(f"de/{POST}/index.html", drop_last_item)
        self.assert_reported(self.found(only=POST), f"de/{POST}/index.html", "structure")

    def test_german_link_leaves_german(self) -> None:
        """A link on a German page to the English version of a page."""
        self.edit(
            "de/about/index.html",
            lambda s: s.replace('href="/de/precision-and-recall/"', 'href="/precision-and-recall/"', 1),
        )
        self.assert_reported(self.found(only="^about/"), "de/about/index.html", "structure", "/precision-and-recall/")

    def test_another_picture_in_french(self) -> None:
        """The French page shows another picture."""
        self.edit(
            "fr/index.html", lambda s: s.replace('src="/images/cover-600.jpg"', 'src="/images/cover-1200.jpg"', 1)
        )
        self.assert_reported(self.found(only="^index.html$"), "fr/index.html", "structure", "cover-1200")

    def test_another_score_in_german(self) -> None:
        """A judges' mean differs on the German front page (4,3 and 4.3 are the same number; another digit is not)."""

        def bump(match: re.Match[str]) -> str:
            return f"{match[1]}{match[2]},{(int(match[3]) + 1) % 10}"

        self.edit("de/index.html", lambda s: re.sub(r'(<span class="jm"[^>]*>.*?</svg>)(\d)[.,](\d)', bump, s, count=1))
        self.assert_reported(self.found(only="^index.html$"), "de/index.html", "structure", "span.jm")

    def test_another_score_in_the_german_table(self) -> None:
        """The pages of figures are compared number by number: a mean in the German table of scores."""
        self.edit(
            "de/precision-and-recall/index.html",
            lambda s: re.sub(r'(<td class="num">\d[.,])(\d)', lambda m: f"{m[1]}{(int(m[2]) + 1) % 10}", s, count=1),
        )
        found = self.found(only="^precision-and-recall/")
        self.assert_reported(found, "de/precision-and-recall/index.html", "structure", "td.num")

    def test_another_figure_on_the_french_meter(self) -> None:
        """A figure of the usage chart differs in French."""
        self.edit(
            "fr/the-meter/index.html",
            lambda s: re.sub(r'(class="tick tick-y"[^>]*>)(\d)', lambda m: f"{m[1]}{(int(m[2]) + 1) % 10}", s, count=1),
        )
        self.assert_reported(self.found(only="^the-meter/"), "fr/the-meter/index.html", "structure", "text.tick")

    def test_another_date_in_chinese(self) -> None:
        """A machine-readable date differs on the Chinese page."""
        self.edit(f"zh/{POST}/index.html", lambda s: s.replace('datetime="2026-12-05', 'datetime="2026-12-04', 1))
        self.assert_reported(self.found(only=POST), f"zh/{POST}/index.html", "structure", "datetime=2026-12-04")

    def test_redirect_in_english_only(self) -> None:
        """An old address that still sends on in one language and is a page in another."""
        page = (self.root / "de" / "about" / "index.html").read_text(encoding="utf-8")
        self.edit("de/scorecard/index.html", lambda _: page)
        self.assert_reported(self.found(only="^scorecard/"), "fr/scorecard/index.html", "structure", "redirect")

    # --- the allow list --------------------------------------------------------------------------------------------

    def test_allow_entry_needs_a_reason(self) -> None:
        """An exception nobody explained."""
        self.edit_json("tools/language_allow.yaml", lambda d: d["english_only_pages"][0].update(reason=""))
        self.assert_reported(self.found(), "tools/language_allow.yaml", "allow", "no reason")

    def test_allow_entry_that_matches_nothing(self) -> None:
        """An exception that is no longer needed must go."""
        self.edit_json(
            "tools/language_allow.yaml",
            lambda d: d["drop_subtrees"].append({"selector": "div.gone", "langs": ["de"], "reason": "once needed"}),
        )
        self.assert_reported(self.found(only=""), "tools/language_allow.yaml", "allow", "matches nothing")


class Numbers(unittest.TestCase):
    """Dates and numbers read the same in the four notations."""

    def test_dates(self) -> None:
        """5 December 2026 in every language."""
        want = ["2026", "5", "M12"]
        for text in (
            "5 December 2026",
            "5. Dezember 2026",
            "5 décembre 2026",
            "2026年12月5日",
            "5 Dec 2026",
            "2026-12-05",
        ):
            self.assertEqual(cl.numbers(text), want, text)

    def test_a_month_alone_is_a_word(self) -> None:
        """No date in "May you never run out of yarn"; a Chinese chart label "6月" is a name, like "June"."""
        self.assertEqual(cl.numbers("May you never run out of yarn"), [])
        self.assertEqual(cl.numbers("6月"), [])

    def test_decimals_and_thousands(self) -> None:
        """4.3 is 4,3; 1,234 is 1.234 is 1 234."""
        self.assertEqual(cl.numbers("4.3"), cl.numbers("4,3"))
        self.assertEqual(cl.numbers("1,234"), cl.numbers("1.234"))
        self.assertEqual(cl.numbers("1,234"), cl.numbers(f"1{chr(0x202F)}234"))
        self.assertNotEqual(cl.numbers("4,3"), cl.numbers("4,4"))


class RealTree(unittest.TestCase):
    """The tree as it is committed."""

    def test_passes(self) -> None:
        """The four languages agree."""
        problems = cl.check(ROOT)
        self.assertEqual([f"{w}: [{k}] {p}" for w, k, p in problems.lines], [])


if __name__ == "__main__":
    unittest.main()
