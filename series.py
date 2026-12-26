"""The Heinzelmännchen's series (rulings 134 to 139): an index of series, a page per series and per item, and Atom feeds.

The data contract is `data/series.json` (JSON, which is valid YAML), written by the private repository's renderer;
SERIES.md describes it. This module only reads it. With no `data/series.json` the build makes no series page at all.

Two guards are the build's, not the producer's:
- an item goes on the site only with `"approved": true` (the owner's yes), and a series only with an approved item;
- every Short is on the site in all four languages, its cards and film drawn in that language (the item's and the
  series' `i18n`), and with its words as real text on every one of its pages, or the build fails;
- a series whose `reveal` is not `public` fails the build: sealed Universe material never reaches a page.

A preview of every item, approved or not, into the site's own tree, for a local look and never for a commit:

    uv run --with markdown python series.py --data tools/fixtures/series/series.json --drafts

`--drafts` marks the pages "Preview, not published" and `noindex`; `git status` then shows series/ as new: leave it
uncommitted and delete it (`rm -r series`).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from urllib.parse import quote

import shop

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "series.json"
SET = ROOT / "data" / "set.json"  # the places of the band's DJ set, by track number, for the Shorts that belong to it
STORE = "https://latent-heinzels.com/media/hard-felt/shorts/media/"  # films too large for this repository (SERIES.md)
STORED = re.compile(re.escape(STORE) + r"(?:(?:de|fr|zh)-)?[a-z0-9-]+-[0-9a-f]{8}\.mp4")
BEFORE, AFTER = 3, 8  # a Short's own page carries this many of its neighbours; shorts.js fetches the others from /shorts/
POSTERS = ROOT / "data" / "posters"  # each film's first frame, made once by the build and committed
VERSION = 1
KINDS = ("card", "comic", "postcard", "reel")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TITLE_WIDTH = 70  # the build's limit for <title>
ITEM_TITLE = 48  # the contract's limit for an item's title
HOUSE_LINE = "AI-made. Written at night, while you slept."

# The strings of the series pages: English here, German, French and Chinese below with the same keys.
EN = {
    "stay_three": "Three down.",
    "stay_three_line": "They make a new one most days.",
    "stay_more": "Want the next one, too?",
    "stay_more_line": "A new Short comes most days, here, on Instagram and on YouTube.",
    "stay_call": "Follow us on {way}",
    "stay_letter": "The stories by email",
    "story": "The story behind it",
    "from_set": "From track {n}, {where}",
    "set_and": ", ",
    "index_title": "Shorts",
    "index_intro": "The Heinzelmännchen's Shorts: one signed line, card, strip or postcard at a time, sent by Hard Felt.",
    "no": "No.",
    "signed": "Signed by",
    "sent_by": "Sent by Hard Felt",
    "items": "items",
    "item": "item",
    "film": "Film, with sound",
    "film_silent": "Film, silent",
    "slides": "Slides",
    "sources": "Sources",
    "from_article": "From the article",
    "elsewhere": "Also posted on",
    "follow": "Follow",
    "subscribe": "Subscribe",
    "feed": "RSS of these Shorts",
    "all_feed": "RSS of all Shorts",
    "back_series": "All items of",
    "back_index": "All series",
    "previous": "Previous",
    "next": "Next",
    "preview": "Preview, not published. The owner has not approved this item.",
    "preview_all": "Preview, not published: built with items the owner has not approved.",
    "label": HOUSE_LINE,
    "genre": "Genre",
    "cadence": "Cadence",
    "format": "Format",
    "share": "Share",
    "share_copy": "Copy link",
    "share_copied": "Copied",
    "share_mail": "Email",
    "share_messages": "Messages",
    "share_failed": "Copy the address from the bar above",
    "back": "Back",
    "back_blog": "Back to Blog",
    "only": "Only this series",
    "unfilter": "Show all Shorts",
    "prev_short": "Previous Short",
    "next_short": "Next Short",
    "close": "Close",
    "filter": "Show",
    "all": "All Shorts",
    "like": "Like",
    "sound": "Sound on or off",
    "play": "Play with sound",
    "more": "Words and sources",
    "pages": "Pages",
    "end": "That is every Short for now. The next one is still being felted.",
    "shop_line": "Tokens do not buy themselves.",
    "shop_go": "Go shopping",
    "shop_sub": "Mugs, totes, tees and stickers from the Shorts.",
    "shop_alt": "A felt Heinzelmännchen counts coins into a jar at a small wooden table.",
    "end_home": "Back to Hard Felt",
    "makers": "Who makes them",
    "watch": "Watch as Shorts",
    "transcript": "The words on the cards",
    "spoken": "The words of the film",
    "said_friend": "Become a friend of the Heinzelmännchen",
    "and": " and ",
    "number": "No. {n}",
    "share_text": "{series} by {who}, sent by Hard Felt.",
    "item_meta": "{title}: {words}",
    "series_meta": "{series}, a series by {who}: {description}",
    "stop": ". ",
}
DE = {
    "stay_three": "Drei geschafft.",
    "stay_three_line": "An den meisten Tagen machen sie einen neuen.",
    "stay_more": "Willst du auch den nächsten?",
    "stay_more_line": "An den meisten Tagen kommt ein neuer Short, hier, auf Instagram und auf YouTube.",
    "stay_call": "Folg uns auf {way}",
    "stay_letter": "Die Geschichten per Mail",
    "story": "Die Geschichte dahinter",
    "from_set": "Aus Track {n}, {where}",
    "set_and": ", ",
    "index_title": "Shorts",
    "index_intro": "Die Shorts der Heinzelmännchen: eine signierte Zeile, Karte, Bildfolge oder Postkarte nach der anderen, verschickt von Hard Felt.",
    "no": "Nr.",
    "signed": "Gezeichnet:",
    "sent_by": "Verschickt von Hard Felt",
    "items": "Folgen",
    "item": "Folge",
    "film": "Film, mit Ton",
    "film_silent": "Film, ohne Ton",
    "slides": "Seiten",
    "sources": "Quellen",
    "from_article": "Aus dem Artikel",
    "elsewhere": "Auch gepostet auf",
    "follow": "Folgen",
    "subscribe": "Abonnieren",
    "feed": "RSS dieser Shorts",
    "all_feed": "RSS aller Shorts",
    "back_series": "Alle Folgen von",
    "back_index": "Alle Reihen",
    "previous": "Zurück",
    "next": "Weiter",
    "preview": "Vorschau, nicht veröffentlicht. Noch nicht freigegeben.",
    "preview_all": "Vorschau, nicht veröffentlicht: mit nicht freigegebenen Folgen gebaut.",
    "label": "Mit KI gemacht. Nachts geschrieben, während du schliefst.",
    "genre": "Art",
    "cadence": "Rhythmus",
    "format": "Format",
    "share": "Teilen",
    "share_copy": "Link kopieren",
    "share_copied": "Kopiert",
    "share_mail": "E-Mail",
    "share_messages": "Nachrichten",
    "share_failed": "Kopiere die Adresse oben aus der Leiste",
    "back": "Zurück",
    "back_blog": "Zum Blog",
    "only": "Nur diese Reihe",
    "unfilter": "Alle Shorts zeigen",
    "prev_short": "Voriger Short",
    "next_short": "Nächster Short",
    "close": "Schließen",
    "filter": "Anzeigen",
    "all": "Alle Shorts",
    "like": "Gefällt mir",
    "sound": "Ton an oder aus",
    "play": "Mit Ton abspielen",
    "more": "Text und Quellen",
    "pages": "Seiten",
    "end": "Das waren vorerst alle Shorts. Der nächste wird noch gefilzt.",
    "shop_line": "Tokens kaufen sich nicht von selbst.",
    "shop_go": "Shoppen gehen",
    "shop_sub": "Tassen, Taschen, T-Shirts und Sticker aus den Shorts.",
    "shop_alt": "Ein Filz-Heinzelmännchen zählt an einem kleinen Holztisch Münzen in ein Glas.",
    "end_home": "Zurück zu Hard Felt",
    "makers": "Wer sie macht",
    "watch": "Als Shorts ansehen",
    "transcript": "Der Text auf den Karten",
    "spoken": "Die Worte des Films",
    "said_friend": "Bleib bei den Heinzelmännchen",
    "number": "Nr. {n}",
    "share_text": "{series} von {who}, verschickt von Hard Felt.",
    "item_meta": "{title}: {words}",
    "series_meta": "{series}, eine Reihe von {who}: {description}",
    "and": " und ",
    "stop": ". ",
}
FR = {
    "stay_three": "Et de trois.",
    "stay_three_line": "Ils en font un nouveau la plupart des jours.",
    "stay_more": "Voulez-vous aussi le prochain ?",
    "stay_more_line": "Un nouveau Short arrive la plupart des jours, ici, sur Instagram et sur YouTube.",
    "stay_call": "Suivez-nous sur {way}",
    "stay_letter": "Les histoires par e-mail",
    "story": "L’histoire derrière",
    "from_set": "Du morceau {n}, {where}",
    "set_and": ", ",
    "index_title": "Shorts",
    "index_intro": "Les Shorts des Heinzelmännchen : une ligne, une carte, un strip ou une carte postale signés, un à la fois, envoyés par Hard Felt.",
    "no": "N°",
    "signed": "Signé",
    "sent_by": "Envoyé par Hard Felt",
    "items": "épisodes",
    "item": "épisode",
    "film": "Film, avec le son",
    "film_silent": "Film, sans le son",
    "slides": "Pages",
    "sources": "Sources",
    "from_article": "Tiré de l’article",
    "elsewhere": "Aussi publié sur",
    "follow": "Suivre",
    "subscribe": "S’abonner",
    "feed": "RSS de ces Shorts",
    "all_feed": "RSS de tous les Shorts",
    "back_series": "Tous les épisodes de",
    "back_index": "Toutes les séries",
    "previous": "Précédent",
    "next": "Suivant",
    "preview": "Aperçu, non publié. Pas encore approuvé.",
    "preview_all": "Aperçu, non publié : construit avec des épisodes non approuvés.",
    "label": "Fait avec l’IA. Écrit la nuit, pendant que vous dormiez.",
    "genre": "Genre",
    "cadence": "Périodicité",
    "format": "Format",
    "share": "Partager",
    "share_copy": "Copier le lien",
    "share_copied": "Copié",
    "share_mail": "E-mail",
    "share_messages": "Messages",
    "share_failed": "Copiez l’adresse depuis la barre ci-dessus",
    "back": "Retour",
    "back_blog": "Retour au blog",
    "only": "Seulement cette série",
    "unfilter": "Voir tous les Shorts",
    "prev_short": "Short précédent",
    "next_short": "Short suivant",
    "close": "Fermer",
    "filter": "Afficher",
    "all": "Tous les Shorts",
    "like": "J’aime",
    "sound": "Activer ou couper le son",
    "play": "Lire avec le son",
    "more": "Texte et sources",
    "pages": "Pages",
    "end": "Voilà tous les Shorts pour l’instant. Le prochain se feutre encore.",
    "shop_line": "Les tokens ne s’achètent pas tout seuls.",
    "shop_go": "Faire du shopping",
    "shop_sub": "Mugs, sacs, t-shirts et stickers tirés des Shorts.",
    "shop_alt": "Un Heinzelmännchen en feutre compte des pièces dans un bocal, à une petite table en bois.",
    "end_home": "Retour à Hard Felt",
    "makers": "Qui les fait",
    "watch": "Regarder en Shorts",
    "transcript": "Le texte des cartes",
    "spoken": "Les mots du film",
    "said_friend": "Restez avec les Heinzelmännchen",
    "number": "N° {n}",
    "share_text": "{series} par {who}, envoyé par Hard Felt.",
    "item_meta": "{title} : {words}",
    "series_meta": "{series}, une série de {who} : {description}",
    "and": " et ",
    "stop": ". ",
}
ZH = {
    "stay_three": "看完三条了。",
    "stay_three_line": "他们大多数日子都会做一条新的。",
    "stay_more": "下一条也想看吗？",
    "stay_more_line": "大多数日子都有新的短片：在这里、在 Instagram 和 YouTube 上。",
    "stay_call": "在 {way} 关注我们",
    "stay_letter": "用邮件收故事",
    "story": "背后的故事",
    "from_set": "来自第{n}首，{where}",
    "set_and": "，",
    "index_title": "短片",
    "index_intro": "Heinzelmännchen 的短片：一次一句署名的话、一张卡片、一段漫画或一张明信片，由 Hard Felt 发出。",
    "no": "第",
    "signed": "署名：",
    "sent_by": "由 Hard Felt 发出",
    "items": "期",
    "item": "期",
    "film": "视频，有声",
    "film_silent": "视频，无声",
    "slides": "页面",
    "sources": "来源",
    "from_article": "出自文章",
    "elsewhere": "同时发布于",
    "follow": "关注",
    "subscribe": "订阅",
    "feed": "本系列短片的 RSS",
    "all_feed": "全部短片的 RSS",
    "back_series": "查看全部：",
    "back_index": "全部系列",
    "previous": "上一则",
    "next": "下一则",
    "preview": "预览，未发布。尚未获得批准。",
    "preview_all": "预览，未发布：包含未经批准的内容。",
    "label": "AI 制作。写于深夜，趁你熟睡时。",
    "genre": "类型",
    "cadence": "更新频率",
    "format": "形式",
    "share": "分享",
    "share_copy": "复制链接",
    "share_copied": "已复制",
    "share_mail": "邮件",
    "share_messages": "信息",
    "share_failed": "请从上方地址栏复制链接",
    "back": "返回",
    "back_blog": "返回博客",
    "only": "只看本系列",
    "unfilter": "显示全部短片",
    "prev_short": "上一条短片",
    "next_short": "下一条短片",
    "close": "关闭",
    "filter": "显示",
    "all": "全部短片",
    "like": "喜欢",
    "sound": "打开或关闭声音",
    "play": "有声播放",
    "more": "文字与来源",
    "pages": "页面",
    "end": "暂时就是这些短片了。下一条还在擀毡。",
    "shop_line": "token 可不会自己长出来。",
    "shop_go": "去逛逛",
    "shop_sub": "短片里的马克杯、帆布袋、T 恤和贴纸。",
    "shop_alt": "一个毛毡小精灵坐在小木桌前，把硬币数进罐子里。",
    "end_home": "回到 Hard Felt",
    "makers": "它们出自谁手",
    "watch": "以短片方式观看",
    "transcript": "卡片上的文字",
    "spoken": "短片里的话",
    "said_friend": "和 Heinzelmännchen 交个朋友",
    "number": "第{n}期",
    "share_text": "{who} 的《{series}》，由 Hard Felt 发出。",
    "item_meta": "{title}：{words}",
    "series_meta": "《{series}》，{who} 署名的系列：{description}",
    "and": " 和 ",
    "stop": "。",
}
STRINGS = {"en": EN, "de": DE, "fr": FR, "zh": ZH}
LANGS = ("de", "fr", "zh")


class ContractError(SystemExit):
    """The data does not keep the contract."""


def fail(where: str, problem: str) -> ContractError:
    """A contract error, with where it is."""
    return ContractError(f"series: {where}: {problem}")


# --- The contract ---------------------------------------------------------------------------------------------------


@dataclass
class Media:
    """A picture or film file, its path relative to the data file, and what it shows."""

    src: str
    width: int
    height: int
    alt: str


@dataclass
class Film:
    """A short film: the file, its poster (the still) and whether it has sound."""

    src: str
    width: int
    height: int
    sound: bool
    seconds: float
    music: bool = False  # the sound is a real music theme, not the code-made sound the owner rejected
    poster: str = ""  # the first frame of a film in the store, a file beside the data

    @property
    def stored(self) -> bool:
        """The film lies in the media store, not in this repository; its name carries its content's hash."""
        return self.src.startswith("https://")

    @property
    def playable(self) -> bool:
        """Shown on the page: silent, or with real music; otherwise the still stands in until the music exists."""
        return not self.sound or self.music


@dataclass
class Line:
    """One block of the text: who says it (none for a narrator or a quote), the words, a citation for a quote."""

    text: str
    who: str = ""
    cite: str = ""


@dataclass
class Link:
    """A titled link."""

    title: str
    url: str


@dataclass
class Item:
    """One post of a series."""

    n: int
    date: date
    title: str
    kind: str
    still: Media
    slides: list[Media]
    film: Film | None
    lines: list[Line]
    caption: str
    sources: list[Link]
    instagram: str
    youtube: str
    approved: bool
    series: Series | None = None
    transcript: list[str] = field(default_factory=list)  # every word on the cards, in their order
    spoken: bool = False  # somebody speaks in the film: the transcript is what he says, and stands under it
    article: str = ""  # the slug of the Hard Felt article it comes from (ruling 225); the page links it
    set_track: int = 0  # the track of the band's DJ set it belongs to; the page links that place
    order: int = 0  # its place among many published on one day, 1 first; 0 for every other Short
    i18n: dict = field(default_factory=dict)

    @property
    def path(self) -> str:
        """The item's address."""
        assert self.series
        return f"{self.series.pre}/shorts/{self.series.slug}/{self.n}/"

    @property
    def rank(self) -> tuple[date, bool, int, int]:
        """What puts it before another in the stream, highest first: the newer day; within a day the day's own Shorts
        before a set published together, and the set in its own order."""
        return (self.date, not self.order, -self.order, self.n)


@dataclass
class Owner:
    """A signer: the name, and the team page's slug when the character has one."""

    name: str
    team: str = ""


@dataclass
class Series:
    """One series and its items, newest first."""

    slug: str
    title: str
    owners: list[Owner]
    genre: str
    format: str
    cadence: str
    description: str
    accent: str
    cta: Link
    caption_end: str
    instagram: str
    youtube: str
    items: list[Item] = field(default_factory=list)
    i18n: dict = field(default_factory=dict)
    lang: str = "en"

    @property
    def pre(self) -> str:
        """The language's path prefix."""
        return "" if self.lang == "en" else f"/{self.lang}"

    @property
    def path(self) -> str:
        """The series' address."""
        return f"{self.pre}/shorts/{self.slug}/"

    @property
    def signed(self) -> str:
        """The signers' names as one phrase."""
        names = [o.name for o in self.owners]
        joint = STRINGS[self.lang]["and"]
        return joint.join(names) if len(names) < 3 else ", ".join(names[:-1]) + joint + names[-1]


@dataclass
class Channels:
    """The accounts the series post on; empty where none exists yet."""

    instagram: str = ""
    instagram_handle: str = ""
    youtube: str = ""
    youtube_name: str = ""


@dataclass
class Data:
    """The whole file, after the checks."""

    base: Path
    channels: Channels
    series: list[Series]


def need(obj: dict[str, object], key: str, kind: type, where: str) -> object:
    """A required field of the given type."""
    if key not in obj:
        raise fail(where, f"missing `{key}`")
    value = obj[key]
    if kind is float and isinstance(value, int):
        value = float(value)
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise fail(where, f"`{key}` must be {kind.__name__}")
    return value


def opt(obj: dict[str, object], key: str, default: str = "") -> str:
    """An optional string field; null is the default."""
    value = obj.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise fail(str(obj.get("slug") or key), f"`{key}` must be a string or null")
    return value


def https(url: str, where: str) -> str:
    """An absolute https address, or empty."""
    if url and not url.startswith("https://"):
        raise fail(where, f"{url!r} is not an https address")
    return url


def media(obj: object, base: Path, where: str) -> Media:
    """A picture: an existing file beside the data, with its size and alt text."""
    if not isinstance(obj, dict):
        raise fail(where, "a picture must be an object")
    m = Media(
        str(need(obj, "src", str, where)),
        int(need(obj, "width", int, where)),  # type: ignore[call-overload]
        int(need(obj, "height", int, where)),  # type: ignore[call-overload]
        str(need(obj, "alt", str, where)),
    )
    if not m.alt.strip():
        raise fail(where, "a picture needs alt text")
    if not (base / m.src).is_file():
        raise fail(where, f"no file {m.src}")
    return m


def film(obj: object, base: Path, where: str) -> Film | None:
    """A film, if there is one."""
    if obj is None:
        return None
    if not isinstance(obj, dict):
        raise fail(where, "`film` must be an object or null")
    f = Film(
        str(need(obj, "src", str, where)),
        int(need(obj, "width", int, where)),  # type: ignore[call-overload]
        int(need(obj, "height", int, where)),  # type: ignore[call-overload]
        bool(need(obj, "sound", bool, where)),
        float(need(obj, "seconds", float, where)),  # type: ignore[arg-type]
        obj.get("music") is True,
        opt(obj, "poster"),
    )
    if f.stored:
        if not STORED.fullmatch(f.src):
            raise fail(where, f"a film outside this repository is {STORE}<name>-<hash>.mp4")
        if not (base / f.poster).is_file():
            raise fail(where, f"no poster {f.poster!r}: a film in the store needs its first frame beside the data")
        return f
    if not f.src.endswith(".mp4"):
        raise fail(where, "a film is an .mp4 file")
    if not (base / f.src).is_file():
        raise fail(where, f"no file {f.src}")
    return f


def set_places() -> dict[str, dict]:
    """The places of the band's DJ set, by track number."""
    return json.loads(SET.read_text(encoding="utf-8"))["tracks"] if SET.is_file() else {}


def set_home() -> str:
    """The folder of the set on the band's site."""
    return json.loads(SET.read_text(encoding="utf-8"))["home"]


def item(obj: dict[str, object], base: Path, where: str) -> Item:
    """One item, checked."""
    n = int(need(obj, "n", int, where))  # type: ignore[call-overload]
    where = f"{where} No. {n}"
    kind = str(need(obj, "kind", str, where))
    if kind not in KINDS:
        raise fail(where, f"`kind` is one of {', '.join(KINDS)}")
    lines = [
        Line(str(need(x, "text", str, where)), opt(x, "who"), opt(x, "cite"))
        for x in need(obj, "lines", list, where)  # type: ignore[union-attr]
    ]
    if not lines:
        raise fail(where, "an item needs its text (`lines`)")
    sources = [
        Link(str(need(x, "title", str, where)), https(str(need(x, "url", str, where)), where))
        for x in obj.get("sources") or []  # type: ignore[union-attr]
    ]
    for line in lines:
        if line.cite and not sources:
            raise fail(where, "a quoted line needs the source it was copied from")
    track = int(need(obj, "set_track", int, where)) if obj.get("set_track") is not None else 0  # type: ignore[call-overload]
    if track and str(track) not in set_places():
        raise fail(where, f"`set_track` {track} is not a track of the set ({SET.name})")
    title = str(need(obj, "title", str, where))
    if not title.strip() or len(title) > ITEM_TITLE:
        raise fail(where, f"`title` is 1 to {ITEM_TITLE} characters")
    return Item(
        n=n,
        date=date.fromisoformat(str(need(obj, "date", str, where))),
        title=title,
        kind=kind,
        still=media(obj.get("still"), base, f"{where} still"),
        slides=[media(x, base, f"{where} slide") for x in obj.get("slides") or []],  # type: ignore[union-attr]
        film=film(obj.get("film"), base, f"{where} film"),
        lines=lines,
        caption=opt(obj, "caption"),
        sources=sources,
        instagram=https(opt(obj, "instagram"), where),
        youtube=https(opt(obj, "youtube"), where),
        approved=obj.get("approved") is True,
        transcript=[str(x) for x in obj.get("transcript") or []],  # type: ignore[union-attr]
        spoken=obj.get("spoken") is True,
        article=str((obj.get("article") or {}).get("slug", "")),  # type: ignore[union-attr]
        set_track=track,
        order=int(need(obj, "order", int, where)) if obj.get("order") is not None else 0,  # type: ignore[call-overload]
        i18n=dict(obj.get("i18n") or {}),  # type: ignore[arg-type]
    )


def one_series(obj: dict[str, object], base: Path) -> Series:
    """One series and its items, checked."""
    slug = str(need(obj, "slug", str, "a series"))
    if not SLUG.fullmatch(slug):
        raise fail(slug, "the slug is lower case words joined by hyphens")
    if obj.get("reveal") != "public":
        raise fail(slug, "`reveal` must be `public`: sealed or hinted material never reaches the site")
    cta = need(obj, "cta", dict, slug)
    accent = opt(obj, "accent", "#383733")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise fail(slug, "`accent` is a colour like #3c6b3f")
    s = Series(
        slug=slug,
        title=str(need(obj, "title", str, slug)),
        owners=[
            Owner(str(need(o, "name", str, slug)), opt(o, "team"))
            for o in need(obj, "owners", list, slug)  # type: ignore[union-attr]
        ],
        genre=str(need(obj, "genre", str, slug)),
        format=str(need(obj, "format", str, slug)),
        cadence=str(need(obj, "cadence", str, slug)),
        description=str(need(obj, "description", str, slug)),
        accent=accent,
        cta=Link(str(need(cta, "text", str, slug)), str(need(cta, "url", str, slug))),  # type: ignore[arg-type]
        caption_end=opt(obj, "caption_end"),
        instagram=https(opt(obj, "instagram"), slug),
        youtube=https(opt(obj, "youtube"), slug),
        i18n=dict(obj.get("i18n") or {}),  # type: ignore[arg-type]
    )
    if not s.owners:
        raise fail(slug, "a series is signed by at least one Heinzelmännchen")
    items = [item(x, base, slug) for x in need(obj, "items", list, slug)]  # type: ignore[union-attr]
    numbers = [i.n for i in items]
    if len(set(numbers)) != len(numbers):
        raise fail(slug, "two items share a number")
    for i in items:
        i.series = s
    s.items = sorted(items, key=lambda i: i.n, reverse=True)
    return s


def load(path: Path, *, drafts: bool) -> Data:
    """Read and check the data; without `drafts` keep only approved items and the series that have one."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("version") != VERSION:
        raise fail(path.name, f"`version` must be {VERSION}")
    base = path.parent / str(raw.get("media", "."))
    ch = raw.get("channels") or {}
    ig, yt = ch.get("instagram") or {}, ch.get("youtube") or {}
    channels = Channels(
        https(opt(ig, "url"), "channels"), opt(ig, "handle"), https(opt(yt, "url"), "channels"), opt(yt, "name")
    )
    series = [one_series(x, base) for x in raw.get("series") or []]
    slugs = [s.slug for s in series]
    if len(set(slugs)) != len(slugs):
        raise fail(path.name, "two series share a slug")
    if not drafts:
        for s in series:
            s.items = [i for i in s.items if i.approved]
        series = [s for s in series if s.items]
    return Data(base, channels, series)


# --- Languages ------------------------------------------------------------------------------------------------------


def localize(data: Data, lang: str, *, strict: bool = True) -> Data:
    """The data in one language: its words, its cards and its films. A Short that lacks any of them fails the build
    (`strict`, the default); a `--drafts` preview shows the English instead."""
    if lang == "en":
        return data
    out = copy.deepcopy(data)
    for s in out.series:
        s.lang = lang
        words = s.i18n.get(lang)
        if not words:
            if strict:
                raise fail(s.slug, f"no `i18n.{lang}`: every Short is on the site in all four languages")
        else:
            where = f"{s.slug} i18n.{lang}"
            for key in ("genre", "format", "cadence", "description"):
                setattr(s, key, str(need(words, key, str, where)))
            cta = str(need(words, "cta", str, where))
            url = s.cta.url
            if url.startswith("mailto:") and "{url}" in url:  # the mail's subject in the reader's language
                subject = quote(STRINGS[lang]["share_text"].format(series=s.title, who=s.signed), safe="")
                url = f"mailto:?subject={subject}&body={{url}}"
            s.cta = Link(cta, url)
        for i in s.items:
            where = f"{s.slug} No. {i.n} i18n.{lang}"
            own = i.i18n.get(lang)
            if not own:
                if strict:
                    raise fail(where, "missing: every Short is on the site in all four languages, its cards and film"
                               " drawn in that language (`hm series site`)")
                continue
            i.title = str(need(own, "title", str, where))
            i.still = media(own.get("still"), data.base, f"{where} still")
            slides = [media(x, data.base, f"{where} slide") for x in own.get("slides") or []]
            lines = [Line(str(need(x, "text", str, where)), opt(x, "who"), opt(x, "cite"))
                     for x in need(own, "lines", list, where)]  # type: ignore[union-attr]
            movie = film(own.get("film"), data.base, f"{where} film")
            transcript = [str(x) for x in own.get("transcript") or []]
            for name, mine, english in (("slides", slides, i.slides), ("lines", lines, i.lines),
                                        ("transcript", transcript, i.transcript)):
                if len(mine) != len(english):
                    raise fail(where, f"`{name}` has {len(mine)} entries, the English {len(english)}")
            if strict and i.film and i.film.playable and not (movie and movie.playable):
                raise fail(where, "no film: the English Short has one")
            i.slides, i.lines, i.film, i.transcript = slides, lines, movie, transcript
            i.caption = opt(own, "caption")
    return out


def rests(data_file: Path = DATA) -> list[tuple[str, str]]:
    """Every Shorts page (path without the language prefix) and the day it last changed, for the sitemap."""
    if not data_file.is_file():
        return []
    data = load(data_file, drafts=False)
    items = [i for s in data.series for i in s.items]
    if not items:
        return []
    out = [("/shorts/", max(i.date for i in items).isoformat())]
    for s in data.series:
        out.append((s.path, max(i.date for i in s.items).isoformat()))
        out += [(i.path, i.date.isoformat()) for i in s.items]
    return out


# --- Pages ----------------------------------------------------------------------------------------------------------


@dataclass
class Out:
    """Where the pages go, and the build's shell and helpers (the build module)."""

    b: ModuleType
    ctx: object
    data: Data
    drafts: bool
    media: dict[str, str] = field(default_factory=dict)  # data-relative file -> site path
    accents_version: str = ""

    def esc(self, value: str) -> str:
        """Escape for HTML."""
        return self.b.esc(value)

    @property
    def lang(self) -> str:
        """The language of the pages being written."""
        return self.ctx.lang  # type: ignore[attr-defined]

    @property
    def t(self) -> dict[str, str]:
        """This language's strings."""
        return STRINGS[self.lang]

    @property
    def pre(self) -> str:
        """This language's path prefix."""
        return self.b.prefix(self.lang)

    def url(self, src: str) -> str:
        """The site path of a media file; copied on first use. A film in the store has its address already."""
        if src.startswith("https://"):
            return src
        if src not in self.media:
            # the content's hash in the name: a replaced file gets a new address, past every cache
            digest = hashlib.sha256((self.data.base / src).read_bytes()).hexdigest()[:8]
            path = Path(Path(src).name if Path(src).is_absolute() else src.replace("/", "-"))
            target = f"/shorts/media/{path.stem}-{digest}{path.suffix}"
            self.media[src] = target
        return f"{self.media[src]}?v={self.b.ASSET_EPOCH}"  # the address is its content's hash; the epoch drops bad cached copies


def poster_name(src: str) -> str:
    """A film's name with its language: `series-media/de/a.mp4` and `de/a.mp4` are both `de-a`."""
    parts = Path(src).with_suffix("").parts
    return "-".join(parts[-2:] if len(parts) > 1 and parts[-2] in LANGS else parts[-1:])


def poster(o: Out, f: Film) -> str:
    """A film's poster: its first frame, in the film's own shape, so the player neither shows bars nor jumps.

    Named by the film's content and committed, so ffmpeg runs only for a new or changed film and the built files stay
    the same on any machine. A film from outside `data/` (the fixtures) gets its frame in a temporary folder; one in
    the store brings its own.
    """
    if f.stored:
        return o.url(f.poster)
    source = o.data.base / f.src
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:8]
    folder = POSTERS if source.resolve().is_relative_to(ROOT / "data") else Path(tempfile.gettempdir())
    target = folder / f"{poster_name(f.src)}-poster-{digest}.jpg"
    if not target.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-frames:v", "1", "-vf", "scale=720:-2", "-q:v", "4", str(target)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as err:
            raise fail(f.src, f"no poster: ffmpeg could not read the first frame ({err})") from err
    return o.url(str(target))


def backdrop_name(src: str, digest: str) -> str:
    """The file name of a still's small copy."""
    return f"{poster_name(src)}-bg-{digest}.jpg"


def backdrop(o: Out, m: Media) -> str:
    """A still 96 pixels wide, for the blurred ground behind a Short: the blur hides the size, the page stays light.

    Made and committed like a poster; a still from outside `data/` gets its copy in a temporary folder.
    """
    source = o.data.base / m.src
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:8]
    folder = POSTERS if source.resolve().is_relative_to(ROOT / "data") else Path(tempfile.gettempdir())
    target = folder / backdrop_name(m.src, digest)
    if not target.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf", "scale=96:-2", "-q:v", "6", str(target)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as err:
            raise fail(m.src, f"no backdrop: ffmpeg could not scale the still ({err})") from err
    return o.url(str(target))


def owners_html(o: Out, s: Series) -> str:
    """The signers, linked to their team pages where they have one."""
    parts = []
    for owner in s.owners:
        name = o.esc(owner.name)
        parts.append(f'<a href="{o.b.team_href(o.ctx, owner.team)}">{name}</a>' if owner.team else name)
    return o.t["and"].join(parts)


def img(o: Out, m: Media, css: str = "", *, lazy: bool = True) -> str:
    """A picture at its own size."""
    loading = ' loading="lazy"' if lazy else ""
    cls = f' class="{css}"' if css else ""
    return (
        f'<img{cls} src="{o.url(m.src)}" width="{m.width}" height="{m.height}" alt="{o.esc(m.alt)}"'
        f'{loading} decoding="async">'
    )


def gap(o: Out) -> str:
    """The space after a colon: Chinese sets none after its own."""
    return "" if o.lang == "zh" else " "


def signed_by(o: Out, s: Series) -> str:
    """Signed by the owners."""
    return f"{o.esc(o.t['signed'])}{gap(o)}{owners_html(o, s)}"


def item_label(i: Item) -> str:
    """No. 3, Nr. 3, N° 3, 第3期"""
    assert i.series
    return STRINGS[i.series.lang]["number"].format(n=i.n)


def preview_note(o: Out, i: Item | None = None) -> str:
    """The banner on an unapproved item, or on pages built with drafts."""
    if not o.drafts or (i and i.approved):
        return ""
    return f'<p class="series-preview" role="note">{o.esc(o.t["preview" if i else "preview_all"])}</p>'


def follow(o: Out, s: Series | None) -> str:
    """Where to follow: the series' or the house's Instagram and YouTube, the feed, the newsletter."""
    ch = o.data.channels
    links = []
    ig = (s.instagram if s else "") or ch.instagram
    yt = (s.youtube if s else "") or ch.youtube
    if ig:
        handle = f" @{ch.instagram_handle}" if ch.instagram_handle and ig == ch.instagram else ""
        links.append(f'<a href="{ig}" rel="noopener">Instagram{o.esc(handle)} ↗</a>')
    if yt:
        name = f" {ch.youtube_name}" if ch.youtube_name and yt == ch.youtube else ""
        links.append(f'<a href="{yt}" rel="noopener">YouTube{o.esc(name)} ↗</a>')
    feed = f"{s.path}atom.xml" if s else f"{o.pre}/shorts/atom.xml"
    links.append(f'<a href="{feed}">{o.esc(o.t["feed"] if s else o.t["all_feed"])}</a>')
    items = "".join(f"<li>{x}</li>" for x in links)
    return f"""<section class="series-follow" aria-label="{o.esc(o.t["follow"])}">
  <h2 class="frame-head">{o.esc(o.t["subscribe"])}</h2>
  {o.b.newsletter_line(o.ctx)}
  <ul class="series-links">{items}</ul>
</section>"""


def share_box(o: Out, url: str, title: str, text: str, image: str, label: str, mail: str, css: str = "") -> str:
    """A share button: the system share sheet where the browser has one (shorts.js), with the card as a file where
    it may be shared; otherwise copy link, email and messages. Without script the button is the mail link."""
    e = o.esc
    body = quote(f"{text} {url}", safe="")
    sms = f"sms:?&body={body}"
    return f"""<div class="share{" " + css if css else ""}" data-url="{e(url)}" data-title="{e(title)}" data-text="{e(text)}" data-image="{e(image)}">
  <a class="share-go" href="{e(mail)}">{e(label)}</a>
  <div class="share-fallback" hidden><button type="button" class="share-copy" data-done="{e(o.t["share_copied"])}" data-failed="{e(o.t["share_failed"])}">{e(o.t["share_copy"])}</button>
    <a href="{e(mail)}">{e(o.t["share_mail"])}</a><a href="{e(sms)}">{e(o.t["share_messages"])}</a></div>
</div>"""


def share_text(s: Series, i: Item | None) -> tuple[str, str]:
    """The title and short text a share carries."""
    if i:
        text = STRINGS[s.lang]["share_text"].format(series=s.title, who=s.signed)
        return f"{s.title}, {item_label(i)}: {i.title}", text
    return f"{s.title} · Hard Felt", s.description


def mail_link(o: Out, s: Series, url: str, title: str, text: str) -> str:
    """The series' own mail address with `{url}` filled in, or a plain mail with the title and the address."""
    if s.cta.url.startswith("mailto:") and "{url}" in s.cta.url:
        return s.cta.url.replace("{url}", quote(url, safe=""))
    return f"mailto:?subject={quote(title, safe='')}&body={quote(text + ' ' + url, safe='')}"


def cta_box(o: Out, s: Series, i: Item | None = None) -> str:
    """The series' own call to action. One whose address holds `{url}` sends the page on: it is a share button."""
    url = o.b.SITE + (i.path if i else s.path)
    if "{url}" in s.cta.url:
        title, text = share_text(s, i)
        still = (i or s.items[0]).still
        box = share_box(o, url, title, text, o.url(still.src), s.cta.title, mail_link(o, s, url, title, text))
        return f'<div class="series-cta">{box}</div>'
    href = s.cta.url
    rel = ' rel="noopener"' if href.startswith("https://") else ""
    return f'<p class="series-cta"><a href="{o.esc(href)}"{rel}>{o.esc(s.cta.title)}</a></p>'


def media_block(o: Out, i: Item) -> str:
    """The film with its still as poster, then the slides; without a film the slides, else the still."""
    gallery = ""
    if i.slides:
        slides = "".join(
            f'<li id="slide-{k}">{img(o, m, lazy=k > 1 or bool(i.film and i.film.playable))}<span class="meta">{k} / {len(i.slides)}</span></li>'
            for k, m in enumerate(i.slides, 1)
        )
        gallery = f"""<figure class="series-media">
  <ol class="series-slides" aria-label="{o.esc(o.t["slides"])}">{slides}</ol>
</figure>"""
    if i.film and i.film.playable:
        f = i.film
        note = o.t["film"] if f.sound else o.t["film_silent"]
        muted = "" if f.sound else " muted"
        return f"""<figure class="series-media series-film">
  <video controls playsinline preload="none"{muted} poster="{poster(o, f)}" width="{f.width}" height="{f.height}"
    aria-label="{o.esc(i.still.alt)}"><source src="{o.url(f.src)}" type="video/mp4">{img(o, i.still, lazy=False)}</video>
  <figcaption class="meta">{o.esc(note)}, {f.seconds:g} s</figcaption>
</figure>
{gallery}"""
    if gallery:
        return gallery
    return f'<figure class="series-media">{img(o, i.still, lazy=False)}</figure>'


def text_block(o: Out, i: Item) -> str:
    """The words: quotes with their citation, spoken lines with their speaker."""
    out = []
    for line in i.lines:
        if line.cite:
            out.append(
                f'<blockquote class="series-quote"><p>{o.esc(line.text)}</p>'
                f"<footer><cite>{o.esc(line.cite)}</cite></footer></blockquote>"
            )
        elif line.who:
            out.append(f'<p class="series-line"><b>{o.esc(line.who)}:</b> {o.esc(line.text)}</p>')
        else:
            out.append(f'<p class="series-line">{o.esc(line.text)}</p>')
    return f'<div class="series-text">{"".join(out)}</div>'


def spoken(i: Item) -> str:
    """The words of a Short in one line, with who says them."""
    return " ".join((f"{x.who}: " if x.who else "") + x.text for x in i.lines)


def meta_words(o: Out, i: Item) -> str:
    """The meta description of a Short: its title and words, and who sends it where they are too few (seo.py: 50
    columns at least, a Chinese character counts two)."""
    assert i.series
    said = o.t["item_meta"].format(title=i.title, words=spoken(i))
    if o.b.seo.width(said) < o.b.seo.DESC_MIN:
        said += gap(o) + o.t["share_text"].format(series=i.series.title, who=i.series.signed)
    return said


def item_ld(o: Out, i: Item) -> dict[str, object]:
    """What a search engine is told about one Short: a video with its transcript, or a creative work with its text."""
    b, s = o.b, i.series
    assert s
    text = " ".join(i.transcript) or spoken(i)
    data: dict[str, object] = {
        "@context": "https://schema.org",
        "name": f"{s.title}, {item_label(i)}: {i.title}",
        "description": spoken(i),
        "url": f"{b.SITE}{i.path}",
        "inLanguage": b.HTML_LANG[o.lang],
        "publisher": b.publisher(),
    }
    if i.film and i.film.playable:
        data |= {"@type": "VideoObject", "thumbnailUrl": f"{b.SITE}{o.url(i.still.src)}",
                 "contentUrl": o.url(i.film.src) if i.film.stored else f"{b.SITE}{o.url(i.film.src)}", "uploadDate": i.date.isoformat(),
                 "duration": f"PT{round(i.film.seconds)}S", "transcript": text}
    else:
        data |= {"@type": "CreativeWork", "image": f"{b.SITE}{o.url(i.still.src)}",
                 "datePublished": i.date.isoformat(), "author": b.publisher(), "text": text}
    return data


def doc_title(s: Series, i: Item) -> str:
    """The <title>: the longest form that keeps within the build's 70 characters."""
    for title in (f"{s.title}, {item_label(i)}: {i.title} · Hard Felt", f"{i.title} · {s.title} · Hard Felt"):
        if len(title) <= TITLE_WIDTH:
            return title
    return f"{i.title} · Hard Felt"


# item pages are the stream, opened at that Short (stream_page)


def tile(o: Out, i: Item, label: str, title: str, href: str) -> str:
    """A card in a grid: the still, a label, a title."""
    e = o.esc
    return f"""<li class="series-tile">
  <a href="{href}">{img(o, i.still)}<span class="meta">{e(label)}</span><span class="series-tile-title">{e(title)}</span></a>
</li>"""


def series_page(o: Out, s: Series) -> str:
    """A series: who signs it, what it is, its call to action and follow links, its items newest first."""
    b, e = o.b, o.esc
    newest = s.items[0]
    rest = s.path.removeprefix(o.pre)
    head = b.Head(
        s.title,
        o.t["series_meta"].format(series=s.title, who=s.signed, description=s.description),
        rest,
        image=b.Image(o.url(newest.still.src), newest.still.width, newest.still.height, newest.still.alt),
        jsonld=[{"@context": "https://schema.org", "@type": "CreativeWorkSeries", "name": s.title,
                 "description": s.description, "url": f"{b.SITE}{s.path}", "inLanguage": b.HTML_LANG[o.lang],
                 "publisher": b.publisher()}],
        large=True,
    )
    tiles = "".join(
        tile(o, i, f"{item_label(i)} · {b.long_date(i.date, o.lang)}", i.title, i.path) for i in s.items
    )
    facts = "".join(
        f"<div><dt>{e(o.t[k])}</dt><dd>{e(v)}</dd></div>"
        for k, v in (("genre", s.genre), ("format", s.format), ("cadence", s.cadence))
    )
    body = f"""{b.masthead(o.ctx, rest, home=False)}
<main id="main">
<article class="post page series-page series-{s.slug}">
  <header class="post-head">
    <p class="kicker"><a class="meta" href="{o.pre}/shorts/">{e(o.t["index_title"])}</a></p>
    <h1 class="post-title">{e(s.title)}</h1>
    <p class="series-by">{signed_by(o, s)}{o.t["stop"]}{e(o.t["sent_by"])}{o.t["stop"].strip()}</p>
    <p class="standfirst">{e(s.description)}</p>
    {preview_note(o)}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
<dl class="series-facts">{facts}</dl>
{cta_box(o, s)}
<p class="series-watch"><a href="{o.pre}/shorts/?series={s.slug}">{e(o.t["watch"])} →</a></p>
<ul class="series-grid">{tiles}</ul>
{stay_end(o, s.slug)}
{follow(o, s)}
  </div>
</article>
</main>"""
    return finish_page(o, head, body, s)


ICON_SHARE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7.5 7.5 12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>'
ICON_HEART = '<svg viewBox="0 0.5 24 24" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-9.2-9.4C1.6 7.6 4 4.5 7.3 4.5c2 0 3.6 1.1 4.7 2.7 1.1-1.6 2.7-2.7 4.7-2.7 3.3 0 5.7 3.1 4.5 6.6-1.7 4.8-9.2 9.4-9.2 9.4z"/></svg>'
ICON_SOUND = '<svg viewBox="0.8 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z"/><path class="wave" d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/><path class="mute" d="M16 9l6 6M22 9l-6 6"/></svg>'
ICON_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>'
ICON_MORE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>'


def set_link(o: Out, i: Item) -> str:
    """The way back to the place of the band's DJ set this Short belongs to, in the reader's language; else empty."""
    if not i.set_track:
        return ""
    at = set_places()[str(i.set_track)]
    where = o.t["set_and"].join(x for x in (at["club"], at["place"][o.lang]) if x)
    return f'<a href="{o.b.BAND}{o.pre}/{set_home()}/{i.set_track}/">{o.esc(o.t["from_set"].format(n=i.set_track, where=where))}\u00a0→</a>'


def source_post(o: Out, s: Series, i: Item) -> object | None:
    """The published article this Short comes from, or None; one that is named and not published fails the build."""
    if not i.article:
        return None
    post = next((p for p in o.b.PUBLISHED if p.slug == i.article), None)
    if post is None:
        raise fail(f"{s.slug} No. {i.n}", f"`article` {i.article!r} is not a published article")
    return post


def stay_ways(o: Out, at: str, campaign: str) -> str:
    """The build's ways to stay. The letter has other words here: it brings the night's stories, no Shorts."""
    ways, e = o.b.friend_ways(o.ctx, at, campaign), o.esc
    letter = f'<b>{e(o.ctx.t["friend_letter"])}</b>'
    if letter not in ways:
        raise fail("friend_ways", "the letter has no label to replace")
    return ways.replace(letter, f'<b>{e(o.t["stay_letter"])}</b>')


def stay_end(o: Out, campaign: str) -> str:
    """The question to stay after the last Short of a list, with the same ways as after an article."""
    e = o.esc
    return f"""<section class="friend-end" aria-label="{e(o.ctx.t["friend_call"])}">
  <h2>{e(o.t["stay_more"])}</h2>
  <p>{e(o.t["stay_more_line"])}</p>
  <p class="friend-call">{e(o.ctx.t["friend_call"])}</p>
  <p class="fw-why">{e(o.ctx.t["friend_why"])}</p>
  {stay_ways(o, "end", campaign)}
</section>"""


def stay_parts(o: Out, campaign: str) -> str:
    """What the stream needs to ask somebody to stay (shorts.js): the sheet the hat opens, whose ways also stand in the
    small thanks after a heart, and the card that comes once between two Shorts. Without script none of it is there: then
    the page's own button at the foot folds out."""
    e, t = o.esc, o.ctx.t
    return f"""<dialog class="stay-sheet" aria-labelledby="stay-title" data-thanks="{e(t["friend_thanks"])}">
  <button type="button" class="stay-close" aria-label="{e(o.t["close"])}"><span aria-hidden="true">×</span></button>
  <h2 id="stay-title" tabindex="-1">{e(t["friend_call"])}</h2>
  <p class="fw-why">{e(t["friend_why"])}</p>
  {stay_ways(o, "short", campaign)}
</dialog>
<template class="stay-between"><section class="stay-card" aria-label="{e(t["friend_call"])}" data-call="{e(o.t["stay_call"])}"><div class="stay-paper">
  <h2>{e(o.t["stay_three"])}</h2>
  <p>{e(o.t["stay_three_line"])}</p>
  {stay_ways(o, "card", campaign)}
</div></section></template>"""


def short(o: Out, s: Series, i: Item, eager: bool) -> str:
    """One Short in the stream: full screen, the picture or film, the words over it, like, share, sound, more."""
    e = o.esc
    url = o.b.SITE + i.path
    title, text = share_text(s, i)
    load = "eager" if eager else "lazy"
    ground = f'<img class="short-bg" src="{backdrop(o, i.still)}" alt="" aria-hidden="true" width="{i.still.width}" height="{i.still.height}" loading="{load}" decoding="async">'
    sound = ""
    if i.film and i.film.playable:
        f = i.film
        # Only the Short the page opens on carries its poster; shorts.js gives the neighbours theirs.
        still = poster(o, f)
        shown = "poster" if eager else "data-poster"
        media = (
            f'<video class="short-film"{"" if f.sound else " muted data-silent"} playsinline preload="none" {shown}="{still}"'
            f' width="{f.width}" height="{f.height}" aria-label="{e(i.still.alt)}" data-src="{o.url(f.src)}"></video>'
            f'<button type="button" class="short-play" aria-label="{e(o.t["play"])}" hidden>{ICON_PLAY}</button>'
        )
        sound = f'<button type="button" class="short-btn short-sound" aria-pressed="true" aria-label="{e(o.t["sound"])}">{ICON_SOUND}</button>'
    elif i.slides:
        pages = "".join(
            f'<li>{img(o, m, "short-pic", lazy=not (eager and k == 0))}</li>' for k, m in enumerate(i.slides)
        )
        dots = "".join(f'<span class="short-dot{" on" if k == 0 else ""}"></span>' for k in range(len(i.slides)))
        media = f"""<ol class="short-pages" aria-label="{e(o.t["pages"])}">{pages}</ol>
      <div class="short-dots" aria-hidden="true">{dots}</div>"""
    else:
        media = img(o, i.still, "short-pic", lazy=not eager)
    words = text_block(o, i)
    if i.transcript:  # every word on the cards as real text: searchable, and read aloud
        rows = "".join(f"<p>{e(x)}</p>" for x in i.transcript)
        words += f'<section class="series-transcript"><h4>{e(o.t["spoken" if i.spoken else "transcript"])}</h4>{rows}</section>'
    caption = " ".join(x for x in (i.caption, s.caption_end or HOUSE_LINE) if x)
    place = set_link(o, i)
    post = source_post(o, s, i)
    # one line above everything else in the band: the place in the set, or the article the Short comes from
    above = place or (f'<a href="{post.path(o.lang)}">{e(o.t["story"])}\u00a0→</a>' if post else "")
    sources = ""
    if i.sources:
        rows = "".join(f'<li><a href="{x.url}" rel="noopener">{e(x.title)}</a></li>' for x in i.sources)
        sources = f'<h4>{e(o.t["sources"])}</h4><ol class="references">{rows}</ol>'
    source_article = ""
    if post:
        source_article = (
            f'<p class="meta series-article">{e(o.t["from_article"])}: '
            f'<a href="{post.path(o.lang)}">{e(post.versions[o.lang].title)}</a></p>'
        )
    elsewhere = " · ".join(
        f'<a href="{u}" rel="noopener">{n} ↗</a>' for n, u in (("Instagram", i.instagram), ("YouTube", i.youtube)) if u
    )
    elsewhere = f'<p class="meta">{e(o.t["elsewhere"])}: {elsewhere}</p>' if elsewhere else ""
    share = share_box(o, url, title, text, o.url(i.still.src), o.t["share"], mail_link(o, s, url, title, text), "short-share")
    kind = "is-film" if sound or (i.film and i.film.playable) else "is-card"
    return f"""<article class="short {kind} series-{s.slug}" id="{s.slug}-{i.n}" data-key="{s.slug}/{i.n}" data-series="{s.slug}"
  data-path="{i.path}" data-title="{e(doc_title(s, i))}" aria-label="{e(s.title)}, {e(item_label(i))}: {e(i.title)}">
  {ground}
  <div class="short-frame">
    <div class="short-media">{media}</div>
    <div class="short-band{" from-set" if above else ""}">
    <div class="short-info">{f'<p class="short-set">{above}</p>' if above else ""}
      <p class="short-kicker"><a class="short-series" href="{o.pre}/shorts/?series={s.slug}" data-series="{s.slug}" title="{e(o.t["only"])}">{e(s.title)}</a> · {e(item_label(i))}</p>
      <h2 class="short-title"><a href="{i.path}">{e(i.title)}</a></h2>
      <p class="short-by">{signed_by(o, s)} · <time class="short-date" datetime="{i.date.isoformat()}">{o.b.long_date(i.date, o.lang)}</time></p>
    </div>
    <div class="short-actions">
      <button type="button" class="short-btn short-like" aria-pressed="false" data-key="{s.slug}/{i.n}" aria-label="{e(o.t["like"])}">{ICON_HEART}<span class="short-count"></span></button>
      {share.replace('class="share-go"', f'class="share-go short-btn" aria-label="{e(o.t["share"])}"').replace(f">{e(o.t['share'])}</a>", f">{ICON_SHARE}</a>", 1)}
      <button type="button" class="short-btn short-stay" aria-haspopup="dialog" aria-label="{e(o.ctx.t["friend"])}" title="{e(o.ctx.t["friend"])}">{o.b.ICON_FRIEND}</button>
      {sound}
      <details class="short-more"><summary class="short-btn" aria-label="{e(o.t["more"])}">{ICON_MORE}</summary>
        <div class="short-sheet">
          <button type="button" class="short-sheet-close" aria-label="{e(o.t["close"])}"><span aria-hidden="true">×</span></button>
          <h3>{e(i.title)}</h3>
          {words}
          <p class="series-caption">{e(caption)}</p>
          {cta_box(o, s, i) if "{url}" not in s.cta.url else ""}
          {source_article}
          {sources}
          {elsewhere}
          {f'<p class="short-sheet-more">{place}</p>' if place else ""}<p class="short-sheet-more"><a href="{s.path}">{e(o.t["back_series"])}{gap(o)}{e(s.title)} →</a></p>
        </div>
      </details>
    </div>{shop.short_keep(o.b, o.ctx, f"{s.slug}/{i.n}", i.title)}
    </div>
  </div>
</article>"""


def said(o: Out, s: Series, i: Item) -> str:
    """Under a film in which somebody speaks, on its own page: everything he says as text to read, then the two things
    to do. It stands between this Short and the next as a stop of its own (shorts.js)."""
    e, url = o.esc, o.b.SITE + i.path
    title, text = share_text(s, i)
    rows = "".join(f"<p>{e(x)}</p>" for x in i.transcript)
    share = share_box(o, url, title, text, o.url(i.still.src), o.t["share"], mail_link(o, s, url, title, text), "said-share")
    return f"""<section class="said-card series-{s.slug}" aria-label="{e(o.t["spoken"])}"><div class="said-paper">
  <h2>{e(i.title)}</h2>
  <div class="said-words">{rows}</div>
  <div class="said-ways"><button type="button" class="short-stay said-friend" aria-haspopup="dialog">{e(o.t["said_friend"])}</button>
  {share}</div>
</div></section>"""


def stream_page(o: Out, start: Item | None) -> str:
    """The Shorts as a full-screen vertical stream (shorts.js: snap, autoplay with sound, address follows the Short).
    /shorts/ starts at the newest and holds every Short; /shorts/<slug>/<n>/ is the same stream opened at that Short,
    with its own preview: it carries its neighbours, and shorts.js puts the others around them from /shorts/ (every Short
    on every page grew with the square of their number)."""
    b, e = o.b, o.esc
    items = sorted(((s, i) for s in o.data.series for i in s.items), key=lambda x: x[1].rank, reverse=True)
    rest = (start.path if start else f"{o.pre}/shorts/").removeprefix(o.pre)
    if start:
        s0 = start.series
        assert s0
        head = b.Head(
            f"{s0.title}, {item_label(start)}: {start.title}",
            meta_words(o, start),
            rest,
            kind="article",
            doc_title=doc_title(s0, start),
            image=b.Image(o.url(start.still.src), start.still.width, start.still.height, start.still.alt),
            jsonld=[item_ld(o, start)],
            large=True,
        )
    else:
        n0 = items[0][1]
        head = b.Head(
            o.t["index_title"],
            o.t["index_intro"],
            rest,
            image=b.Image(o.url(n0.still.src), n0.still.width, n0.still.height, n0.still.alt),
            jsonld=[{"@context": "https://schema.org", "@type": "CollectionPage", "name": o.t["index_title"],
                     "description": o.t["index_intro"], "url": f"{b.SITE}{o.pre}/shorts/",
                     "inLanguage": b.HTML_LANG[o.lang], "publisher": b.publisher()}],
            large=True,
        )
    shown = items
    if start:
        at = next(k for k, (_, i) in enumerate(items) if i is start)
        shown = items[max(0, at - BEFORE) : at + AFTER + 1]
    shorts = "\n".join(
        short(o, s, i, eager=(i is start) or (start is None and k == 0)) + (said(o, s, i) if i is start and i.spoken else "")
        for k, (s, i) in enumerate(shown)
    )
    options = f'<option value="">{e(o.t["all"])}</option>' + "".join(
        f'<option value="{s.slug}">{e(s.title)}</option>' for s in o.data.series
    )
    tiles = "".join(
        tile(o, s.items[0], f"{s.signed} · {s.cadence}", s.title, s.path) for s in o.data.series
    )
    start_attr = f' data-start="{start.series.slug}-{start.n}"' if start and start.series else ""
    if len(shown) < len(items):
        start_attr += f' data-rest="{o.pre}/shorts/"'
    campaign = f"{start.series.slug}-{start.n}" if start and start.series else "shorts"
    # the site's masthead stays in the page (every page has the navigation); the stream hides it while it runs
    body = f"""{b.masthead(o.ctx, rest, home=False)}
<div class="stream-app">
<header class="stream-head">
  <h1 class="visually-hidden">{e(head.title if hasattr(head, "title") else o.t["index_title"])}</h1>
  <a class="stream-back" href="{o.pre}/"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg><span>{e(o.t["back_blog"])}</span></a>
  <label class="stream-filter"><span class="visually-hidden">{e(o.t["filter"])}</span><select>{options}</select></label>
  <a class="stream-unfilter" href="{o.pre}/shorts/" aria-label="{e(o.t["unfilter"])}" hidden><span aria-hidden="true">×</span></a>
  {b.shop.basket_fab(b, o.ctx)}
</header>
<div class="stream-step">
  <button type="button" class="stream-prev" aria-label="{e(o.t["prev_short"])}" title="{e(o.t["prev_short"])}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 15l7-7 7 7"/></svg></button>
  <button type="button" class="stream-next" aria-label="{e(o.t["next_short"])}" title="{e(o.t["next_short"])}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 9l7 7 7-7"/></svg></button>
</div>
<main id="main" class="stream" tabindex="-1"{start_attr}>
{shorts}
<section class="stream-end" aria-label="{e(o.t["makers"])}">
  <p class="stream-end-lead">{e(o.t["end"])}</p>
  {stay_end(o, campaign)}
  <a class="shop-end" href="{o.pre}/shop/"><span class="shop-end-art"><img src="/images/token-mug-count-square.jpg" width="768" height="768" alt="{e(o.t["shop_alt"])}" loading="lazy" decoding="async"><span class="shop-end-line">{e(o.t["shop_line"])}</span></span><span class="shop-end-go">{e(o.t["shop_go"])} <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 11v9h14v-9M3 7h18v4H3zM12 7v13M12 7C9 7 7.5 6 7.5 4.8 7.5 3.8 8.3 3 9.3 3 11 3 12 5.5 12 7c0-1.5 1-4 2.7-4 1 0 1.8.8 1.8 1.8C16.5 6 15 7 12 7"/></svg></span><span class="shop-end-sub">{e(o.t["shop_sub"])}</span></a>
  <h2 class="frame-head">{e(o.t["makers"])}</h2>
  <ul class="series-grid">{tiles}</ul>
  <p class="series-links stream-social">{b.social(handle=True)}</p>
  <p class="series-links"><a href="{o.pre}/">{e(o.t["end_home"])}</a> <a href="{o.pre}/shorts/atom.xml">{e(o.t["all_feed"])}</a></p>
</section>
</main>
{stay_parts(o, campaign)}
</div>"""
    return finish_page(o, head, body, start.series if start else None)


def team_section(b: ModuleType, ctx: object, head: str, note: str, signs: str) -> str:
    """The Team page's Shorts: every Heinzelmännchen who signs a published Short, from the data, so a new one appears by
    itself. The picture is the newest card of their Shorts; the name links to their page where they have one."""
    if not DATA.is_file():
        return ""
    data = localize(load(DATA, drafts=False), ctx.lang)  # type: ignore[attr-defined]
    o = Out(b, ctx, data, False)
    e = o.esc
    seen: dict[str, tuple[Owner, list[Series]]] = {}
    for s in data.series:
        for owner in s.owners:
            seen.setdefault(owner.name, (owner, []))[1].append(s)
    if not seen:
        return ""
    cards = []
    for name, (owner, mine) in seen.items():
        side = ""  # two who sign one series share its picture: each gets their half
        if len(mine[0].owners) == 2:
            side = " is-left" if mine[0].owners[0].name == name else " is-right"
        newest = max((i for s in mine for i in s.items), key=lambda i: i.rank)
        first = mine[0]
        line = ", ".join(signs.format(title=s.title) for s in mine[:1]) + ("" if len(mine) == 1 else f" +{len(mine) - 1}")
        href = f"{o.pre}/shorts/?series={first.slug}"
        page = f'<a class="team-shorts-page" href="{b.team_href(ctx, owner.team)}">{e(name)}</a>' if owner.team else e(name)
        author = b.AUTHORS.get(owner.team) if owner.team else None
        face = newest.slides[0] if newest.slides else newest.still  # a gallery's still is all its pages at once
        pic = b.portrait(author) if author and author.get("portrait") else img(o, face, "team-shorts-img")
        cards.append(f"""<li class="team-card team-shorts-card series-{first.slug}">
  <a class="team-shorts-pic{side}{" is-portrait" if author and author.get("portrait") else ""}" href="{href}">{pic}</a>
  <span class="team-name">{page}</span>
  <p class="team-role"><a href="{href}">{e(line)} →</a></p></li>""")
    copy_media(b, o)
    return f"""<section class="team-group team-shorts" aria-labelledby="team-shorts"><h2 id="team-shorts">{e(head)}</h2>
<p class="team-note">{e(note)}</p>
<ul class="team-cards">{"".join(cards)}</ul></section>"""


def teaser(b: ModuleType, ctx: object, title: str, more: str, count: int = 6) -> str:
    """The front page's Shorts: the newest few as 9:16 tiles, each opening the stream at that Short."""
    if not DATA.is_file():
        return ""
    data = localize(load(DATA, drafts=False), ctx.lang)  # type: ignore[attr-defined]
    o = Out(b, ctx, data, False)
    items = sorted((i for s in data.series for i in s.items), key=lambda i: i.rank, reverse=True)[:count]
    if not items:
        return ""
    e = o.esc
    tiles = "".join(
        f"""<li class="shorts-tile series-{i.series.slug}"><a href="{i.path}" aria-label="{e(i.series.title)}: {e(i.title)}"><span class="shorts-tile-frame">
      {img(o, i.still, "shorts-tile-card")}{'<span class="shorts-tile-play" aria-hidden="true"></span>' if i.film and i.film.playable else ""}</span></a></li>"""
        for i in items
        if i.series
    )
    copy_media(b, o)
    return f"""<section class="shorts-teaser" aria-label="{e(title)}">
  <div class="head-row"><a class="shorts-all" href="{o.pre}/shorts/">{e(more)} →</a></div>
  <ol class="shorts-row">{tiles}</ol>
</section>"""


def finish_page(o: Out, head: object, body: str, s: Series | None) -> str:
    """The build's shell, with the series' feed in the head."""
    text = o.b.page(o.ctx, head, body)
    feeds = f'<link rel="stylesheet" href="/shorts/accents.css?v={o.accents_version}">\n'
    feeds += f'<script src="/shorts.js?v={o.b.file_version("shorts.js")}" defer></script>\n'
    feeds += f'<link rel="alternate" type="application/atom+xml" title="Hard Felt: Shorts" href="{o.pre}/shorts/atom.xml">'
    if s:
        feeds += (
            f'\n<link rel="alternate" type="application/atom+xml" title="Hard Felt: {o.esc(s.title)}"'
            f' href="{s.path}atom.xml">'
        )
    return text.replace("</head>", f"{feeds}\n</head>", 1)


def stamp(i: Item) -> str:
    """A stable timestamp for the feed: the item's day, ordered by number."""
    return datetime(i.date.year, i.date.month, i.date.day, 12, min(i.n, 59), tzinfo=UTC).isoformat()


def feed(o: Out, items: list[Item], title: str, rest: str) -> str:
    """An Atom feed of items, each with its still, text and caption."""
    e, site = o.esc, o.b.SITE
    items = sorted(items, key=lambda i: i.rank, reverse=True)
    updated = stamp(items[0]) if items else datetime.now(UTC).isoformat()
    entries = []
    for i in items:
        s = i.series
        assert s
        words = "".join(f"<p>{e(x.who + ': ') if x.who else ''}{e(x.text)}</p>" for x in i.lines)
        content = f'<p><img src="{site}{o.url(i.still.src)}" alt="{e(i.still.alt)}"></p>{words}'
        entries.append(f"""  <entry>
    <title>{e(f"{s.title}, {item_label(i)}: {i.title}")}</title>
    <link href="{site}{i.path}"/>
    <id>{site}{i.path}</id>
    <published>{stamp(i)}</published>
    <updated>{stamp(i)}</updated>
    <author><name>{e(s.signed)}</name></author>
    <category term="{s.slug}" label="{e(s.title)}"/>
    <content type="html">{e(content)}</content>
  </entry>
""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{o.b.HTML_LANG[o.lang]}">
  <title>{e(title)}</title>
  <link href="{site}{rest}"/>
  <link rel="self" href="{site}{rest}atom.xml"/>
  <id>{site}{rest}</id>
  <updated>{updated}</updated>
  <author><name>Hard Felt</name></author>
{"".join(entries)}</feed>
"""


def write_language(o: Out) -> list[str]:
    """One language's index, series and item pages and feeds; return the pages written."""
    b, data, pre = o.b, o.data, o.pre
    index = f"{pre}/shorts/index.html"
    b.write(index, stream_page(o, None))
    pages = [index]
    everything: list[Item] = []
    for s in data.series:
        b.write(f"{s.path}index.html", series_page(o, s))
        pages.append(f"{s.path}index.html")
        for i in s.items:
            page = stream_page(o, i)
            check_short(o, i, page)
            b.write(f"{i.path}index.html", page)
            pages.append(f"{i.path}index.html")
        b.write(f"{s.path}atom.xml", feed(o, s.items, f"Hard Felt: {s.title}", s.path))
        everything += s.items
    b.write(f"{pre}/shorts/atom.xml", feed(o, everything, "Hard Felt: Shorts", f"{pre}/shorts/"))
    for rel in [f"{pre}/shorts/atom.xml", *(f"{s.path}atom.xml" for s in data.series)]:
        b.seo.check_feed(rel, (b.ROOT / rel.lstrip("/")).read_text(encoding="utf-8"), b.SITE, b.fail)
    return pages


def check_short(o: Out, i: Item, page: str) -> None:
    """No Short ships without what a reader who cannot see the picture, and a search engine, need: its words as
    text on its page, its cards' transcript, descriptive alt texts and the structured data."""
    if o.drafts:
        return  # a preview of work in progress
    assert i.series
    where = f"{i.series.slug} No. {i.n} ({o.lang})"
    if not i.transcript:
        raise fail(where, "no `transcript`: the words on the cards must be on the page as text (`hm series site`)")
    for text in [*i.transcript, *(x.text for x in i.lines)]:
        if o.esc(text) not in page:
            raise fail(where, f"its page lacks the text {text[:60]!r}")
    for m in [i.still, *i.slides]:
        if len(m.alt) < 20:
            raise fail(where, f"{m.src}: the alt text does not describe the picture")
    if 'application/ld+json' not in page or ('"VideoObject"' not in page and '"CreativeWork"' not in page):
        raise fail(where, "its page has no VideoObject or CreativeWork structured data")


def write_all(b: ModuleType, ctx: object, data: Data, *, drafts: bool = False) -> list[str]:
    """Write every Shorts page in every language, the feeds and the media; return the pages written."""
    chrome = b.load_chrome()
    accents = "".join(f".series-{s.slug} {{ --accent: {s.accent}; }}\n" for s in data.series)
    media_seen: dict[str, str] = {}
    pages: list[str] = []
    version = hashlib.sha256(b.ASSET_EPOCH.encode() + accents.encode()).hexdigest()[:8]
    for lang in b.LIVE:
        here = b.Ctx(lang=lang, t=chrome[lang], tags=ctx.tags)  # type: ignore[attr-defined]
        o = Out(b, here, localize(data, lang, strict=not drafts), drafts, media_seen)
        o.accents_version = version
        if lang == "en":
            # The series' colours as a stylesheet: the CSP allows no inline style.
            b.write("/shorts/accents.css", accents)
        pages += write_language(o)
    o = Out(b, ctx, data, drafts, media_seen)
    keys = [f"{s.slug}/{i.n}" for s in data.series for i in s.items]
    b.write("/shorts/keys.json", json.dumps(keys) + "\n")
    # the old addresses (until 12 December 2026 the Shorts were "series"): a stub each, besides the Worker's 301
    b.redirect("/series/index.html", "/shorts/", o.ctx)
    for s in data.series:
        b.redirect(f"/series/{s.slug}/index.html", s.path, o.ctx)
        for i in s.items:
            b.redirect(f"/series/{s.slug}/{i.n}/index.html", i.path, o.ctx)
    copy_media(b, o)
    return pages


def copy_media(b: ModuleType, o: Out) -> None:
    """Copy every media file the pages named to its address."""
    for src, target in o.media.items():
        out = b.ROOT / target.lstrip("/").split("?")[0]
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(o.data.base / src, out)


def build(b: ModuleType, ctx: object) -> list[str]:
    """Called by build.py: the series pages from data/series.json, approved items only; nothing without the file."""
    if not DATA.is_file():
        return []
    data = load(DATA, drafts=False)
    pages = write_all(b, ctx, data)
    # posters of films that are gone or changed
    films = [
        data.base / i.film.src
        for lang in ("en", *LANGS)
        for s in localize(data, lang).series
        for i in s.items
        if i.film and i.film.playable and not i.film.stored
    ]
    stills = [data.base / i.still.src for lang in ("en", *LANGS) for s in localize(data, lang).series for i in s.items]
    kept = {
        f"{poster_name(str(f.relative_to(data.base)))}-poster-{hashlib.sha256(f.read_bytes()).hexdigest()[:8]}.jpg"
        for f in films
    } | {
        backdrop_name(str(f.relative_to(data.base)), hashlib.sha256(f.read_bytes()).hexdigest()[:8]) for f in stills
    }
    for old in POSTERS.glob("*.jpg"):
        if old.name not in kept:
            old.unlink()
    return pages


def main() -> int:
    """Preview: render the given data into the site's tree, with drafts if asked."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--drafts", action="store_true", help="include unapproved items, marked as a preview")
    args = parser.parse_args()
    import build as b

    data = load(args.data.resolve(), drafts=args.drafts)
    if (b.ROOT / "series").exists():
        shutil.rmtree(b.ROOT / "series")
    ctx = b.Ctx(lang="en", t=b.load_chrome()["en"], tags=b.load_tags())
    pages = write_all(b, ctx, data, drafts=args.drafts)
    sys.stdout.write(f"series: {len(data.series)} series, {len(pages)} pages into {b.ROOT / 'series'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
