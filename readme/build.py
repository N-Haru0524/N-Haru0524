#!/usr/bin/env python3
"""Profile README の画像（assets/*.svg）を content.json と GitHub の公開データから作る．

  python3 readme/build.py            # GITHUB_TOKEN があれば統計を取得し直す
  python3 readme/build.py --offline  # readme/stats.json のキャッシュだけで作る

標準ライブラリのみ．統計の取得に失敗したら前回の stats.json を使う．
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = json.loads((ROOT / "readme/content.json").read_text(encoding="utf-8"))
STATS_PATH = ROOT / "readme/stats.json"
ASSETS = ROOT / "assets"

W = 840
FONT = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, "
        "'Hiragino Sans', 'Noto Sans JP', 'Yu Gothic', sans-serif")
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

THEMES = {
    "light": dict(bg="#ffffff", card="#f6f8fa", border="#d0d7de", text="#1f2328", muted="#59636e",
                  accent="#0969da", accent2="#bf5700", chip="#eef4fb", chip_text="#0550ae",
                  grid0="#ebedf0", grid=["#c6e1fb", "#7ab8f5", "#2f81f7", "#0a4fb0"]),
    "dark": dict(bg="#0d1117", card="#161b22", border="#30363d", text="#e6edf3", muted="#8d96a0",
                 accent="#4493f8", accent2="#f0883e", chip="#132339", chip_text="#79c0ff",
                 grid0="#1c2230", grid=["#0e3a6e", "#1660c4", "#3d8ef7", "#9ccbff"]),
}

LANG_COLORS = {"Python": "#3572A5", "C++": "#f34b7d", "JavaScript": "#f1e05a", "HTML": "#e34c26",
               "CSS": "#663399", "Shell": "#89e051", "Dockerfile": "#384d54", "Docker": "#384d54",
               "C": "#555555", "TypeScript": "#3178c6", "CMake": "#DA3434", "Jupyter Notebook": "#DA5B0B",
               "SCSS": "#c6538c", "Ruby": "#701516", "TeX": "#3D6117", "Python3": "#3572A5"}


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s), quote=True)


def text_w(s, size):
    """だいたいの文字幅（折り返し・中央寄せ用）．"""
    w = 0.0
    for ch in str(s):
        if ord(ch) > 0x2E80:
            w += 1.0
        elif ch in "il.,:;|!'`":
            w += 0.28
        elif ch.isupper() or ch in "mwMW@%&":
            w += 0.68
        else:
            w += 0.54
    return w * size


def wrap(s, size, width, max_lines=3):
    words, lines, cur = str(s).split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if text_w(t, size) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


def svg(h, body, label, t):
    style = (f"<style>text{{font-family:{FONT};fill:{t['text']}}}.m{{fill:{t['muted']}}}"
             f".a{{fill:{t['accent']}}}.a2{{fill:{t['accent2']}}}.mono{{font-family:{MONO}}}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-label="{esc(label)}"><title>{esc(label)}</title>{style}{body}</svg>\n')


def frame(h, t, inset=1):
    return (f'<rect x="{inset}" y="{inset}" width="{W-2*inset}" height="{h-2*inset}" rx="14" '
            f'fill="{t["bg"]}" stroke="{t["border"]}"/>')


def chip(x, y, label, t, size=13):
    w = text_w(label, size) + 22
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="26" rx="13" fill="{t["chip"]}"/>'
            f'<text x="{x + w/2:.0f}" y="{y+17.5}" font-size="{size}" text-anchor="middle" '
            f'style="fill:{t["chip_text"]}">{esc(label)}</text>'), w


def section(title, sub, t):
    h = 64
    body = (f'<rect x="0" y="22" width="5" height="26" rx="2" fill="{t["accent"]}"/>'
            f'<text x="18" y="44" font-size="24" font-weight="700">{esc(title)}</text>')
    if sub:
        body += (f'<text x="{18 + text_w(title, 24) + 16:.0f}" y="44" font-size="14" class="m">'
                 f'{esc(sub)}</text>')
    return svg(h, body, title, t)


# ---------------------------------------------------------------- stats
QUERY = """
query($login:String!){ user(login:$login){
  followers{totalCount}
  contributionsCollection{ totalCommitContributions totalPullRequestContributions
    totalIssueContributions restrictedContributionsCount
    contributionCalendar{ totalContributions weeks{ contributionDays{ contributionCount date } } } }
  repositories(ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC, first:100){
    totalCount nodes{ name stargazerCount languages(first:10){ edges{ size node{ name color } } } } }
}}"""


def fetch_stats():
    token = os.environ.get("GITHUB_TOKEN")
    if not token or "--offline" in sys.argv:
        return None
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": CONTENT["user"]}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-builder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    u = data["data"]["user"]
    cc = u["contributionsCollection"]
    langs, colors = {}, {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            langs[n] = langs.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {
        "updated": dt.date.today().isoformat(),
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "followers": u["followers"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "languages": sorted(langs.items(), key=lambda kv: -kv[1]),
        "lang_colors": colors,
        "days": [[d["date"], d["contributionCount"]] for d in days],
    }


def load_stats():
    try:
        s = fetch_stats()
        if s:
            STATS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            return s
    except Exception as e:  # noqa: BLE001  統計が取れなくても他の画像は作る
        print(f"warning: stats fetch failed: {e}", file=sys.stderr)
    if STATS_PATH.exists():
        return json.loads(STATS_PATH.read_text(encoding="utf-8"))
    return None


# ---------------------------------------------------------------- cards
def hero(t):
    c = CONTENT["hero"]
    h = 260
    body = frame(h, t)
    # 右側: 双腕ロボットがペグを穴に組み付ける抽象図（関節＝円，リンク＝線）
    arm, part = t["accent"], t["accent2"]
    body += (f'<rect x="520" y="210" width="300" height="10" rx="5" fill="{t["border"]}"/>'
             f'<rect x="628" y="170" width="84" height="40" rx="5" fill="{part}" opacity="0.35"/>'
             f'<rect x="661" y="170" width="18" height="16" fill="{t["bg"]}"/>'
             f'<rect x="662" y="124" width="16" height="38" rx="3" fill="{part}"/>'
             f'<path d="M670 150 v12" stroke="{t["bg"]}" stroke-width="2" stroke-dasharray="3 3"/>')
    body += (f'<g stroke="{arm}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" fill="none">'
             f'<path d="M548 210 V150 L602 92 L670 100 V112"/>'
             f'<path d="M792 210 V150 L756 104 L728 160 L722 172"/></g>'
             f'<g stroke="{arm}" stroke-width="5" stroke-linecap="round">'
             f'<path d="M658 114 H682 M658 114 v16 M682 114 v16"/>'
             f'<path d="M722 174 v24 M722 178 h-8 M722 194 h-8"/></g>')
    for (x, y) in [(548, 150), (602, 92), (670, 100), (792, 150), (756, 104)]:
        body += f'<circle cx="{x}" cy="{y}" r="9" fill="{t["bg"]}" stroke="{arm}" stroke-width="4"/>'
    for x in (548, 792):
        body += f'<rect x="{x-18}" y="200" width="36" height="12" rx="3" fill="{t["muted"]}"/>'
    # 左側: テキスト
    x = 44
    body += (f'<text x="{x}" y="78" font-size="40" font-weight="800">{esc(c["name"])}</text>'
             f'<text x="{x + text_w(c["name"], 40) + 18:.0f}" y="78" font-size="20" class="m">'
             f'{esc(c["name_ja"])}</text>'
             f'<text x="{x}" y="112" font-size="17" font-weight="600" class="a">{esc(c["role"])}</text>')
    for i, line in enumerate(c["lines"]):
        body += f'<text x="{x}" y="{146 + i*24}" font-size="15" class="m">{esc(line)}</text>'
    cx = x
    for tag in c["tags"]:
        g, w = chip(cx, 196, tag, t)
        body += g
        cx += w + 8
    label = f'{c["name"]} ({c["name_ja"]}) — {c["role"]} — ' + " / ".join(c["lines"])
    return svg(h, body, label, t)


def stats_card(s, t):
    h = 250
    body = frame(h, t)
    body += '<text x="32" y="44" font-size="18" font-weight="700">GitHub</text>'
    if not s:
        body += '<text x="32" y="80" font-size="14" class="m">Stats will appear after the first workflow run.</text>'
        return svg(h, body, "GitHub stats", t)
    body += (f'<text x="{W-32}" y="44" font-size="12" text-anchor="end" class="m">'
             f'updated {esc(s["updated"])}</text>')
    items = [("Contributions", s["contributions"], "last year"), ("Commits", s["commits"], "last year"),
             ("Pull requests", s["prs"], "last year"), ("Public repos", s["repos"], ""),
             ("Stars", s["stars"], ""), ("Followers", s["followers"], "")]
    for i, (k, v, note) in enumerate(items):
        col, row = i % 3, i // 3
        x, y = 32 + col * 120, 92 + row * 62
        body += (f'<text x="{x}" y="{y}" font-size="26" font-weight="700">{v:,}</text>'
                 f'<text x="{x}" y="{y+20}" font-size="12" class="m">{esc(k)}</text>')
    # 言語
    lx, ly, lw = 420, 70, 388
    langs = [(n, b) for n, b in s["languages"] if n not in ("HTML", "CSS", "SCSS")] or s["languages"]
    total = sum(b for _, b in langs[:6]) or 1
    body += f'<text x="{lx}" y="{ly}" font-size="13" font-weight="600">Top languages</text>'
    cx = lx
    body += f'<clipPath id="lb"><rect x="{lx}" y="{ly+10}" width="{lw}" height="10" rx="5"/></clipPath><g clip-path="url(#lb)">'
    for n, b in langs[:6]:
        w = lw * b / total
        col = s.get("lang_colors", {}).get(n) or LANG_COLORS.get(n, t["muted"])
        body += f'<rect x="{cx:.1f}" y="{ly+10}" width="{w+0.5:.1f}" height="10" fill="{col}"/>'
        cx += w
    body += "</g>"
    for i, (n, b) in enumerate(langs[:6]):
        x, y = lx + (i % 3) * 130, ly + 42 + (i // 3) * 20
        col = s.get("lang_colors", {}).get(n) or LANG_COLORS.get(n, t["muted"])
        body += (f'<circle cx="{x+5}" cy="{y-4}" r="5" fill="{col}"/>'
                 f'<text x="{x+15}" y="{y}" font-size="12">{esc(n)} '
                 f'<tspan class="m">{100*b/total:.1f}%</tspan></text>')
    # 直近の草（32週）
    days = s.get("days", [])[-32 * 7:]
    gx, gy, cs = lx, 140, 12
    if days:
        mx = max(c for _, c in days) or 1
        start = dt.date.fromisoformat(days[0][0]).weekday()  # 月=0
        start = (start + 1) % 7  # 日曜はじまり
        for i, (d, c) in enumerate(days):
            k = i + start
            col = t["grid0"] if c == 0 else t["grid"][min(3, int(4 * c / (mx + 1)))]
            body += (f'<rect x="{gx + (k // 7) * cs}" y="{gy + (k % 7) * cs}" '
                     f'width="{cs-2}" height="{cs-2}" rx="2" fill="{col}"/>')
    label = (f'GitHub — Contributions in the last year: {s["contributions"]} / Commits {s["commits"]} / '
             f'Pull requests {s["prs"]} / Public repos {s["repos"]} / Stars {s["stars"]} / '
             f'Top languages: ' + ", ".join(n for n, _ in langs[:5]))
    return svg(h, body, label, t)


def pub_tile(p, t, featured):
    h = 132
    body = frame(h, t)
    col = t["accent2"] if featured else t["accent"]
    body += f'<rect x="1" y="20" width="5" height="{h-40}" rx="2" fill="{col}"/>'
    body += (f'<text x="28" y="40" font-size="14" font-weight="700" style="fill:{col}">{esc(p["venue"])}</text>'
             f'<text x="{28 + text_w(p["venue"], 14) + 12:.0f}" y="40" font-size="13" class="m">'
             f'{esc(p["place"])} · {esc(p["kind"])}</text>')
    for i, line in enumerate(wrap(p["title"], 19, W - 70, 2)):
        body += f'<text x="28" y="{74 + i*28}" font-size="19" font-weight="600">{esc(line)}</text>'
    label = f'{p["venue"]} ({p["place"]}): {p["title"]}'
    return svg(h, body, label, t)


def project_tile(p, t, width):
    h = 170
    w = width
    body = (f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="{t["bg"]}" stroke="{t["border"]}"/>')
    # リポジトリアイコン
    body += (f'<path d="M28 30 h12 a3 3 0 0 1 3 3 v18 h-12 a3 3 0 0 0 -3 3 z" fill="none" '
             f'stroke="{t["muted"]}" stroke-width="2"/>')
    body += f'<text x="54" y="50" font-size="22" font-weight="700" class="a">{esc(p["name"])}</text>'
    meta = p.get("meta", "")
    if meta == "Live":
        mw = text_w("Live", 12) + 26
        body += (f'<rect x="{w-28-mw:.0f}" y="31" width="{mw:.0f}" height="24" rx="12" fill="none" '
                 f'stroke="#1a7f37" stroke-width="1.5"/><circle cx="{w-28-mw+12:.0f}" cy="43" r="4" fill="#2da44e"/>'
                 f'<text x="{w-28-mw+20:.0f}" y="47.5" font-size="12" style="fill:#2da44e">Live</text>')
    for i, line in enumerate(wrap(p["desc"], 15, w - 56, 2)):
        body += f'<text x="28" y="{88 + i*22}" font-size="15" class="m">{esc(line)}</text>'
    col = LANG_COLORS.get(p["lang"], t["muted"])
    body += (f'<circle cx="34" cy="{h-30}" r="6" fill="{col}"/>'
             f'<text x="46" y="{h-25}" font-size="13">{esc(p["lang"])}</text>')
    if meta and meta != "Live":
        body += f'<text x="{w-28}" y="{h-25}" font-size="13" text-anchor="end" class="m">{esc(meta)}</text>'
    label = f'{p["name"]} — {p["desc"]} ({p["lang"]}{", " + meta if meta else ""})'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(label)}"><title>{esc(label)}</title><style>text{{font-family:{FONT};'
            f'fill:{t["text"]}}}.m{{fill:{t["muted"]}}}.a{{fill:{t["accent"]}}}</style>{body}</svg>\n')


def skills_card(t):
    rows = CONTENT["skills"]
    h = 40 + len(rows) * 46 + 10
    body = frame(h, t)
    for i, (cat, items) in enumerate(rows):
        y = 34 + i * 46
        body += f'<text x="32" y="{y+18}" font-size="14" font-weight="700">{esc(cat)}</text>'
        cx = 200
        for it in items:
            g, w = chip(cx, y, it, t)
            if cx + w > W - 24:
                break
            body += g
            cx += w + 8
    label = "Skills — " + " / ".join(f'{c}: {", ".join(i)}' for c, i in rows)
    return svg(h, body, label, t)


def timeline_card(t):
    rows = CONTENT["timeline"]
    h = 40 + len(rows) * 40
    body = frame(h, t)
    x0 = 120
    body += f'<line x1="{x0}" y1="34" x2="{x0}" y2="{h-30}" stroke="{t["border"]}" stroke-width="2"/>'
    prev = None
    for i, (year, ev) in enumerate(rows):
        y = 44 + i * 40
        if year != prev:
            body += f'<text x="{x0-24}" y="{y+5}" font-size="15" font-weight="700" text-anchor="end" class="mono">{esc(year)}</text>'
        prev = year
        col = t["accent2"] if "presentation" in ev else t["accent"]
        body += (f'<circle cx="{x0}" cy="{y}" r="6" fill="{t["bg"]}" stroke="{col}" stroke-width="3"/>'
                 f'<text x="{x0+24}" y="{y+5}" font-size="15">{esc(ev)}</text>')
    label = "Timeline — " + " / ".join(f"{y}: {e}" for y, e in rows)
    return svg(h, body, label, t)


def link_pill(name, t):
    w = int(text_w(name, 14) + 52)
    icon = {"website": f'<circle cx="22" cy="18" r="7" fill="none" stroke="{t["accent"]}" stroke-width="1.8"/>'
                       f'<path d="M15 18 h14 M22 11 c-4 4 -4 10 0 14 c4 -4 4 -10 0 -14" fill="none" '
                       f'stroke="{t["accent"]}" stroke-width="1.5"/>',
            "linkedin": f'<rect x="15" y="11" width="14" height="14" rx="3" fill="{t["accent"]}"/>'
                        f'<text x="22" y="22.5" font-size="10" font-weight="700" text-anchor="middle" '
                        f'style="fill:{t["bg"]}">in</text>'}.get(name.lower(), "")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="36" viewBox="0 0 {w} 36" role="img" '
            f'aria-label="{esc(name)}"><title>{esc(name)}</title><style>text{{font-family:{FONT}}}</style>'
            f'<rect x="0.5" y="0.5" width="{w-1}" height="35" rx="18" fill="{t["bg"]}" stroke="{t["border"]}"/>'
            f'{icon}<text x="38" y="23" font-size="14" font-weight="600" style="fill:{t["text"]}">{esc(name)}</text></svg>\n')


def footer(t):
    h = 70
    body = (f'<line x1="0" y1="20" x2="{W}" y2="20" stroke="{t["border"]}"/>'
            f'<text x="{W/2}" y="52" font-size="14" text-anchor="middle" class="m">'
            f'{esc(CONTENT["hero"]["name"])} · <tspan class="a">{esc(CONTENT["site"].split("//")[1].rstrip("/"))}</tspan></text>')
    return svg(h, body, f'{CONTENT["hero"]["name"]} — {CONTENT["site"]}', t)


# ---------------------------------------------------------------- README
def pic(name, alt, width="100%"):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img src="assets/{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')


def link(url, inner):
    return f'<a href="{esc(url)}">{inner}</a>'


def readme(alts):
    c = CONTENT
    out = [link(c["site"], pic("hero", alts["hero"])), ""]
    out += ["<!-- github:start -->", pic("github", alts["github"]), "<!-- github:end -->", ""]
    out += [pic("research", "Research — Publications")]
    for i, p in enumerate(c["publications"]):
        out.append(link(p["url"], pic(f"pub-{i}", alts[f"pub-{i}"])))
    out += ["", pic("projects", "Projects")]
    row = []
    for p in c["projects"]:
        url = p.get("url") or f'https://github.com/{p["repo"]}'
        n = f'tile-{p["name"].lower().replace("_", "-")}'
        row.append(link(url, pic(n, alts[n], "100%" if p.get("wide") else "50%")))
    out.append("".join(row))
    out += ["", pic("skills-head", "Skills"), pic("skills", alts["skills"]), ""]
    out += [pic("timeline-head", "Timeline"), pic("timeline", alts["timeline"]), ""]
    out.append("<p>" + "&nbsp;".join(
        link(u, pic(f"link-{n.lower()}", n, "")) for n, u in c["links"]) + "</p>")
    out += ["", link(c["site"], pic("footer", alts["footer"])), ""]
    return "\n".join(out)


def main():
    stats = load_stats()
    ASSETS.mkdir(exist_ok=True)
    alts = {}

    def put(name, fn):
        for mode, t in THEMES.items():
            s = fn(t)
            (ASSETS / f"{name}-{mode}.svg").write_text(s, encoding="utf-8")
        alts[name] = html.unescape(s.split('aria-label="')[1].split('"')[0])

    put("hero", hero)
    put("github", lambda t: stats_card(stats, t))
    put("research", lambda t: section("Research", "Publications & presentations", t))
    for i, p in enumerate(CONTENT["publications"]):
        put(f"pub-{i}", lambda t, p=p, i=i: pub_tile(p, t, i == 0))
    put("projects", lambda t: section("Projects", "", t))
    for p in CONTENT["projects"]:
        n = f'tile-{p["name"].lower().replace("_", "-")}'
        put(n, lambda t, p=p: project_tile(p, t, W if p.get("wide") else W // 2))
    put("skills-head", lambda t: section("Skills", "", t))
    put("skills", skills_card)
    put("timeline-head", lambda t: section("Timeline", "", t))
    put("timeline", timeline_card)
    put("footer", footer)
    for n, _ in CONTENT["links"]:
        put(f"link-{n.lower()}", lambda t, n=n: link_pill(n, t))
    (ROOT / "README.md").write_text(readme(alts), encoding="utf-8")
    print(f"built {len(alts)} images")


if __name__ == "__main__":
    main()
