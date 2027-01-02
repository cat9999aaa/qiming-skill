#!/usr/bin/env python3
"""Build the four-language, multi-page Qiming website with the standard library."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape


HERE = Path(__file__).resolve().parent
LOCALES = {"zh-CN": "", "zh-TW": "zh-TW", "ja": "ja", "en": "en"}
PAGES = ("home", "start", "how", "domains", "cases", "articles", "prompts", "feedback", "story", "updates", "faq", "more")
MAIN_NAV = ("home", "start", "how", "domains", "cases", "articles", "prompts", "feedback")
MOBILE_NAV = ("home", "start", "domains", "articles", "more")
MORE_NAV = ("cases", "prompts", "feedback", "story", "updates", "faq")
LANG_LABELS = {"zh-CN": "简中", "zh-TW": "繁中", "ja": "日本語", "en": "EN"}
OG_LOCALES = {"zh-CN": "zh_CN", "zh-TW": "zh_TW", "ja": "ja_JP", "en": "en_US"}


def e(value: object) -> str:
    return html.escape(str(value), quote=True)


def asset_url(name: str) -> str:
    """Give changed static files a new URL so cached CSS/JS cannot outlive HTML."""
    if name not in {"style.css", "app.js", "blood-adapted.css"}:
        raise ValueError("unsupported versioned asset")
    digest = hashlib.sha256((HERE / "assets" / name).read_bytes()).hexdigest()[:12]
    return f"/assets/{name}?v={digest}"


def route(locale: str, page: str = "home") -> str:
    parts = ([LOCALES[locale]] if LOCALES[locale] else []) + ([page] if page != "home" else [])
    return "/" + "/".join(parts) + ("/" if parts else "")


def article_route(locale: str, slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("invalid article slug")
    return route(locale, "articles") + slug + "/"


def article_catalog() -> list[dict]:
    items = json.loads((HERE / "articles" / "catalog.json").read_text(encoding="utf-8"))["items"]
    if not items or len({item["slug"] for item in items}) != len(items):
        raise ValueError("article catalog needs unique entries")
    for item in items:
        article_route("zh-CN", item["slug"])
        if item["default_locale"] not in item["source"]:
            raise ValueError("article default locale needs full text")
        for locale, filename in item["source"].items():
            if locale not in LOCALES or Path(filename).name != filename or not (HERE / "articles" / filename).is_file():
                raise ValueError("invalid article source")
        for key in ("title", "summary", "availability", "read_label"):
            if set(item[key]) != set(LOCALES):
                raise ValueError("article metadata must cover four locales")
    return items


def repo_slug(url: str | None) -> str | None:
    if url is None:
        return None
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/?", url)
    if not match:
        raise ValueError("repo URL must be a GitHub owner/repository URL")
    return match.group(1)


def validate_site_url(site_url: str) -> str:
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+", site_url):
        raise ValueError("site URL must be an HTTPS origin without a path")
    return site_url


PROJECT = "https://github.com/cat9999aaa/qiming-skill"
AUTHOR_X = "https://x.com/dashen_wang"
NOTE_KEYS = ("added", "fixed", "compatibility", "migration", "upgrade", "rollback")
AUDIT_EXAMPLE = (
    "printf '%s\\n' "
    """'{"task":"demo","scope":"local","kind":"workflow_approval","minutes":1}' """
    """'{"task":"demo","scope":"local","kind":"workflow_approval","minutes":4}' """
    "| qiming reforge audit -"
)


def load_notes(path: Path) -> dict:
    """Validate optional public release copy, never use it to select an installer."""
    def unique(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("duplicate release field")
        return fields

    n = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if (not isinstance(n, dict) or n.get("channel") not in ("stable", "preview")
            or not all(isinstance(n.get(k), str) for k in ("version", "commit", "url"))
            or not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", n.get("version", ""))
            or (n["channel"] == "stable" and "-" in n["version"])
            or not re.fullmatch(r"[0-9a-fA-F]{7,40}", n.get("commit", ""))
            or not re.fullmatch(re.escape(PROJECT) + r"/[A-Za-z0-9._/#-]+", n.get("url", ""))
            or not isinstance(n.get("locales"), dict) or set(n["locales"]) != set(LOCALES)):
        raise ValueError("invalid release channel, version, commit, project URL or locales")
    for values in n["locales"].values():
        if not isinstance(values, dict) or set(values) != set(NOTE_KEYS) or any(
                not isinstance(values.get(key), str) or not values[key].strip() for key in NOTE_KEYS):
            raise ValueError("all six release sections must contain text in every locale")
    return n


def notes_entry(notes: dict, d: dict, locale: str) -> str:
    labels = d["releaseLabels"]
    channel = labels[0 if notes["channel"] == "stable" else 1]
    body = "".join(f'<h3>{e(label)}</h3><p>{e(notes["locales"][locale][key])}</p>'
                   for key, label in zip(NOTE_KEYS, labels[2:], strict=True))
    return (f'<article class="update-row release-notes" data-channel="{e(notes["channel"])}">'
            f'<strong>{e(channel)}</strong><div><h2>v{e(notes["version"])}</h2>'
            f'<a href="{e(notes["url"])}">GitHub · <code>{e(notes["commit"])}</code></a>{body}</div></article>')


def copy_button(value: str, t: dict) -> str:
    label, copied = t["prompt_copy"], t["prompt_copied"]
    return (f'<button class="copy-button" type="button" data-copy="{e(value)}" '
            f'data-default-label="{e(label)}" data-copied-label="{e(copied)}" '
            f'aria-label="{e(label)}"><span aria-hidden="true">⧉</span><span>{e(label)}</span></button>')


def link(locale: str, page: str, label: str, css: str = "") -> str:
    return f'<a class="{e(css)}" href="{route(locale, page)}">{e(label)} <span aria-hidden="true">↗</span></a>'


def link_card(locale: str, page: str, p: dict, index: int) -> str:
    return (f'<a class="pixel-card link-card" href="{route(locale, page)}"><span class="pixel-index">0{index}</span>'
            f'<h2>{e(p["labels"][page])}</h2><p>{e(p["summary"][page])}</p>'
            f'<span class="link-arrow" aria-hidden="true">↗</span></a>')


def fit_panel(fit: dict, article_href: str) -> str:
    columns = []
    for key, section_id in (("fit", "fit-boundary"), ("not_fit", "not-fit-boundary")):
        points = "".join(f'<li>{e(item)}</li>' for item in fit[key + "_points"])
        columns.append(f'<article class="pixel-card fit-card" id="{section_id}"><h2>{e(fit[key + "_title"])}</h2>'
                       f'<p>{e(fit[key + "_body"])}</p><ul>{points}</ul></article>')
    return (f'<section class="page-section wrap fit-section"><div class="fit-grid">{"".join(columns)}</div>'
            f'<p class="guide-link-row" id="full-guide"><a href="{e(article_href)}">{e(fit["long_label"])} ↗</a>'
            f'<span>{e(fit["long_note"])}</span></p></section>')


def article_inline(value: str) -> str:
    pieces = re.split(r"(`[^`]+`|https://[^\s，。]+)", value)
    return "".join(f'<code>{e(piece[1:-1])}</code>' if piece.startswith("`") and piece.endswith("`") else
                   f'<a href="{e(piece)}" rel="noopener noreferrer">{e(piece)}</a>'
                   if piece.startswith("https://") else e(piece) for piece in pieces)


def longform_article(item: dict, locale: str, labels: dict, articles: list[dict]) -> str:
    """Render one catalogued Markdown article without a runtime dependency."""
    source = (HERE / "articles" / item["source"][locale]).read_text(encoding="utf-8")
    lines = source.splitlines()
    headings: list[tuple[str, str]] = []
    section_number = 0
    for line in lines:
        if line.startswith("## "):
            section_number += 1
            heading = line[3:]
            heading_id = ("guide-omarchy-ai" if "Omarchy" in heading else
                          "guide-pi-submember" if "Pi Agent" in heading else f"guide-section-{section_number}")
            headings.append((heading_id, heading))
    sections: list[str] = []
    paragraph: list[str] = []
    code: list[str] | None = None
    current_section = 0
    title: str | None = None

    def flush() -> None:
        if paragraph:
            sections.append(f'<p>{article_inline(" ".join(paragraph))}</p>')
            paragraph.clear()

    for line in lines:
        if code is not None:
            if line.startswith("```"):
                sections.append(f'<pre><code>{e(chr(10).join(code))}</code></pre>')
                code = None
            else:
                code.append(line)
        elif line.startswith("```"):
            flush()
            code = []
        elif not line.strip():
            flush()
        elif line.startswith("### "):
            flush()
            sections.append(f'<h3>{e(line[4:])}</h3>')
        elif line.startswith("## "):
            flush()
            heading_id, heading = headings[current_section]
            current_section += 1
            sections.append(f'<h2 id="{heading_id}">{e(heading)}</h2>')
        elif line.startswith("# "):
            flush()
            if title is not None:
                raise ValueError("longform article has multiple titles")
            title = line[2:]
        else:
            paragraph.append(line)
    flush()
    if code is not None:
        raise ValueError("unfinished code fence in longform article")
    if title is None:
        raise ValueError("longform article needs a title")
    toc = "".join(f'<a href="#{heading_id}">{e(heading)}</a>' for heading_id, heading in headings)
    d = home_data(locale)
    series_links = []
    for index, other in enumerate(articles, 1):
        current = ' aria-current="page"' if other["slug"] == item["slug"] else ""
        series_links.append(
            f'<a href="{article_route(locale if locale in other["source"] else other["default_locale"], other["slug"])}"{current}>'
            f'<span>{index:02d}</span><strong>{e(other["title"][locale])}</strong><span aria-hidden="true">↗</span></a>'
        )
    series = "".join(series_links)
    return (f'<section class="page-section wrap longform"><div class="article-heading">'
            f'<a href="{route(locale, "articles")}">← {e(labels["articles"])}</a>'
            f'<time datetime="{e(item["published"])}">{e(item["published"])}</time></div>'
            f'<header class="article-lead"><span class="eyebrow">QIMING / FIELD NOTES</span>'
            f'<h1 class="guide-title">{e(title)}</h1>'
            f'<p class="article-summary">{e(item["summary"][locale])}</p></header><div class="guide-layout">'
            f'<details class="guide-toc" open><summary>{e(d["toc"])} <span>{len(headings)}</span></summary>'
            f'<nav class="toc-links" aria-label="{e(d["toc"])}">{toc}</nav></details>'
            f'<article class="guide-prose">{"".join(sections)}</article></div>'
            f'<nav class="article-series" aria-label="{e(d["related"])}"><h2>{e(d["related"])}</h2>'
            f'<div class="article-series-links">{series}</div></nav></section>')


def header(locale: str, page: str, p: dict) -> str:
    desktop = "".join(f'<a href="{route(locale, key)}"{(" aria-current=" + chr(34) + "page" + chr(34)) if key == page else ""}>{e(p["labels"][key])}</a>' for key in MAIN_NAV)
    icons = ("⌂", "✦", "▦", "▤", "···")
    mobile = "".join(
        f'<a href="{route(locale, key)}"{(" aria-current=" + chr(34) + "page" + chr(34)) if key == page else ""}>'
        f'<span class="mobile-icon" aria-hidden="true">{icon}</span><span>{e(p["labels"][key])}</span></a>'
        for key, icon in zip(MOBILE_NAV, icons, strict=True))
    languages = "".join(
        f'<a href="{route(code, page)}" lang="{code}" hreflang="{code}"'
        f'{(" aria-current=" + chr(34) + "page" + chr(34)) if code == locale else ""}>{e(label)}</a>'
        for code, label in LANG_LABELS.items())
    return (f'<div class="top-signal"><span>QIMING // YOUR WORKSPACE, CONTINUED</span><span>● LOCAL FIRST</span></div>'
            f'<header class="site-header" id="top"><div class="wrap header-inner">'
            f'<a class="brand" href="{route(locale)}"><img src="/assets/dual-mark.svg" width="42" height="42" alt="">'
            f'<span><b>启明</b><small>QIMING + REFORGE</small></span></a>'
            f'<nav class="desktop-nav" aria-label="Primary">{desktop}</nav>'
            f'<div class="language-menu" aria-label="Languages">{languages}</div>'
            f'{link(locale, "start", p["labels"]["start"], "header-cta")}</div></header>'
            f'<nav class="mobile-nav" aria-label="Mobile">{mobile}</nav>')


def footer(locale: str, p: dict, t: dict) -> str:
    links = "".join(link(locale, key, p["labels"][key]) for key in ("start", "how", "domains", "cases", "articles", "prompts", "feedback", "story", "updates", "faq"))
    return (f'<footer class="site-footer"><div class="wrap footer-grid"><div>'
            f'<a class="brand" href="{route(locale)}"><img src="/assets/dual-mark.svg" width="42" height="42" alt="">'
            f'<span><b>启明</b><small>QIMING + REFORGE</small></span></a><p>{e(t["footer_line"])}</p></div>'
            f'<nav aria-label="Footer">{links}</nav></div><div class="wrap">{community(locale)}</div><div class="wrap footer-bottom">'
            f'<span>© 2026–2027 王大神 · AI 最严厉的父亲</span><span>{e(t["footer_status"])}</span><a href="#top">↑ TOP</a></div></footer>')


def onboarding(locale):
    return json.loads((HERE / 'onboarding.json').read_text(encoding='utf-8'))[locale]


def before_after(locale):
    o=onboarding(locale)
    columns=''.join(f'<article class="pixel-card before-after-card"><h3>{e(o[key])}</h3><p>{e(o[key+"_note"])}</p><pre class="directory-tree"><code>{e(o["tree_"+key])}</code></pre></article>' for key in ('before','after'))
    return f'<section class="page-section wrap" id="before-after"><div class="section-heading"><span class="eyebrow">PROJECT / BEFORE + AFTER</span><h2>{e(o["title"])}</h2></div><div class="fit-grid">{columns}</div><aside class="pixel-card continuity-proof"><h3>{e(o["smoke_title"])}</h3><p>{e(o["smoke_body"])}</p></aside></section>'


def working_details(locale, article_href, fit):
    o=onboarding(locale)
    headings=''.join(f'<th scope="col">{e(x)}</th>' for x in o['compare_headers'])
    rows=''.join('<tr>'+''.join(f'<td>{e(x)}</td>' for x in row)+'</tr>' for row in o['compare_rows'])
    return (f'<section class="page-section wrap"><div class="section-heading"><h2>{e(o["flow_title"])}</h2></div>'
            f'<p class="flow-path">{e(o["flow"])}</p><p class="section-copy">{e(o["flow_note"])}</p>'
            f'<div class="pixel-card retention-card"><h2>{e(o["retention_title"])}</h2><p>{e(o["retention"])}</p></div>'
            f'<div class="section-heading"><h2>{e(o["compare_title"])}</h2></div>'
            f'<div class="comparison-scroll"><table class="comparison-table"><thead><tr>{headings}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="guide-link-row" id="full-guide"><a href="{e(article_href)}">{e(fit["long_label"])} ↗</a><span>{e(fit["long_note"])}</span></p></section>')


def native_release() -> dict:
    config=json.loads((HERE / "release.json").read_text(encoding="utf-8"))["native"]
    tag,url=config.get("stable_tag"),config.get("linux_install_url")
    if bool(tag)!=bool(url):raise ValueError("native stable tag and installer URL must be set together")
    if tag and (not re.fullmatch(r"v\d+\.\d+\.\d+",tag) or url != f"https://github.com/cat9999aaa/qiming-skill/releases/download/{tag}/install.sh"):
        raise ValueError("native installer must use the exact verified stable tag")
    source=config["source_url"]
    match=re.fullmatch(r"https://github.com/cat9999aaa/qiming-skill/tree/([a-f0-9]{40})/native",source)
    if not match:raise ValueError("native source preview must link an exact public commit")
    return dict(config, source_commit=match.group(1), published=bool(tag))


def native_install_command(config: dict) -> str:
    if config["published"]:
        return f'curl -fsSL {config["linux_install_url"]} | QIMING_RELEASE_TAG={config["stable_tag"]} sh\nexport PATH="$HOME/.local/bin:$PATH"'
    return f'git clone https://github.com/cat9999aaa/qiming-skill.git\ncd qiming-skill\ngit checkout --detach {config["source_commit"]}\nnative/scripts/build.sh\nexport PATH="$PWD/native/build:$PATH"'


def native_platforms(config: dict, d: dict, t: dict) -> str:
    labels=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    def command(value):
        return f'<div class="install__command"><code class="install__code">{e(value)}</code>{copy_button(value,labels)}</div>'
    install=native_install_command(config)
    linux_value,path=(install.split("\n",1) if config["published"] else (install,""))
    optional=f'<p>{e(d["pathOptional"])}</p>{command(path)}' if path else ""
    linux=f'<details class="platform-install" open><summary>{e(d["linuxLabel"])}</summary><p>{e(d["linuxAvailable"] if config["published"] else d["linuxPreview"])}</p>{command(linux_value)}{optional}</details>'
    unsupported="".join(f'<details class="platform-install"><summary>{e(d[key+"Label"])}</summary><p>{e(d[key+"Unavailable"])}</p></details>' for key in ("mac","windows"))
    mobile=f'<details class="platform-install"><summary>{e(d["mobileLabel"])}</summary><p>{e(d["mobileAvailable"] if config["published"] else d["mobilePreview"])}</p>{command(linux_value)}</details>'
    return f'<div class="platform-options">{linux}{unsupported}{mobile}</div>'


def home_data(locale: str) -> dict:
    return json.loads((HERE / "home_dual.json").read_text(encoding="utf-8"))[locale]


def community(locale: str, *, details: bool = False) -> str:
    d = home_data(locale)
    prompt = (f'<p>{e(d["participate"])}</p>' if details else "")
    return (f'<aside class="community">{prompt}<a href="{PROJECT}">★ GitHub · {e(d["star"])}</a>'
            f'<a href="{PROJECT}/issues/new">{e(d["share"])} ↗</a>'
            f'<a href="{AUTHOR_X}">@dashen_wang · {e(d["follow"])}</a></aside>')


def channels(d: dict) -> str:
    meta = json.loads((HERE / "release.json").read_bytes())
    return d["channels"].format(base=meta["development"]["version"], trial=meta["policy_candidate"]["version"])


def home_header(locale: str) -> str:
    d = home_data(locale)
    langs = "".join(f'<a href="{route(code)}" lang="{code}" hreflang="{code}"{(" aria-current=" + chr(34) + "page" + chr(34)) if code == locale else ""}>{e(label)}</a>' for code,label in LANG_LABELS.items())
    return f'<header class="rd-top" id="top"><a href="{PROJECT}">★ GitHub</a><a href="{AUTHOR_X}" aria-label="X @dashen_wang">X</a><a href="{route(locale,"updates")}">{e(d["updates"])}</a><a href="{route(locale,"start")}">{e(d["docs"])}</a><nav class="rd-langs" aria-label="Languages">{langs}</nav></header>'


def home_footer(locale: str, p: dict) -> str:
    d = home_data(locale)
    evidence = json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))["locales"][locale]
    links = " · ".join(f'<a href="{route(locale,page)}">{e(p["labels"][page])}</a>' for page in ("how","domains","cases","articles","prompts","feedback","story","faq"))
    return (f'<footer class="rd-foot"><nav>{links}</nav><p>{e(d["footer"])} <a href="https://dashen.wang/">AI 最严厉的父亲</a> · <a href="https://x.com/dashen_wang">@dashen_wang</a> · © 2026–2027 王大神 · <a href="https://github.com/cat9999aaa/qiming-skill/blob/main/LICENSE">MIT</a> · <a href="https://blood-lang.org/">Blood</a> / <a href="/assets/blood-license.txt">Anomaly MIT notice</a></p><p>{e(evidence["policy"])} <a href="https://github.com/the-shop/mitnc">MITNC</a></p></footer>')


def field_report(locale: str, d: dict, data: dict) -> str:
    statuses={"observation":"fieldObservation","verified":"fieldVerified","preview":"fieldPreview"}
    rows, previews = [], []
    for row in data.get("field_reports",[]):
        state=statuses[row["status"]]
        target = previews if row["status"] == "preview" else rows
        target.append(f'<article class="rd-field-row" id="{e(row["id"])}"><div><span class="rd-field-state {e(row["status"])}">{e(d[state])}</span><h3>{e(row["title"][locale])}</h3><strong class="rd-field-number">{e(row["metric"])}</strong></div><div><strong>{e(row["result"][locale])}</strong><p>{e(row["condition"][locale])}</p></div></article>')
    stamp=data["field_report_updated_at"]
    shown=stamp.replace("T"," ")[:16]
    return (f'<section class="band rd-field" id="field-reports"><div class="band__rail"><h2>{e(d["fieldTitle"])}</h2><p class="band__lead">{e(d["fieldLead"])}</p><a href="/field-report.json">JSON ↗</a></div><div class="band__body"><p class="rd-field-time"><span>{e(d["fieldUpdated"])}</span> <time datetime="{e(stamp)}">{e(shown)}</time></p>{"".join(rows)}<p class="rd-caption">{e(d["fieldProvenance"])}</p>'
            f'<details class="lab" id="refinement"><summary>{e(d["lab"])}</summary>'
            f'<p>{e(channels(d))}</p><a id="task-policy" href="{route(locale,"start")}#task-policy">{e(d["loopTitle"])} ↗</a>{"".join(previews)}</details>{community(locale)}</div></section>')


def home(locale: str, t: dict, p: dict, fit: dict, article_href: str) -> str:
    d = home_data(locale)
    data = json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))
    assert len({row["id"] for row in data["records"] + data["verification"] + data.get("field_reports",[])}) == len(data["records"] + data["verification"] + data.get("field_reports",[]))
    release=native_release()
    command = "qiming init --root . --dry-run"
    d=dict(d, terminal=d["qimingCli"], nativeInstall=d["platformInstall"])
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    status=d["stableVersion"] if release["published"] else d["previewVersion"]
    lead = e(d["lead"]).replace("&lt;q&gt;",'<span class="rd-highlight">').replace("&lt;/q&gt;","</span>").replace("&lt;r&gt;",'<span class="rd-highlight violet">').replace("&lt;/r&gt;","</span>")
    drop = '<svg viewBox="0 0 24 32" aria-hidden="true"><path d="M12 0C8 7 0 15 0 21a12 11 0 0 0 24 0C24 15 16 7 12 0Z"/></svg>'
    button_labels = dict(t, prompt_copy=d["copy"], prompt_copied=d["copied"])
    tabs, bodies = [], []
    for key, value in (("nativeInstall", None), ("terminal", command), ("reforgeCli", AUDIT_EXAMPLE),
                       ("agent", d["agentPrompt"])):
        active = key == "nativeInstall"
        tabs.append(f'<button type="button" class="install__tab" id="tab-{key}" data-install-tab="{key}" '
                    f'role="tab" aria-selected="{str(active).lower()}" tabindex="{0 if active else -1}" '
                    f'aria-controls="panel-{key}">{e(d[key])}</button>')
        body = (native_platforms(release, d, t) if value is None else
                f'<div class="install__command"><code class="install__code">{e(value)}</code>'
                f'{copy_button(value, button_labels)}</div>')
        bodies.append(f'<div class="install__panel" data-install-panel="{key}" id="panel-{key}" '
                      f'role="tabpanel" aria-labelledby="tab-{key}" tabindex="0"'
                      f'{"" if active else " hidden"}>{body}</div>')
    install_tabs, panels = "".join(tabs), "".join(bodies)
    rows = []
    for number, row in enumerate(data["records"], 1):
        evidence_name = e(f'{d[row["label"]]} · {number} · {row["unit"]}')
        before,after = row["before"],row["after"]
        if before<=0 or after<0: raise ValueError("invalid measurement")
        ratio=after/before
        precision=row.get("precision",6 if row["unit"]=="ms" else 0)
        delta=f"{before/after:.1f}×" if row.get("display")=="speedup" and after>0 else f"{(ratio-1)*100:+.1f}%"
        condition=row.get("condition",{}).get(locale,"")
        more=f'<small class="rd-row-note">{e(condition)}</small>' if condition else ""
        source=row.get("source")
        if source and not str(source).startswith("https://"): raise ValueError("measurement evidence must be HTTPS")
        evidence_links=[]
        if source:evidence_links.append(f'<a href="{e(source)}" aria-label="code · {evidence_name}">code ↗</a>')
        for key,label in (("raw_file","raw JSON"),("reproduction_script","script")):
            file=row.get(key)
            if file:
                if not str(file).startswith("site/evidence/") or not (HERE.parent/file).is_file() or ".." in Path(file).parts:raise ValueError("invalid measurement evidence path")
                evidence_links.append(f'<a href="https://github.com/cat9999aaa/qiming-skill/blob/main/{e(file)}" aria-label="{label} · {evidence_name}">{label} ↗</a>')
        citation=f'<small class="rd-row-source">{" · ".join(evidence_links)}</small>' if evidence_links else ""
        rows.append(f'<div class="rd-bench-row"><span>{e(d[row["label"]])}</span><div class="rd-meter" aria-label="{e(d["before"])}"><i style="--bar:{min(ratio,1)*100:.3f}%"></i></div><span class="rd-delta">{e(delta)}</span><span class="rd-values">{before:.{precision}f} → {after:.{precision}f} {e(row["unit"])}</span>{more}{citation}</div>')
    observations="".join(f'<p class="rd-caption">{e(row["note"][locale])}</p>' for row in data.get("prior_observations", []))
    verification = []
    for row in data.get("verification", []):
        if not all(key in row for key in ("title","result","condition")):continue
        source=row.get("source")
        if source and not str(source).startswith("https://"): raise ValueError("verification evidence must be HTTPS")
        citation=f'<a href="{e(source)}" aria-label="{e(d["evidenceLink"])} · {e(row["title"][locale])}">↗</a>' if source else f'<small>{e(d["preview"])}</small>'
        verification.append(f'<div class="rd-verify-row"><span>{e(row["title"][locale])}</span><p><strong>{e(row["result"][locale])}</strong><small>{e(row["condition"][locale])}</small></p>{citation}</div>')
    verified_rows="".join(verification)
    bounties = []
    for row in data.get("bounties", []):
        if not str(row.get("source", "")).startswith("https://"):
            raise ValueError("bounty evidence must be a public HTTPS source")
        bounties.append(f'<div class="rd-bench-row"><span>{e(row["title"][locale])}</span><span>{e(row["outcome"][locale])}</span><span>{e(row["amount"])}</span><a href="{e(row["source"])}" aria-label="{e(d["evidenceLink"])} · {e(row["title"][locale])}">↗</a></div>')
    bounty_rows = "".join(bounties) if bounties else f'<p class="rd-caption">{e(d["bountyNone"])}</p>'
    controls = "".join(f'<button type="button" data-action="{key}">{e(d[key])}</button>' for key in ("play","pause","replay","next"))
    def demo(kind):
        safe_labels = json.dumps({key:d[key] for key in ("done","dedup","bytes","retry","recommend","verify")},ensure_ascii=False)
        return (f'<section class="band" id="{kind}"><div class="band__rail"><h2>{e(d["qTitle" if kind=="qiming" else "rTitle"])}</h2><p class="band__lead">{e(d["qLead" if kind=="qiming" else "rLead"])}</p></div><div class="band__body rd-demo" data-demo="{kind}" data-labels="{e(safe_labels)}"><div class="rd-demo-controls">{controls}</div><div class="rd-signal" data-track aria-hidden="true"></div><div class="rd-demo-view"><div class="rd-terminal"><b>{e(d["input"])}</b><pre data-input></pre></div><div class="rd-terminal"><b>{e(d["output"])}</b><pre data-output></pre></div></div><p class="rd-live" data-status aria-live="polite"></p></div></section>')
    return (f'<section class="rd-hero"><h1><span class="rd-word">{drop}{e(d["q"])}</span><span class="plus">+</span><span class="rd-word violet">{drop}{e(d["r"])}</span></h1><p class="rd-lead">{lead}</p><p class="rd-note"><span style="color:var(--accent)">{e(status)} · {e(version)}</span> · {e(d["note"] if not release["published"] else d["installNote"])}</p><div class="install"><div class="install__bar"><div class="install__tabs" role="tablist" aria-label="{e(d["platformInstall"])}">{install_tabs}</div></div>{panels}</div><div class="rd-links"><a href="https://github.com/cat9999aaa/qiming-skill">★ GitHub ↗</a><a href="{route(locale,"feedback")}">{e(d["share"])} ↗</a><a href="{route(locale,"start")}">{e(d["start"])} ↗</a><a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a><a href="#field-reports">{e(d["fieldTitle"])} ↓</a><a href="#battle-records">{e(d["bench"])} ↓</a></div></section>'+field_report(locale,d,data)+
      f'<section class="band" id="battle-records"><div class="band__rail"><h2>{e(d["bench"])}</h2><p class="band__lead">{e(d["benchLead"])}</p><a href="https://github.com/cat9999aaa/qiming-skill/blob/main/site/battle_records.json">{e(d["bench"])} JSON ↗</a></div><div class="band__body"><div class="rd-bench-head"><span>{e(d["bench"])}</span><span>{e(d["before"])}</span><span>Δ</span><span>raw</span></div>{"".join(rows)}<p class="rd-caption">{e(d["scope"].replace("2027-01-02",data["updated"]))}</p>{observations}</div></section>'+f'<section class="band" id="verification"><div class="band__rail"><h2>{e(d["verifyTitle"])}</h2><p class="band__lead">{e(d["verifyLead"])}</p></div><div class="band__body">{verified_rows}</div></section>'+demo("qiming")+demo("reforge")+f'<section class="band" id="bounties"><div class="band__rail"><h2>{e(d["bounties"])}</h2><p class="band__lead">{e(d["bountyNote"])}</p></div><div class="band__body">{bounty_rows}</div></section>')


def start(locale: str, t: dict, p: dict, repo_url: str | None) -> str:
    d=home_data(locale);release=native_release()
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    title=d["platformInstall"]
    note=d["installNote"] if release["published"] else d["buildNote"]
    labels = dict(t, prompt_copy=d["copy"], prompt_copied=d["copied"])
    def command_panel(heading, commands, hint):
        blocks="".join(f'<div class="install__command"><code class="install__code">{e(command)}</code>{copy_button(command,labels)}</div>' for command in commands)
        return f'<section class="band"><div class="band__rail"><h2>{e(heading)}</h2><p class="band__lead">{e(hint)}</p></div><div class="band__body install">{blocks}</div></section>'
    return (f'<section class="rd-doc-content"><div class="rd-doc-version"><strong>{e(d["stableVersion"] if release["published"] else d["previewVersion"])} · {e(version)}</strong> · <a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a></div>'
        +f'<section class="band"><div class="band__rail"><h2>{e(title)}</h2><p class="band__lead">{e(note)}</p></div><div class="band__body install">{native_platforms(release,d,t)}</div></section>'
        +command_panel(d["initTitle"],["qiming init --root . --dry-run","qiming init --root ."],d["initNote"])
        +command_panel(d["reforgeTitle"],[AUDIT_EXAMPLE],d["reforgeNote"])
        +command_panel(d["inspectWorkspace"],['printf \'%s\\n\' \'{"protocol":"qiming.tool/1","request_id":"inspect","op":"inspect","args":{"start_dir":"."}}\' | qiming --stdin'],d["inspectWorkspaceHint"])
        +command_panel(d["helpTitle"],["qiming --version", "qiming version", f"qiming --lang {locale} --help"],d["versionHint"])
        +f'<p class="rd-note">{e(d["offline"])}</p>'
        +f'<details class="lab" id="task-policy"><summary>{e(d["lab"])}</summary><p>{e(channels(d))}</p>'
        +command_panel(d["loopTitle"],["qiming reforge loop demo","qiming reforge loop"],d["loopNote"])
        +"</details>" + community(locale, details=True)
        +f'<p class="rd-note"><a href="https://github.com/cat9999aaa/qiming-skill/releases">GitHub Releases ↗</a></p></section>')


def how(locale: str, t: dict, fit: dict, article_href: str) -> str:
    steps = "".join(f'<article class="pixel-card step-card"><span class="pixel-index">{e(item["number"])}</span>'
                    f'<h2>{e(item["title"])}</h2><p>{e(item["body"])}</p></article>' for item in t["methods"])
    chips = "".join(f'<span>{e(item)}</span>' for item in t["member_chips"])
    return (f'<section class="page-section wrap"><div class="steps-grid">{steps}</div>'
            f'<div class="member-panel"><div class="member-icon">Q+</div><div><span class="eyebrow">{e(t["member_label"])}</span>'
            f'<h2>{e(t["member_title"])}</h2><p>{e(t["member_body"])}</p><div class="chips">{chips}</div></div></div></section>'
            f'{before_after(locale)}{working_details(locale, article_href, fit)}')


def articles_index(locale: str, items: list[dict]) -> str:
    cards = []
    for index, item in enumerate(items, 1):
        available_locale = locale if locale in item["source"] else item["default_locale"]
        href = article_route(available_locale, item["slug"])
        cards.append(f'<article class="pixel-card article-card"><div class="case-top">'
                     f'<span class="article-number">{index:02d} / {len(items):02d}</span>'
                     f'<time datetime="{e(item["published"])}">{e(item["published"])}</time>'
                     f'<span>{e(item["availability"][locale])}</span></div>'
                     f'<h2>{e(item["title"][locale])}</h2><p>{e(item["summary"][locale])}</p>'
                     f'<a href="{e(href)}" hreflang="{available_locale}">{e(item["read_label"][locale])} ↗</a></article>')
    layout = "article-list single" if len(items) == 1 else "article-list"
    return f'<section class="page-section wrap"><div class="{layout}">{"".join(cards)}</div></section>'


def domains(t: dict) -> str:
    cards = "".join(f'<article class="pixel-card domain-card"><span class="eyebrow">{e(item["category"])}</span>'
                    f'<h2>{e(item["title"])}</h2><div class="quote"><b>{e(t["example_prompt"])}</b><p>{e(item["prompt"])}</p></div>'
                    f'<div class="result"><b>{e(t["example_result"])}</b><p>{e(item["result"])}</p></div>'
                    f'{copy_button(item["prompt"], t)}</article>' for item in t["examples"])
    return f'<section class="page-section wrap"><div class="domain-grid">{cards}</div></section>'


def cases(t: dict, p: dict) -> str:
    cards = []
    for i, item in enumerate([*t["real_cases"], p["self_case"]]):
        facts = "".join(f'<div class="case-fact"><b>{e(t["real_field_labels"][j]) if j < len(t["real_field_labels"]) else ""}</b>'
                        f'<p>{e(fact)}</p></div>' for j, fact in enumerate(item["facts"]))
        case_id = ' id="real-case-self"' if i == 2 else ""
        cards.append(f'<article class="pixel-card case-card"{case_id}><div class="case-top"><span>{e(item["category"])}</span>'
                     f'<span>{e(item["status"])}</span></div><h2>{e(item["title"])}</h2>{facts}'
                     f'<div class="prompt-box"><b>{e(t["real_prompt_label"])}</b><p>{e(item["prompt"])}</p>'
                     f'{copy_button(item["prompt"], t)}</div></article>')
    return f'<section class="page-section wrap"><div class="cases-grid">{"".join(cards)}</div></section>'


def prompts(t: dict) -> str:
    rows = "".join(f'<article class="prompt-row"><div><span class="pixel-index">0{i}</span><h2>{e(item["title"])}</h2></div>'
                   f'<p>{e(item["body"])}</p>{copy_button(item["body"], t)}</article>'
                   for i, item in enumerate(t["prompts"], 1))
    return f'<section class="page-section wrap"><div class="prompt-list">{rows}</div></section>'


def feedback(p: dict) -> str:
    f = p["feedback"]
    reports = [p[key] for key in ("legacy_feedback", "followup_feedback") if p.get(key)]
    report = "".join(f'<section class="page-section wrap"><article class="pixel-card feedback-card">'
                     f'<h2>{e(item["credit"])}</h2><p>{e(item["body"])}</p></article></section>' for item in reports)
    cards = "".join(f'<article class="pixel-card feedback-card"><span class="pixel-index">0{i}</span>'
                    f'<h2>{e(f[key + "_title"])}</h2><p>{e(f[key])}</p></article>'
                    for i, key in enumerate(("worked", "friction", "boundary"), 1))
    return (f'<section class="page-section wrap"><div class="source-banner"><span class="eyebrow">{e(p["evidence"])}</span>'
            f'<p>{e(f["credit"])}</p></div><div class="steps-grid">{cards}</div></section>' + report)


def story(t: dict) -> str:
    paragraphs = "".join(f'<p>{e(item)}</p>' for item in t["story_paragraphs"])
    return f'<section class="page-section wrap story-layout"><div class="story-mark" aria-hidden="true">Q<span>✦</span></div><div class="story-prose">{paragraphs}</div></section>'


def updates(t: dict, locale: str, notes: dict | None = None) -> str:
    d=home_data(locale);release=native_release()
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    rows = [f'<article class="update-row"><time datetime="2027-01-01">2027-01-01 UTC</time><div><h2>{e(d["stableVersion"] if release["published"] else d["previewVersion"])} · {e(version)}</h2><p>{e(d["installNote"] if release["published"] else d["buildNote"])}</p><p><a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a> · <a href="{route(locale)}#battle-records">{e(d["bench"])} ↗</a></p></div></article>']
    if notes:
        rows.append(notes_entry(notes, d, locale))
    rows.extend([
        f'<details class="lab" id="refinement"><summary>{e(d["lab"])}</summary><p>{e(channels(d))}</p>'
        f'<a href="{route(locale,"start")}#task-policy">{e(d["loopTitle"])} ↗</a></details>',
        f'<article class="update-row"><time datetime="2027-01-01">2027-01-01 UTC</time><div><h2>v1.0.0</h2>'
        f'<p>{e(d["replaced"])}</p><a href="{PROJECT}/releases/tag/v1.0.0">GitHub · v1.0.0 ↗</a></div></article>',
        f'<h2>{e(d["oldHistory"])}</h2>',
    ])
    for item in t["changes"]:
        details = []
        for section in item.get("sections", []):
            prompt = (f'<div class="prompt-box"><p>{e(section["prompt"])}</p>{copy_button(section["prompt"], t)}</div>'
                      if section.get("prompt") else "")
            details.append(f'<section><h3>{e(section["title"])}</h3><p>{e(section["body"])}</p>{prompt}</section>')
        release = (f'<p class="release-link"><a href="{e(item["release_url"])}" rel="noopener noreferrer">{e(item["release_label"])}</a></p>'
                   if item.get("release_url") else "")
        rows.append(f'<article class="update-row"><time datetime="{e(item["date"].replace(".", "-"))}">{e(item["date"])}</time>'
                    f'<div><h2>{e(item["title"])}</h2><p>{e(item["body"])}</p>'
                    f'<div class="release-details">{"".join(details)}</div>{release}</div></article>')
    return f'<section class="rd-doc-content"><div class="updates-list">{"".join(rows)}</div></section>'


def faq(t: dict) -> str:
    cards = "".join(f'<article class="pixel-card faq-card"><h2>{e(item["question"])}</h2><p>{e(item["answer"])}</p></article>'
                    for item in t["faq_items"])
    return f'<section class="page-section wrap"><div class="faq-grid">{cards}</div></section>'


def more(locale: str, p: dict) -> str:
    cards = "".join(link_card(locale, key, p, i) for i, key in enumerate(MORE_NAV, 1))
    return f'<section class="page-section wrap"><div class="card-grid">{cards}</div></section>'


def page_body(locale: str, page: str, t: dict, p: dict, fit: dict, repo_url: str | None,
              articles: list[dict], notes: dict | None = None) -> str:
    featured_href = article_route(articles[0]["default_locale"], articles[0]["slug"])
    if page == "home":
        return home(locale, t, p, fit, featured_href)
    intro_class = "rd-doc-intro" if page in {"start","updates"} else "page-hero wrap article-index-hero" if page == "articles" else "page-hero wrap"
    intro = (f'<section class="{intro_class}"><span class="eyebrow">QIMING / {e(page.upper())}</span>'
             f'<h1>{e(p["labels"][page])}</h1><p>{e(p["lead"][page])}</p></section>')
    contents = {"start": lambda: start(locale, t, p, repo_url), "how": lambda: how(locale, t, fit, featured_href),
                "domains": lambda: domains(t), "cases": lambda: cases(t, p), "prompts": lambda: prompts(t),
                "feedback": lambda: feedback(p) + community(locale, details=True), "story": lambda: story(t), "updates": lambda: updates(t, locale, notes),
                "faq": lambda: faq(t), "more": lambda: more(locale, p),
                "articles": lambda: articles_index(locale, articles)}
    return intro + contents[page]()


def render(locale: str, t: dict, repo_url: str | None, site_url: str, page: str = "home", p: dict | None = None,
           fit: dict | None = None, articles: list[dict] | None = None, article: dict | None = None,
           notes: dict | None = None) -> str:
    validate_site_url(site_url)
    repo_slug(repo_url)
    if page not in PAGES:
        raise ValueError("unsupported page")
    if p is None:
        p = json.loads((HERE / "page_content.json").read_text(encoding="utf-8"))[locale]
    if fit is None:
        fit = json.loads((HERE / "fit_content.json").read_text(encoding="utf-8"))[locale]
    if articles is None:
        articles = article_catalog()
    if article is not None and locale not in article["source"]:
        raise ValueError("article translation is not available")
    canonical = site_url + (article_route(locale, article["slug"]) if article else route(locale, page))
    d=home_data(locale)
    brand = d["brand"]
    title = (f'{article["title"][locale]} | {brand}' if article else
             d["seoTitle"] if page == "home" else f'{p["labels"][page]} | {brand}')
    description = article["summary"][locale] if article else d["seoDescription"] if page == "home" else p["summary"][page]
    share_image=site_url+f"/assets/share-{locale}.png"
    alternates = (article["source"] if article else LOCALES)
    alternate = "".join(f'<link rel="alternate" hreflang="{code}" href="{e(site_url + (article_route(code, article["slug"]) if article else route(code, page)))}">' for code in alternates)
    alternate += (f'<link rel="alternate" hreflang="x-default" href="{e(site_url + article_route(article["default_locale"], article["slug"]))}">'
                  if article else f'<link rel="alternate" hreflang="x-default" href="{e(site_url + route("zh-CN", page))}">')
    graph = [
        {"@type": "WebPage", "@id": canonical + "#webpage", "url": canonical, "name": title,
         "description": description, "inLanguage": locale, "isPartOf": {"@id": site_url + "/#website"}, "primaryImageOfPage": {"@type":"ImageObject","url":share_image,"width":1200,"height":630}},
        {"@type": "WebSite", "@id": site_url + "/#website", "url": site_url + "/", "name": "Qiming × Reforge", "alternateName": ["启明 × 炼峰", "啟明 × 煉峰", "啓明 × 煉峰"], "inLanguage": list(LOCALES)},
    ]
    if repo_url:
        graph.append({"@type": "SoftwareSourceCode", "@id": site_url + "/#source", "name": "Qiming × Reforge",
                      "description": d["seoDescription"], "url": site_url + "/", "codeRepository": repo_url,
                      "license": repo_url + "/blob/main/LICENSE", "programmingLanguage": ["Blood", "Markdown"],
                      "isAccessibleForFree": True})
        rel=native_release()
        app={"@type":"SoftwareApplication","@id":site_url+"/#application","name":"Qiming × Reforge","description":d["seoDescription"],"url":site_url+"/","applicationCategory":"DeveloperApplication","operatingSystem":"Linux x86_64 / glibc","softwareVersion":rel["stable_tag"] if rel["published"] else rel["preview_version"],"isAccessibleForFree":True,"license":repo_url+"/blob/main/LICENSE","image":share_image,"sameAs":repo_url}
        if rel["published"]:
            app["downloadUrl"] = rel["linux_install_url"]
            app["offers"] = {"@type": "Offer", "price": 0, "priceCurrency": "USD"}
        app["author"] = {"@id": site_url + "/#author"}
        graph.append(app)
        graph[0]["about"] = {"@id": site_url + "/#application"}
    author = {"@type": "Person", "@id": site_url + "/#author", "name": "王大神",
              "sameAs": [AUTHOR_X, PROJECT.rsplit("/", 1)[0]]}
    graph.append(author)
    if article:
        graph.append({"@type": "TechArticle", "headline": article["title"][locale],
                      "datePublished": article["published"], "author": {"@id": author["@id"]},
                      "inLanguage": locale, "mainEntityOfPage": canonical})
    elif page == "faq":
        graph[0]["@type"] = "FAQPage"
        graph[0]["mainEntity"] = [{"@type": "Question", "name": item["question"],
                                   "acceptedAnswer": {"@type": "Answer", "text": item["answer"]}}
                                  for item in t["faq_items"]]
    elif page == "start":
        graph.append({"@type": "HowTo", "name": title, "inLanguage": locale,
                      "step": [{"@type": "HowToStep", "name": d[name], "text": text}
                               for name, text in (("platformInstall", native_install_command(native_release())),
                                                  ("initTitle", "qiming init --root . --dry-run"),
                                                  ("reforgeTitle", AUDIT_EXAMPLE))]})
    elif page in {"cases", "articles"}:
        graph[0]["@type"] = "CollectionPage"
        if page == "cases":
            graph[0]["hasPart"] = [{"@type": "TechArticle", "headline": item["title"],
                                     "inLanguage": locale, "author": {"@id": author["@id"]}}
                                    for item in [*t["real_cases"], p["self_case"]]]
    if page != "home":
        crumbs = [
            {"@type": "ListItem", "position": 1, "name": p["labels"]["home"], "item": site_url + route(locale)},
            {"@type": "ListItem", "position": 2, "name": p["labels"][page], "item": site_url + route(locale, page)}]
        if article:
            crumbs.append({"@type": "ListItem", "position": 3, "name": article["title"][locale], "item": canonical})
        else:
            crumbs[-1]["item"] = canonical
        graph.append({"@type": "BreadcrumbList", "itemListElement": crumbs})
    structured = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("<", "\\u003c")
    return f'''<!doctype html>
<html lang="{locale}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="{'#0b0909' if page in ('home','start','updates') else '#10131b'}">
  <meta name="description" content="{e(description)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{e(canonical)}">
  {alternate}
  <meta property="og:type" content="{'article' if article else 'website'}">
  <meta property="og:site_name" content="Qiming × Reforge">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(canonical)}">
  <meta property="og:locale" content="{OG_LOCALES[locale]}">
{"".join(f'<meta property="og:locale:alternate" content="{OG_LOCALES[code]}">' for code in alternates if code!=locale)}
  <meta property="og:image" content="{e(share_image)}">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{e(d['shareAlt'])}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{e(title)}">
  <meta name="twitter:description" content="{e(description)}">
  <meta name="twitter:image" content="{e(share_image)}">
  <meta name="twitter:image:alt" content="{e(d['shareAlt'])}">
  <title>{e(title)}</title>
  <link rel="icon" href="/assets/favicon.ico" sizes="any">
  <link rel="icon" href="/assets/dual-mark.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{asset_url('style.css')}">
{f'<link rel="stylesheet" href="{asset_url("blood-adapted.css")}">' if page in {"home","start","updates"} and not article else ""}<script type="application/ld+json">{structured}</script>
  <script src="{asset_url('app.js')}" defer></script>
</head>
<body{' class="article-page"' if article else ' class="rd-page"' if page in {"home","start","updates"} else ''}>
  <a class="skip-link" href="#main">{e(t['skip'])}</a>
  {home_header(locale) if page in {"home","start","updates"} and not article else header(locale, page, p)}
  <main id="main">{longform_article(article, locale, p['labels'], articles) if article else page_body(locale, page, t, p, fit, repo_url, articles, notes)}</main>
  {home_footer(locale,p) if page in {"home","start","updates"} and not article else footer(locale, p, t)}
</body>
</html>
'''


def sitemap(site_url: str, articles: list[dict] | None = None) -> str:
    if articles is None:
        articles = article_catalog()
    entries = []
    for page in PAGES:
        alternates = "".join(f'    <xhtml:link rel="alternate" hreflang="{code}" href="{xml_escape(site_url + route(code, page))}"/>\n' for code in LOCALES)
        alternates += f'    <xhtml:link rel="alternate" hreflang="x-default" href="{xml_escape(site_url + route("zh-CN", page))}"/>\n'
        for locale in LOCALES:
            entries.append(f'  <url>\n    <loc>{xml_escape(site_url + route(locale, page))}</loc>\n{alternates}  </url>\n')
    for item in articles:
        available = item["source"]
        article_alternates = "".join(f'    <xhtml:link rel="alternate" hreflang="{code}" href="{xml_escape(site_url + article_route(code, item["slug"]))}"/>\n' for code in available)
        article_alternates += f'    <xhtml:link rel="alternate" hreflang="x-default" href="{xml_escape(site_url + article_route(item["default_locale"], item["slug"]))}"/>\n'
        for locale in available:
            entries.append(f'  <url>\n    <loc>{xml_escape(site_url + article_route(locale, item["slug"]))}</loc>\n{article_alternates}  </url>\n')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(entries) + '</urlset>\n')


def build(out: Path, repo_url: str | None, site_url: str, release_notes: Path | None = None) -> None:
    notes = load_notes(release_notes) if release_notes else None
    repo_slug(repo_url)
    validate_site_url(site_url)
    content = json.loads((HERE / "content.json").read_text(encoding="utf-8"))
    pages = json.loads((HERE / "page_content.json").read_text(encoding="utf-8"))
    fits = json.loads((HERE / "fit_content.json").read_text(encoding="utf-8"))
    articles = article_catalog()
    if set(content) != set(LOCALES) or set(pages) != set(LOCALES) or set(fits) != set(LOCALES):
        raise ValueError("site content must contain exactly four supported locales")
    for locale in LOCALES:
        for page in PAGES:
            target = out / route(locale, page).lstrip("/")
            target.mkdir(parents=True, exist_ok=True)
            (target / "index.html").write_text(render(locale, content[locale], repo_url, site_url, page, pages[locale], fits[locale], articles, notes=notes), encoding="utf-8")
        for item in articles:
            if locale not in item["source"]:
                continue
            target = out / article_route(locale, item["slug"]).lstrip("/")
            target.mkdir(parents=True, exist_ok=True)
            (target / "index.html").write_text(render(locale, content[locale], repo_url, site_url, "articles", pages[locale], fits[locale], articles, item), encoding="utf-8")
    assets = out / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "logo.svg", "favicon.ico", "dual-drops.svg", "dual-mark.svg", "blood-adapted.css", "blood-license.txt", *(f"share-{locale}.png" for locale in LOCALES)):
        shutil.copyfile(HERE / "assets" / name, assets / name)
    config = json.loads((HERE / "release.json").read_bytes())
    (out / "release.json").write_text(json.dumps({"repo_url": repo_url, "site_url": site_url, "published": bool(repo_url), "native": native_release(), "development": config["development"], "policy_candidate": config["policy_candidate"], "version_scope": "legacy_skill", **{key: value for key, value in json.loads((HERE.parent / "skills/qiming/assets/contracts/version.json").read_text(encoding="utf-8")).items() if key in {"version", "release", "release_channel"}}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report=json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))
    (out/"field-report.json").write_text(json.dumps({"updated_at":report["field_report_updated_at"],"reports":report["field_reports"]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    native = native_release()
    d = home_data("en")
    track = f'Public installer {native["stable_tag"]} for Linux x86_64, glibc {native["linux_glibc_min"]}+.' if native["published"] else d["buildNote"]
    llms = ["# Qiming × Reforge", "", "> MIT-licensed local CLI written in Blood for AI coding agents.",
            "", track, channels(d), "", "Review project rules and audit repeated requests locally. "
            "A recommendation does not grant access, run a model or verify a business outcome.", "", "## Official pages"]
    for lang in LOCALES:
        llms.extend(f"- [{lang} {page}]({site_url+route(lang,page)})" for page in ("home","start","updates","how","faq","articles","cases","feedback"))
    llms.extend(["", "## Evidence", f"- [Field reports and limits]({site_url}/field-report.json)",
                 f"- [Measurements]({site_url}/en/#battle-records)", f"- [Author updates]({AUTHOR_X})"])
    if repo_url:
        llms.extend([f"- [Source]({repo_url})", f"- [Releases]({repo_url}/releases)"])
    llms.append(f"- [Detailed guide]({site_url}/llms-full.txt)")
    (out / "llms.txt").write_text("\n".join(llms)+"\n", encoding="utf-8")
    full = llms + ["", "## Getting started", d["versionHint"], "~~~sh", native_install_command(native),
                   "qiming --version", "qiming init --root . --dry-run", AUDIT_EXAMPLE, "~~~",
                   d["reforgeNote"], d["offline"], "", "## Measurements and limits"]
    full.extend(f'- {d[r["label"]]}: {r["before"]} → {r["after"]} {r["unit"]}. {r["condition"]["en"]}'
                for r in report["records"])
    full.extend(["", "## FAQ"])
    full.extend(f'### {r["question"]}\n{r["answer"]}\n' for r in content["en"]["faq_items"])
    for item in articles:
        if "en" in item["source"]:
            full.append((HERE/"articles"/item["source"]["en"]).read_text(encoding="utf-8"))
    (out / "llms-full.txt").write_text("\n".join(full)+"\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n", encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(site_url, articles), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "dist")
    parser.add_argument("--repo-url")
    parser.add_argument("--site-url")
    parser.add_argument("--release-notes", type=Path, help="Render four-language GitHub notes without changing the verified installer")
    args = parser.parse_args()
    release = json.loads((HERE / "release.json").read_text(encoding="utf-8"))
    build(args.out, args.repo_url or release["repo_url"], args.site_url or release["site_url"], args.release_notes)


if __name__ == "__main__":
    main()
