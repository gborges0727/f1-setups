"""Build the site from templates/ and data/.

Writes site/index.html, two sheets and two breakdown pages, then copies in the
files from static/ (the icons and Cloudflare's _redirects file). Each game gets
a main sheet and a breakdown page:

  site/f1-25/    site/f1-25/breakdown/
  site/f1-26/    site/f1-26/breakdown/

templates/common.js holds the setting list and the rule that picks each value. build.py
pastes it into every sheet and breakdown page.

Usage: python3 scripts/build.py
"""
import datetime
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/gborges0727/f1-setups"
# CI sets SITE_VERSION to the release being deployed. A local build says "dev".
VERSION = os.environ.get("SITE_VERSION", "dev")

# "stable" turns on the Stable column, the site author's recipe built from the F1Laps Meta values.
# Each game has its own rules, in stable() in templates/common.js. data/stable-{game}.json, where it
# exists, lists setups the author tested in the game by track id, and those replace the recipe.
# data/segrob-{game}.json, where it exists, holds the Segrob column's setups by track id, and
# data/friend-{game}.json holds the Friend column's.
GAMES = {
    "f1-25": {"short": "F1 25", "cars": "2025 cars", "lede_cars": "the 2025 cars",
              "extra": " The three reverse layouts are included.", "stable": True,
              "lede_cols": "The Fast, Popular, Alt, F1Laps Meta and Stable columns show the "
                           "quickest setup, the one most drivers run, a shared setup that differs "
                           "a lot from both, F1Laps' own meta setup, and a recipe built from the "
                           "meta setup. At Bahrain and Japan the Stable column shows a setup the "
                           "site author tested instead. The Segrob column shows setups tuned to "
                           "the site author's own driving, and the Friend column shows setups "
                           "tuned to the driving of the author's career mode partner."},
    "f1-26": {"short": "F1 26", "cars": "2026 cars", "lede_cars": "the 2026 Season Pack cars",
              "extra": "", "stable": True,
              "lede_cols": "The Fast, Popular, Alt, F1Laps Meta and Stable columns show the "
                           "quickest setup, the one most drivers run, a shared setup that differs "
                           "a lot from both, F1Laps' own meta setup, and a recipe built from the "
                           "meta setup. The Segrob column shows setups tuned to the site author's "
                           "own driving, and the Friend column shows setups tuned to the driving of "
                           "the author's career mode partner."},
}

MODES = {
    "meta": {
        "title": "{short} Setup Sheet",
        "path": "{game}/",
        "lede": "Setups for {lede_cars}, from up to 100 of the fastest race setups on F1Laps "
                "for each track. A switch shows the fastest Time Trial setups instead. "
                "Qualifying setups are left out, because career mode's parc fermé makes "
                "qualifying run on the race setup. {lede_cols}"
                "{extra} Each wet setting is the "
                "value most of the fastest wet setups run. Settings marked Agreed are ones at "
                "least 70% of the setups run.",
        "description": "{short} car setups for every track from F1Laps' fastest race setups, "
                       "with a Time Trial view. Each sheet shows the quickest setup, the one "
                       "most drivers run, a shared setup that differs a lot from both, and "
                       "F1Laps' meta setup.",
    },
}

HEAD = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
    "<style>:root{color-scheme:light;box-sizing:border-box;"
    "padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}"
    "body{margin:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif}"
    "img{max-width:100%}[hidden]{display:none!important}</style>\n"
    '<link rel="icon" href="/favicon.ico" sizes="32x32">'
    '<link rel="icon" href="/favicon.svg" type="image/svg+xml">'
    '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n'
)


def page(body):
    """Wrap a template in a full document: everything up to its first </style> goes in <head>."""
    i = body.index("</style>") + len("</style>")
    return HEAD + body[:i] + "\n</head><body>\n" + body[i:] + "\n</body></html>\n"


def names(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def columns(game, sheet=False):
    """The paragraphs that say how each dry column picks its setup. The Stable paragraph goes
    only on a sheet that shows the Stable column."""
    out = [
        "A dry setup comes from up to 100 of the fastest setups on F1Laps for the track. F1Laps "
        "shows only the 20 fastest in a list, but it shows another 20 for each team. So the "
        "sheet reads the list with no filter and the list for every team except the F2 teams, "
        "and keeps the 100 fastest setups it finds. The Race view counts race setups and the "
        "Time Trial view counts Time Trial setups.",
        "The sheet groups the setups that share wings, springs and anti-roll bars, and counts the "
        "different drivers who run each group. A group's pace is how far its best lap is behind "
        "the fastest lap of the 100.",
        "The Fast column is the quickest group, even when only one driver runs it. The Popular "
        "column is the group the most drivers run, and the quicker group wins a tie. When no two "
        "drivers share a setup, the Popular column shows the quickest setup.",
        "The Alt column is a group two or more drivers run that differs a lot from both the "
        "Popular and Fast columns. It needs at least two big differences from each. A big "
        "difference is 5 or more clicks on a wing, a suspension or an anti-roll bar, or 20 "
        "points or more on a differential. Of the groups that pass, it is the one the most "
        "drivers run, and the quicker group wins a tie. When no group passes, the sheet has no "
        "Alt column.",
        "The F1Laps Meta column is F1Laps' meta setup. F1Laps takes the median of each setting "
        "across its 100 fastest setups, one setting at a time. So the column can mix values that "
        "no single driver runs together, and a value can fall between two clicks. It is the same "
        "in the Race and Time Trial views.",
    ]
    if sheet and game == "f1-26":
        out += [
            "The Stable column is the site author's own recipe. It starts from the F1Laps Meta "
            "values and from the 100 fastest race setups, so it is the same in the Race and Time "
            "Trial views. Laps in the 2026 cars set its differential, brake and rear anti-roll bar "
            "rules. Laps in the 2025 cars set its rear wing rule.",
            "Its rear wing is the meta value plus 3 clicks, or the median rear wing of the race "
            "setups when that is higher. At Barcelona, 3 more clicks cut big rear slides into La "
            "Caixa, the Turn 10 hairpin, from 7 in 11 passes to 3 in 5. Where the meta front wing "
            "is 50, the highest the game allows, the rear wing keeps the meta value. The front "
            "wing cannot rise there to balance more rear wing.",
            "Its rear anti-roll bar is the value the softest quarter of the race setups runs. It "
            "is never stiffer than the meta value and never more than 3 clicks softer. At Madrid "
            "the author drove 18 laps on a rear bar 3 clicks softer than the meta value and 15 "
            "laps on one 5 clicks softer. On the softer bar the rear slid on throttle 1.80 times "
            "a lap, against 1.33 on the stiffer one. The car also understeered for 28% of its "
            "high-speed cornering, against 22%. Where "
            "F1Laps lists fewer than five race setups, the rear wing is the meta value plus 3 and "
            "the rear anti-roll bar is the meta value minus 3.",
            "The Stable column sets the on-throttle differential to 75%. At Monaco on 85% and 90%, "
            "both rear wheels spun up out of slow corners 11 times, and each one ended in a "
            "flashback. It sets the off-throttle differential to 50%, because the inside rear "
            "wheel locked under braking at Monaco on 30%. At Barcelona the author drove 8 laps on "
            "the meta setup and 37 on this column in one race weekend. The rear slid on throttle "
            "0.75 times a lap on the meta setup and 0.27 times a lap on this column.",
            "The Stable column keeps F1Laps' brake pressure. The author drove five laps at 100% and "
            "eased off the brake before turning in, and front wheel locks fell from 14 to 7 "
            "against five earlier laps. So the pressure was not the cause. It keeps F1Laps' brake "
            "bias, because the 2026 car already locks its front wheels more than the 2025 car, and "
            "moving the bias forward would lock them more.",
            "Every other setting keeps the meta value. A half value rounds to the lower wing, the "
            "softer spring and anti-roll bar, the higher ride height, the higher brake pressure and "
            "the more forward bias. The author has raced earlier versions of the column at 10 "
            "tracks since 26 October 2026.",
            "The Segrob column is tuned to the site author's own driving. At the 11 tracks the "
            "author has driven in the 2026 cars, each setup starts from the one last driven there. "
            "At the other 14 it starts from the F1Laps Meta values, and the author's races in the "
            "2025 cars set the changes. At the 10 tracks driven in both cars, the rear wheels spun "
            "up most at the same tracks.",
            "Its on-throttle differential is 80% or more at most tracks, and 50% to 65% at Monaco, "
            "Baku and Singapore, where the author's rear wheels spin up most. Its off-throttle "
            "differential is 35% to 50%. The author has driven the 2026 cars on 75% to 90%, so "
            "the higher values are not yet tested.",
            "The Friend column is for the friend who races with the author in career mode. The "
            "friend has no recorded laps in the 2026 cars. Each setup starts from the F1Laps Meta "
            "values, and the friend's races in the 2025 cars set the differential, brake bias and "
            "rear wing changes. The off-throttle differential, front tyre pressures and rear "
            "wing follow the rule the friend confirmed at Japan in the 2025 cars, which the F1 25 "
            "sheet explains. Nobody has driven these setups yet.",
        ]
    elif sheet and GAMES[game]["stable"]:
        out += [
            "The Stable column is the site author's own recipe. It starts from the F1Laps Meta "
            "values and from the 100 fastest race setups, so it is the same in the Race and Time "
            "Trial views. Its rear wing is the meta value plus 3 clicks, or the median rear wing of "
            "the race setups when that is higher. At Japan the meta rear wing is 12, the race "
            "setups' median is 23, and the author raced on 25.",
            "Its rear anti-roll bar is the value the softest quarter of the race setups runs, and "
            "never stiffer than the meta value. At Bahrain and Japan the author softened the rear "
            "bar to 9 by hand, the value this rule gives at both tracks. Where F1Laps lists fewer "
            "than five race setups, the rear wing is the meta value plus 3 and the rear anti-roll "
            "bar is the meta value minus 3.",
            "It sets the differential to 75% on throttle and 50% off throttle. It keeps F1Laps' "
            "brake pressure. The author set 100% at 13 of 14 race weekends, and the front wheels "
            "locked no more often than at 95%. It moves front brake bias 1 point forward. Every "
            "other setting keeps the meta value. A half value rounds to the lower wing, the softer "
            "spring and anti-roll bar, the higher ride height, the higher brake pressure and the "
            "more forward bias. The author has driven the recipe at 24 tracks since 20 October "
            "2026.",
            "At Bahrain and Japan, the Stable column shows the setup the author drove there "
            "instead, in a career race weekend on 29 and 30 October 2026.",
            "The Segrob column is tuned to the site author's own driving, from races recorded "
            "between October and December 2026. Each setup starts from one the author raced at "
            "the track. The author drives without traction control or ABS. It is the same in the "
            "Race and Time Trial views, and the three reverse layouts have none.",
            "Its on-throttle differential is 90% or 100% at most tracks. It is lower where the "
            "author's rear wheels spin up or the car slides most, down to 75% at Monaco and Baku. "
            "Its off-throttle differential is below 50% at most tracks, because the author rarely "
            "slides under braking. Its rear anti-roll bar is stiffer than the one last raced at "
            "13 tracks, because a softer bar did not cut the author's slides. Its rear wing is "
            "lower where the author slides least. Most setups in the column have not been "
            "driven yet exactly as shown.",
            "The Friend column is for the friend who races with the author in career mode. The "
            "game hides the friend's setups, so each one starts from the F1Laps Meta values. At "
            "Imola it uses the wings, differential and suspension the friend raced there in "
            "October 2026. The friend's recorded races set the differential, brake bias and rear "
            "wing changes.",
            "Its on-throttle differential is lower where the friend slides or spins the rear "
            "wheels more. Where the friend's rear wheels lock under braking, the brake bias is "
            "further forward.",
            "At Japan the car pushed in slow corners, where the friend coasts through the apex "
            "off the throttle. On 6 December 2026 the friend drove Japan on a 100% on-throttle "
            "differential, a 30% off-throttle differential, 26.5 psi front tyres and 3 more "
            "clicks of rear wing, and called it perfect. Every other track follows the same rule. "
            "The on-throttle differential is 100% wherever the friend's races average 0.25 "
            "slides a lap or fewer on corner exit, the rate at Japan. The off-throttle differential is "
            "30% or the meta value, whichever is higher. The front tyres run at 26.5 psi at most. "
            "The rear wing gains one click for each psi taken off the front tyres, and one more "
            "when the off-throttle differential drops by 10% or more, up to 3 clicks. Imola keeps "
            "the friend's own values. Only Japan has been driven exactly as shown.",
        ]
    return out


def notes(tracks, game):
    out = columns(game, sheet=True) + [
        "A wet setting is the value most of the fastest wet setups run. When F1Laps' "
        "median is a value whose share is within 10 points of the most common one's, the median "
        "wins. Where F1Laps lists fewer than five setups, or leaves a setting off its setup "
        "pages, the sheet uses F1Laps' meta value, the median of its 100 fastest setups.",
        "A median can fall between two clicks, such as 26.5 on a wing. Pick either neighbouring "
        "click.",
        "The sheets leave out qualifying setups, because career mode's parc fermé makes "
        "qualifying run on the race setup. Time Trial has no tyre wear or fuel load, so its "
        "setups suit a single lap. If the tyres overheat or wear fast in a race, raise the tyre "
        "pressures.",
    ]
    dry_only = [t["name"] for t in tracks if not t["wet"]]
    if dry_only:
        out.append(f"F1Laps has no wet data for {names(dry_only)}. For those, start from the dry "
                   "setup, add wing at both ends, soften the suspension, and move brake bias "
                   "slightly rearward.")
    out.append("The game can't import setup files. Type a setup in once, then save it in the game "
               "as a custom setup for that track.")
    return "".join(f"<p>{p}</p>" for p in out)


def version_html():
    if VERSION == "dev":
        return f'<p>Development build. The source is on <a href="{REPO}">GitHub</a>.</p>'
    return (f'<p>Version <a href="{REPO}/releases/tag/{VERSION}">{VERSION}</a>. '
            f'The source is on <a href="{REPO}">GitHub</a>.</p>')


def esc(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


BREAKDOWN = {
    "title": "{short} Setup Breakdown",
    "lede": "What up to 100 of the fastest race setups on F1Laps run for every setting, for "
            "{lede_cars}, against F1Laps' median of its 100 fastest.{extra} A switch shows the "
            "fastest Time Trial setups instead. Qualifying setups are left out, because career "
            "mode's parc fermé makes qualifying run on the race setup. The blue bar is the Popular "
            "column's value on a dry sheet, the whole setup the most drivers run, so it isn't "
            "always the most common value for each setting. Cards with an orange border are where that "
            "value differs from the median.",
    "description": "How many of the fastest {short} race and Time Trial setups on F1Laps run "
                   "each value, setting by setting, for every track, against F1Laps' median.",
}


def build():
    common = (ROOT / "templates" / "common.js").read_text()
    template = (ROOT / "templates" / "sheet.html").read_text().replace("__COMMON__", common)
    breakdown = (ROOT / "templates" / "breakdown.html").read_text().replace("__COMMON__", common)
    for game, g in GAMES.items():
        data = json.loads((ROOT / "data" / f"{game}.json").read_text())
        fetched = datetime.date.fromisoformat(data["fetched"])
        tested = ROOT / "data" / f"stable-{game}.json"
        tested = json.loads(tested.read_text()) if tested.exists() else {}
        segrob = ROOT / "data" / f"segrob-{game}.json"
        segrob = json.loads(segrob.read_text()) if segrob.exists() else {}
        friend = ROOT / "data" / f"friend-{game}.json"
        friend = json.loads(friend.read_text()) if friend.exists() else {}
        for mode, m in MODES.items():
            fill = dict(g, game=game)
            config = {
                "key": f"sheet-{game}-{mode}",
                "cars": g["cars"],
                "stable": game if g["stable"] else False,
                "tested": tested,
                "segrob": segrob,
                "friend": friend,
                "fetched": f"{fetched.day} {fetched:%B %Y}",
                "notes": notes(data["tracks"], game) + version_html(),
            }
            html = (template
                    .replace("__TITLE__", m["title"].format(**fill))
                    .replace("__DESCRIPTION__", esc(m["description"].format(**fill)))
                    .replace("__LEDE__", m["lede"].format(**fill))
                    .replace("__BREAKDOWN_URL__", f"/{game}/breakdown/")
                    .replace("__CONFIG__", json.dumps(config, ensure_ascii=False))
                    .replace("__DATA__", json.dumps(data["tracks"], separators=(",", ":"),
                                                    ensure_ascii=False)))
            out = ROOT / "site" / m["path"].format(**fill) / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(page(html))
            print(f"wrote {out.relative_to(ROOT)} ({len(data['tracks'])} tracks)")
        fill = dict(g, game=game)
        config = {"key": f"breakdown-{game}", "cars": g["cars"],
                  "fetched": f"{fetched.day} {fetched:%B %Y}",
                  "notes": "".join(f"<p>{p}</p>" for p in columns(game)) + version_html()}
        html = (breakdown
                .replace("__TITLE__", BREAKDOWN["title"].format(**fill))
                .replace("__DESCRIPTION__", esc(BREAKDOWN["description"].format(**fill)))
                .replace("__LEDE__", BREAKDOWN["lede"].format(**fill))
                .replace("__SHEET_URL__", f"/{game}/")
                .replace("__CONFIG__", json.dumps(config, ensure_ascii=False))
                .replace("__DATA__", json.dumps(data["tracks"], separators=(",", ":"), ensure_ascii=False)))
        out = ROOT / "site" / game / "breakdown" / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(html))
        print(f"wrote {out.relative_to(ROOT)} ({len(data['tracks'])} tracks)")
    index = (ROOT / "templates" / "index.html").read_text().replace("__VERSION__", version_html())
    (ROOT / "site" / "index.html").write_text(page(index))
    print("wrote site/index.html")
    for f in sorted((ROOT / "static").iterdir()):
        shutil.copy(f, ROOT / "site" / f.name)
    print(f"copied static/ into site/ (version {VERSION})")


if __name__ == "__main__":
    build()
