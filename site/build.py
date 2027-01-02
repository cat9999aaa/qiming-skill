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
    series_links = []
    for index, other in enumerate(articles, 1):
        current = ' aria-current="page"' if other["slug"] == item["slug"] else ""
        series_links.append(
            f'<a href="{article_route(other["default_locale"], other["slug"])}"{current}>'
            f'<span>{index:02d}</span><strong>{e(other["title"]["zh-CN"])}</strong><span aria-hidden="true">↗</span></a>'
        )
    series = "".join(series_links)
    return (f'<section class="page-section wrap longform"><div class="article-heading">'
            f'<a href="{route(locale, "articles")}">← {e(labels["articles"])}</a>'
            f'<time datetime="{e(item["published"])}">{e(item["published"])}</time></div>'
            f'<header class="article-lead"><span class="eyebrow">QIMING / FIELD NOTES</span>'
            f'<h1 class="guide-title">{e(title)}</h1>'
            f'<p class="article-summary">{e(item["summary"][locale])}</p></header><div class="guide-layout">'
            f'<details class="guide-toc" open><summary>阅读目录 <span>{len(headings)} 节</span></summary>'
            f'<nav class="toc-links" aria-label="文章目录">{toc}</nav></details>'
            f'<article class="guide-prose">{"".join(sections)}</article></div>'
            f'<nav class="article-series" aria-label="系列文章"><h2>系列文章</h2>'
            f'<p>按主题继续读。每篇都标出管理动作与实际验证的边界。</p>'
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
            f'<nav aria-label="Footer">{links}</nav></div><div class="wrap footer-bottom">'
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
    if tag and (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*",tag) or url != f"https://github.com/cat9999aaa/qiming-skill/releases/download/{tag}/install.sh"):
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


def home_header(locale: str, version: str | None = None) -> str:
    d = home_data(locale)
    langs = "".join(f'<a href="{version_route(code,version) if version else route(code)}" lang="{code}" hreflang="{code}"{(" aria-current=" + chr(34) + "page" + chr(34)) if code == locale else ""}>{e(label)}</a>' for code,label in LANG_LABELS.items())
    return f'<header class="rd-top" id="top"><a href="{route(locale,"updates")}">{e(d["updates"])}</a><a href="{route(locale,"start")}">{e(d["docs"])}</a><nav class="rd-langs" aria-label="Languages">{langs}</nav></header>'


def home_footer(locale: str, p: dict) -> str:
    d = home_data(locale)
    evidence = json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))["locales"][locale]
    links = " · ".join(f'<a href="{route(locale,page)}">{e(p["labels"][page])}</a>' for page in ("how","domains","cases","articles","prompts","feedback","story","faq"))
    return (f'<footer class="rd-foot"><nav>{links}</nav><p>{e(d["footer"])} <a href="https://dashen.wang/">AI 最严厉的父亲</a> · <a href="https://x.com/dashen_wang">@dashen_wang</a> · © 2026–2027 王大神 · <a href="https://github.com/cat9999aaa/qiming-skill/blob/main/LICENSE">MIT</a> · <a href="https://blood-lang.org/">Blood</a> / <a href="/assets/blood-license.txt">Anomaly MIT notice</a></p><p>{e(evidence["policy"])} <a href="https://github.com/the-shop/mitnc">MITNC</a></p></footer>')


def field_report(locale: str, d: dict, data: dict) -> str:
    statuses={"observation":"fieldObservation","verified":"fieldVerified","preview":"fieldPreview"}
    rows=[]
    for row in data.get("field_reports",[]):
        state=statuses[row["status"]]
        rows.append(f'<article class="rd-field-row"><div><span class="rd-field-state {e(row["status"])}">{e(d[state])}</span><h3>{e(row["title"][locale])}</h3><strong class="rd-field-number">{e(row["metric"])}</strong></div><div><strong>{e(row["result"][locale])}</strong><p>{e(row["condition"][locale])}</p></div></article>')
    stamp=data["field_report_updated_at"]
    shown=stamp.replace("T"," ")[:16]
    return (f'<section class="band rd-field" id="field-reports"><div class="band__rail"><h2>{e(d["fieldTitle"])}</h2><p class="band__lead">{e(d["fieldLead"])}</p><a href="/field-report.json">JSON ↗</a></div><div class="band__body"><p class="rd-field-time"><span>{e(d["fieldUpdated"])}</span> <time datetime="{e(stamp)}">{e(shown)}</time></p>{"".join(rows)}<p class="rd-caption">{e(d["fieldProvenance"])}</p></div></section>')


def engine_data(locale):
    data=json.loads((HERE / "engine_guide.json").read_text(encoding="utf-8"))
    return data,data["locales"][locale]


def engine_community(locale,t):
    _,r=engine_data(locale);d=home_data(locale);t=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    base="https://github.com/cat9999aaa/qiming-skill/blob/"+native_release()["source_commit"]+"/native/"
    example='printf \'%s\\n\' \'{"protocol":"qiming.tool/1","request_id":"inspect","op":"inspect","args":{"start_dir":"."}}\' | qiming --stdin'
    return (f'<section class="band" id="community"><div class="band__rail"><h2>{e(r["headline"])}</h2><p class="band__lead">{e(r["philosophy"])}</p></div><div class="band__body install"><h3>{e(r["noFrontend"])}</h3><p>{e(r["core"])}</p><h3>{e(r["available"])}</h3><p>{e(r["stableNote"])}</p><div class="install__command"><code class="install__code">{e(example)}</code>{copy_button(example,t)}</div><h3>{e(r["community"])}</h3><p>{e(r["communityNote"])}</p><div class="rd-links"><a href="{base}WORKSPACE-PORT.md">{e(r["protocol"])} ↗</a><a href="{base}docs/reforge.md">{e(r["usage"])} ↗</a><a href="https://github.com/cat9999aaa/qiming-skill">{e(r["contribute"])} ↗</a><a href="{route(locale,"start")}">{e(r["start"])} ↗</a></div></div></section>')


def engine_research(locale,t,compact=False):
    data,r=engine_data(locale);d=home_data(locale);t=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    base=f'https://github.com/cat9999aaa/qiming-skill/blob/{data["candidate_commit"]}/'
    links=f'<p><a href="{base}native/README.md">{e(r["rcSource"])} ↗</a> · <a href="{base}native/docs/loop.md">{e(r["rcProtocol"])} ↗</a> · <a href="https://github.com/cat9999aaa/qiming-skill/actions/runs/53305843294">CI ↗</a></p>'
    if compact:
        return f'<p class="rd-note" id="native-loop-version"><span style="color:var(--violet)">{e(r["rcTitle"])}</span> · {e(r["rcPackages"])} <a href="{route(locale,"start")}#native-loop">{e(r["rcProtocol"])} ↗</a></p>'
    cmd='qiming reforge loop demo'
    return f'<section class="band" id="native-loop"><div class="band__rail"><h2>{e(r["research"])}</h2><p class="band__lead">{e(r["researchNote"])}</p></div><div class="band__body install"><h3>{e(r["rcTitle"])}</h3><p>{e(r["rcEvidence"])}</p><p>{e(r["rcPackages"])}</p><div class="install__command"><code class="install__code">{e(cmd)}</code>{copy_button(cmd,t)}</div><p>{e(r["demoNote"])}</p>{links}</div></section>'


def policy_data(locale):
    data=json.loads((HERE / "policy_guide.json").read_text(encoding="utf-8"))
    return data,data["locales"][locale]


def policy_link(locale):
    _,r=policy_data(locale)
    return f'<p class="rd-note" id="policy-version"><span style="color:var(--violet)">{e(r["title"])}</span> · {e(r["summary"])} <a href="{route(locale,"start")}#task-policy">{e(r["sourceLabel"])} ↗</a></p>'


def policy_guide(locale,t):
    data,r=policy_data(locale);d=home_data(locale);t=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    base=f'https://github.com/cat9999aaa/qiming-skill/blob/{data["source_commit"]}/'
    def command(value):
        return f'<div class="install__command"><code class="install__code">{e(value)}</code>{copy_button(value,t)}</div>'
    checkout='git clone https://github.com/cat9999aaa/qiming-skill.git\ncd qiming-skill\ngit checkout --detach '+data["source_commit"]
    windows='./native/scripts/build.ps1\npython -m reforge.loop demo\npython -m reforge.loop --help'
    linux='native/scripts/build.sh\npython3 -m reforge.loop demo\npython3 -m reforge.loop --help'
    return (f'<section class="band" id="task-policy"><div class="band__rail"><h2>{e(r["title"])}</h2><p class="band__lead">{e(r["summary"])}</p></div><div class="band__body install"><h3>{e(r["tryTitle"])}</h3><p>{e(r["tryNote"])}</p><p><a href="{base}native/README.md">{e(r["sourceLabel"])} ↗</a></p>'+command(checkout)+'<h3>Windows PowerShell</h3>'+command(windows)+'<h3>Linux shell</h3>'+command(linux)+f'<p>{e(r["output"])}</p><h3>{e(r["hostTitle"])}</h3><p>{e(r["hostNote"])}</p><p><a href="{base}reforge/LOCAL.md">{e(r["hostLabel"])} ↗</a></p><p>{e(r["privacy"])}</p><h3>{e(r["evidenceTitle"])}</h3><p>{e(r["evidence"])}</p><p>{e(r["checks"])} <a href="https://github.com/cat9999aaa/qiming-skill/actions/runs/53300081997">CI ↗</a> · <a href="https://github.com/cat9999aaa/qiming-skill/actions/runs/53300090896">Linux ↗</a> · <a href="{route(locale)}#field-reports">{e(r["fieldLabel"])} ↗</a></p></div></section>')


def refinement_data(locale: str) -> tuple[dict, dict]:
    data=json.loads((HERE / "refine_guide.json").read_text(encoding="utf-8"))
    return data,data["locales"][locale]


def refinement_link(locale: str) -> str:
    data,r=refinement_data(locale)
    return f'<p class="rd-note" id="refinement-version"><span style="color:var(--violet)">{e(r["title"])}</span> · {e(r["summary"])} <a href="{route(locale,"start")}#refinement">{e(r["sourceLabel"])} ↗</a></p>'


def refinement_guide(locale: str, t: dict) -> str:
    data,r=refinement_data(locale)
    d=home_data(locale)
    t=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    source=f'https://github.com/cat9999aaa/qiming-skill/blob/{data["source_commit"]}/native/docs/refine.md'
    example='printf \'%s\\n\' \'{"events":[{"id":"n","text":"please sort","source":"owner","subject":"table","authorized":true,"reversible":true}]}\' | qiming reforge refine'
    powershell='\'{"events":[{"id":"n","text":"please sort","source":"owner","subject":"table","authorized":true,"reversible":true}]}\' | & $q reforge refine'
    expected='[{"id":"n","link":"","kind":"new","action":"queue"}]'
    setup=('git clone https://github.com/cat9999aaa/qiming-skill.git\ncd qiming-skill\ngit checkout --detach '+data["source_commit"]+'\n./native/scripts/build.ps1\n$q = (Resolve-Path native/build/qiming.exe).Path\n& $q --version')
    linux_setup=('git clone https://github.com/cat9999aaa/qiming-skill.git\ncd qiming-skill\ngit checkout --detach '+data["source_commit"]+'\nnative/scripts/build.sh\nexport PATH="$PWD/native/build:$PATH"\nqiming --version')
    def terminal(command):
        return f'<div class="install__command"><code class="install__code">{e(command)}</code>{copy_button(command,t)}</div>'
    def band(heading,hint,body,ident=""):
        return f'<section class="band"{ident}><div class="band__rail"><h2>{e(heading)}</h2><p class="band__lead">{e(hint)}</p></div><div class="band__body install">{body}</div></section>'
    intro=band(r["projectTitle"],r["runLabel"],f'<p>{e(r["projectNote"])}</p><p>{e(r["adapters"])}</p>')
    research=band(r["tryTitle"],r["versionLabel"],f'<p>{e(r["tryNote"])}</p><p><a href="{source}">{e(r["sourceLabel"])} ↗</a></p>'+'<h3>Windows PowerShell</h3>'+terminal(setup)+terminal(powershell)+'<h3>Linux shell</h3>'+terminal(linux_setup)+terminal(example)+f'<div class="install__command"><code class="install__code">{e(expected)}</code></div><p>{e(r["trust"])}</p>', ' id="refinement"')
    learn=band(r["learnTitle"],r["dailyTitle"],f'<p>{e(r["learnNote"])}</p><p><a href="{source}">{e(r["sourceLabel"])} ↗</a></p>'+'<h3>Windows PowerShell · Python 3.11+</h3>'+terminal('python -m reforge.distill $q ../dev.json ../holdout.json ../trial --scope demo --board ../board')+terminal('python -m reforge.inbox $q ../drafts.db --scope demo --experiment ../trial')+'<h3>Linux shell · Python 3.11+</h3>'+terminal('python3 -m reforge.distill "$(command -v qiming)" ../dev.json ../holdout.json ../trial --scope demo --board ../board')+terminal('python3 -m reforge.inbox "$(command -v qiming)" ../drafts.db --scope demo --experiment ../trial')+f'<p>{e(r["evidence"])} <a href="{route(locale)}#field-reports">{e(r["fieldLabel"])} ↗</a></p><p>{e(r["privacy"])}</p>')
    return intro+research+learn


def home(locale: str, t: dict, p: dict, fit: dict, article_href: str) -> str:
    d = home_data(locale)
    data = json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))
    assert len({row["id"] for row in data["records"] + data["verification"] + data.get("field_reports",[])}) == len(data["records"] + data["verification"] + data.get("field_reports",[]))
    release=native_release()
    command = "qiming init --root . --dry-run\nqiming init --root ."
    reforge_command = "qiming reforge audit reforge/examples/events.jsonl\nqiming reforge learn spec.json"
    d=dict(d, terminal=d["qimingCli"], nativeInstall=d["platformInstall"])
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    status=d["stableVersion"] if release["published"] else d["previewVersion"]
    lead = e(d["lead"]).replace("&lt;q&gt;",'<span class="rd-highlight">').replace("&lt;/q&gt;","</span>").replace("&lt;r&gt;",'<span class="rd-highlight violet">').replace("&lt;/r&gt;","</span>")
    drop = '<svg viewBox="0 0 24 32" aria-hidden="true"><path d="M12 0C8 7 0 15 0 21a12 11 0 0 0 24 0C24 15 16 7 12 0Z"/></svg>'
    button_labels = dict(t, prompt_copy=d["copy"], prompt_copied=d["copied"])
    panels = "".join(f'<div class="install__panel" data-install-panel="{key}"{"" if key=="agent" else " hidden"}><div class="install__command"><code class="install__code">{e(value)}</code>{copy_button(value,button_labels)}</div></div>' for key,value in (("agent",d["agentPrompt"]),("terminal",command),("reforgeCli",reforge_command)))+f'<div class="install__panel" data-install-panel="nativeInstall" hidden>{native_platforms(release,d,t)}</div>'
    install_tabs = "".join(f'<button class="install__tab" data-install-tab="{key}" role="tab" aria-selected="{str(key=="terminal").lower()}">{e(d[key])}</button>' for key in ("agent","terminal","reforgeCli","nativeInstall"))
    panels = panels.replace('data-install-panel="agent"','data-install-panel="agent" hidden').replace('data-install-panel="terminal" hidden','data-install-panel="terminal"')
    rows = []
    for row in data["records"]:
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
        if source:evidence_links.append(f'<a href="{e(source)}">code ↗</a>')
        for key,label in (("raw_file","raw JSON"),("reproduction_script","script")):
            file=row.get(key)
            if file:
                if not str(file).startswith("site/evidence/") or not (HERE.parent/file).is_file() or ".." in Path(file).parts:raise ValueError("invalid measurement evidence path")
                evidence_links.append(f'<a href="https://github.com/cat9999aaa/qiming-skill/blob/main/{e(file)}">{label} ↗</a>')
        citation=f'<small class="rd-row-source">{" · ".join(evidence_links)}</small>' if evidence_links else ""
        rows.append(f'<div class="rd-bench-row"><span>{e(d[row["label"]])}</span><div class="rd-meter" aria-label="{e(d["before"])}"><i style="--bar:{min(ratio,1)*100:.3f}%"></i></div><span class="rd-delta">{e(delta)}</span><span class="rd-values">{before:.{precision}f} → {after:.{precision}f} {e(row["unit"])}</span>{more}{citation}</div>')
    observations="".join(f'<p class="rd-caption">{e(row["note"][locale])}</p>' for row in data.get("prior_observations", []))
    verification = []
    for row in data.get("verification", []):
        if not all(key in row for key in ("title","result","condition")):continue
        source=row.get("source")
        if source and not str(source).startswith("https://"): raise ValueError("verification evidence must be HTTPS")
        citation=f'<a href="{e(source)}">↗</a>' if source else f'<small>{e(d["preview"])}</small>'
        verification.append(f'<div class="rd-verify-row"><span>{e(row["title"][locale])}</span><p><strong>{e(row["result"][locale])}</strong><small>{e(row["condition"][locale])}</small></p>{citation}</div>')
    verified_rows="".join(verification)
    bounties = []
    for row in data.get("bounties", []):
        if not str(row.get("source", "")).startswith("https://"):
            raise ValueError("bounty evidence must be a public HTTPS source")
        bounties.append(f'<div class="rd-bench-row"><span>{e(row["title"][locale])}</span><span>{e(row["outcome"][locale])}</span><span>{e(row["amount"])}</span><a href="{e(row["source"])}">↗</a></div>')
    bounty_rows = "".join(bounties) if bounties else f'<p class="rd-caption">{e(d["bountyNone"])}</p>'
    controls = "".join(f'<button type="button" data-action="{key}">{e(d[key])}</button>' for key in ("play","pause","replay","next"))
    def demo(kind):
        safe_labels = json.dumps({key:d[key] for key in ("done","dedup","bytes","retry","recommend","verify")},ensure_ascii=False)
        return (f'<section class="band" id="{kind}"><div class="band__rail"><h2>{e(d["qTitle" if kind=="qiming" else "rTitle"])}</h2><p class="band__lead">{e(d["qLead" if kind=="qiming" else "rLead"])}</p></div><div class="band__body rd-demo" data-demo="{kind}" data-labels="{e(safe_labels)}"><div class="rd-demo-controls">{controls}</div><div class="rd-signal" data-track aria-hidden="true"></div><div class="rd-demo-view"><div class="rd-terminal"><b>{e(d["input"])}</b><pre data-input></pre></div><div class="rd-terminal"><b>{e(d["output"])}</b><pre data-output></pre></div></div><p class="rd-live" data-status aria-live="polite"></p></div></section>')
    return (f'<section class="rd-hero"><h1><span class="rd-word">{drop}{e(d["q"])}</span><span class="plus">+</span><span class="rd-word violet">{drop}{e(d["r"])}</span></h1><p class="rd-lead">{lead}</p><p class="rd-note"><span style="color:var(--accent)">{e(status)} · {e(version)}</span> · {e(d["note"] if not release["published"] else d["installNote"])}</p><div class="install"><div class="install__bar"><div class="install__tabs" role="tablist">{install_tabs}</div></div>{panels}</div><div class="rd-links"><a href="https://github.com/cat9999aaa/qiming-skill">★ GitHub ↗</a><a href="{route(locale,"start")}">{e(d["start"])} ↗</a><a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a><a href="#community">{e(engine_data(locale)[1]["communityNav"])} ↓</a><a href="#field-reports">{e(d["fieldTitle"])} ↓</a><a href="#battle-records">{e(d["bench"])} ↓</a></div>'+'</section>'+engine_community(locale,t)+field_report(locale,d,data)+engine_research(locale,t)+refinement_link(locale)+policy_link(locale)+
      f'<section class="band" id="battle-records"><div class="band__rail"><h2>{e(d["bench"])}</h2><p class="band__lead">{e(d["benchLead"])}</p><a href="https://github.com/cat9999aaa/qiming-skill/blob/main/site/battle_records.json">{e(d["bench"])} JSON ↗</a></div><div class="band__body"><div class="rd-bench-head"><span>{e(d["bench"])}</span><span>{e(d["before"])}</span><span>Δ</span><span>raw</span></div>{"".join(rows)}<p class="rd-caption">{e(d["scope"].replace("2027-01-02",data["updated"]))}</p>{observations}</div></section>'+f'<section class="band" id="verification"><div class="band__rail"><h2>{e(d["verifyTitle"])}</h2><p class="band__lead">{e(d["verifyLead"])}</p></div><div class="band__body">{verified_rows}</div></section>'+demo("qiming")+demo("reforge")+f'<section class="band" id="bounties"><div class="band__rail"><h2>{e(d["bounties"])}</h2><p class="band__lead">{e(d["bountyNote"])}</p></div><div class="band__body">{bounty_rows}</div></section>')


def start(locale: str, t: dict, p: dict, repo_url: str | None) -> str:
    d=home_data(locale);release=native_release()
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    title=d["platformInstall"]
    note=d["installNote"] if release["published"] else d["buildNote"]
    def command_panel(heading, commands, hint):
        blocks="".join(f'<div class="install__command"><code class="install__code">{e(command)}</code>{copy_button(command,t)}</div>' for command in commands)
        return f'<section class="band"><div class="band__rail"><h2>{e(heading)}</h2><p class="band__lead">{e(hint)}</p></div><div class="band__body install">{blocks}</div></section>'
    return (f'<section class="rd-doc-content"><div class="rd-doc-version"><strong>{e(d["stableVersion"] if release["published"] else d["previewVersion"])} · {e(version)}</strong> · <a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a></div>'
        +f'<section class="band"><div class="band__rail"><h2>{e(title)}</h2><p class="band__lead">{e(note)}</p></div><div class="band__body install">{native_platforms(release,d,t)}</div></section>'
        +command_panel(d["initTitle"],["qiming init --root . --dry-run","qiming init --root ."],d["initNote"])
        +command_panel(d["reforgeTitle"],["qiming reforge audit reforge/examples/events.jsonl","qiming reforge learn spec.json"],d["reforgeNote"])
        +command_panel(d["inspectWorkspace"],['printf \'%s\\n\' \'{"protocol":"qiming.tool/1","request_id":"inspect","op":"inspect","args":{"start_dir":"."}}\' | qiming --stdin'],d["inspectWorkspaceHint"])
        +engine_community(locale,t)+engine_research(locale,t)+policy_guide(locale,t)+refinement_guide(locale,t)
        +command_panel(d["helpTitle"],["qiming version","qiming --lang en --help","qiming check-update --channel stable"],d["helpNote"])
        +f'<p class="rd-note"><a href="https://github.com/cat9999aaa/qiming-skill/releases">{e(d["oldHistory"])} ↗</a></p></section>')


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


def version_route(locale: str, version: str) -> str:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+(?:\.[a-z0-9]+)*)?", version):
        raise ValueError("invalid version identifier")
    return route(locale,"updates")+version+"/"


def version_catalog() -> dict:
    data=json.loads((HERE/"versions/catalog.json").read_text(encoding="utf-8"))
    versions=data["versions"]
    if data["schema_version"]!=1 or set(data["labels"])!=set(LOCALES) or not versions or len({r["id"] for r in versions})!=len(versions):
        raise ValueError("invalid version catalog")
    report=json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))
    ids={r["id"] for key in ("records","verification","field_reports") for r in report.get(key,[])}
    for r in versions:
        version_route("zh-CN",r["id"])
        if r["state"] not in {"stable","candidate","history","historical"} or not re.fullmatch(r"[a-f0-9]{40}",r["commit"]) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",r["date"]): raise ValueError("invalid version metadata")
        if set(r["summary"])!=set(LOCALES) or set(r["boundary"])!=set(LOCALES): raise ValueError("missing version translation")
        if not set(r["tests"]+r["field"])<=ids: raise ValueError("unknown evidence ID")
        if r.get("release") and r["release"]!=f'https://github.com/cat9999aaa/qiming-skill/releases/tag/{r["id"]}': raise ValueError("invalid release link")
        if r["state"]=="candidate" and r.get("release"): raise ValueError("candidate cannot be public release")
        for asset in r["artifacts"]:
            if asset["kind"] not in {"core","package","installer","prototype","parameters"} or type(asset["bytes"]) is not int or asset["bytes"]<0: raise ValueError("invalid artifact bytes")
            if asset.get("sha256") and not re.fullmatch(r"[a-f0-9]{64}",asset["sha256"]): raise ValueError("invalid asset hash")
        for result in r.get("generation",[]):
            if not result.get("model") or not result.get("evidence") or set(result.get("summary",{}))!=set(LOCALES): raise ValueError("generation result needs model, evidence and localization")
            for key in ("baseline_url","candidate_url","evidence"):
                if not result.get(key,"").startswith("https://"): raise ValueError("public original HTTPS URL required")
    return data


def version_index(locale):
    data=version_catalog();l=data["labels"][locale]
    rows=[]
    for kind in ("stable","candidate","historical","history"):
        selected=[r for r in data["versions"] if r["state"]==kind]
        if not selected:continue
        rows.append(f'<h2>{e(l[kind])}</h2>')
        for r in selected:
            rows.append(f'<article class="update-row"><time datetime="{e(r["date"])}">{e(r["date"])}</time><div><h2><a href="{version_route(locale,r["id"])}">{e(r["id"])} ↗</a></h2><p>{e(r["summary"][locale])}</p></div></article>')
    return f'<section id="version-index" class="rd-doc-content"><p>{e(l["indexLead"])} <a href="/versions.json">{e(l["data"])} ↗</a></p><div class="updates-list">{"".join(rows)}</div></section>'


def version_body(locale,t,r):
    data=version_catalog();l=data["labels"][locale];d=home_data(locale);t=dict(t,prompt_copy=d["copy"],prompt_copied=d["copied"])
    report=json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"));report_rows={row["id"]:row for key in ("records","verification","field_reports") for row in report.get(key,[])}
    repo="https://github.com/cat9999aaa/qiming-skill/";src=repo+"tree/"+r["commit"]
    def evidence(ident):
        row=report_rows[ident]
        title=row.get("title",{}).get(locale,d.get(row.get("label"),ident))
        if "before" in row:
            before,after=row["before"],row["after"];unit=row["unit"];result=f'{before:.3f} → {after:.3f} {unit} ({before/after:.1f}×)' if after else f'{before} → {after} {unit}'
        else: result=row.get("result",{}).get(locale,row.get("metric",""))
        condition=row.get("condition",{}).get(locale,"")
        links=[]
        if row.get("source"):links.append(f'<a href="{e(row["source"])}">{e(l["source"])} ↗</a>')
        if row.get("raw_file"):links.append(f'<a href="{repo}blob/main/{e(row["raw_file"])}">{e(l["raw"])} ↗</a>')
        if row.get("status"):links.append(f'<a href="/field-report.json">{e(l["raw"])} (JSON) ↗</a>')
        return f'<article class="rd-field-row"><div><h3>{e(title)}</h3><strong>{e(result)}</strong></div><div><p>{e(condition)}</p><p>{" · ".join(links)}</p></div></article>'
    def section(key,body):return f'<section class="band" id="version-{key}"><div class="band__rail"><h2>{e(l[key])}</h2></div><div class="band__body install">{body}</div></section>'
    def command(value):return f'<div class="install__command"><code class="install__code">{e(value)}</code>{copy_button(value,t)}</div>'
    sizes=[]
    for asset in r["artifacts"]:
        before=f'{asset["before_bytes"]:,} → ' if "before_bytes" in asset else ""
        size=f'{before}{asset["bytes"]:,} B'
        digest=f'<p style="overflow-wrap:anywhere"><code>SHA-256 {e(asset["sha256"])}</code></p>' if asset.get("sha256") else ""
        sizes.append(f'<article class="rd-field-row"><div><h3>{e(l[asset["kind"]])} · {e(asset["platform"])}</h3><strong class="rd-field-number">{e(size)}</strong></div><div>{digest}</div></article>')
    existing_kinds={a["kind"] for a in r["artifacts"]}
    for kind in ("core","package","installer"):
        if kind not in existing_kinds:sizes.append(f'<p>{e(l[kind])}: {e(l["noSize"])}</p>')
    changes=f'<p>{e(r["summary"][locale])}</p>'
    if r.get("old_content_tag"):
        old=next(item for item in t["changes"] if item["title"].startswith(r["old_content_tag"]+" "));changes+=f'<p>{e(old["body"])}</p>'+"".join(f'<h3>{e(x["title"])}</h3><p>{e(x["body"])}</p>' for x in old.get("sections",[]))
    if r.get("docs"):changes+=f'<p><a href="{repo}blob/{r["commit"]}/{e(r["docs"])}">{e(l["source"])} ↗</a></p>'
    tests=(f'<p>{e(r["test_note"][locale])}</p>' if r.get("test_note") else "")+"".join(evidence(i) for i in r["tests"])+f'<p>{e(l["limits"])}: {e(r["boundary"][locale])}</p>'
    if not r["tests"] and not r.get("test_note"):tests+=f'<p>{e(l["pending"])}</p>'
    field="".join(evidence(i) for i in r["field"])+f'<p>{e(l["noMetrics"])}</p>'
    quality=f'<p>{e(l["noQuality"])}</p>'
    if r.get("generation"):
        quality="".join(f'<section><h3>{e(g["model"])}</h3><p>{e(l["qualityCompare"])}</p><p>{e(g["summary"][locale])}</p><div class="rd-demo-view"><video controls preload="metadata" src="{e(g["baseline_url"])}"></video><video controls preload="metadata" src="{e(g["candidate_url"])}"></video></div><p><a href="{e(g["evidence"])}">{e(l["raw"])} ↗</a></p></section>' for g in r["generation"])
    stable=native_release();stable_tag=stable["stable_tag"]
    actual_install=f'curl -fsSL {stable["linux_install_url"]} | QIMING_RELEASE_TAG={stable_tag} sh\nqiming --version'
    usage=f'<p><a href="{route(locale,"start")}">{e(l["install"])} / {e(l["upgrade"])} ↗</a></p>'
    if r["state"]=="stable": usage+=command(actual_install)
    elif r["state"]=="candidate": usage+=f'<p>{e(l["candidate"])} · <a href="{src}">{e(l["source"])} ↗</a></p>'+command('git clone https://github.com/cat9999aaa/qiming-skill.git\ncd qiming-skill\ngit checkout --detach '+r["commit"])+f'<p><a href="{repo}blob/{r["commit"]}/{e(r.get("docs","native/README.md"))}">{e(l["install"])} ↗</a></p>'
    else: usage+=f'<p>{e(l[r["state"]])} · <a href="{src}">{e(l["source"])} ↗</a></p>'
    usage+=f'<p><strong>{e(l["upgrade"])}</strong> {e(l["upgradeNote"])}</p><p><strong>{e(l["rollback"])}</strong> {e(l["rollbackNote"])}</p><p>{e(l["rollback"])}: <a href="{version_route(locale,stable_tag)}">{e(stable_tag)} ({e(l["stable"])}) ↗</a> · <a href="{route(locale,"start")}">{e(l["install"])} / {e(l["upgrade"])} ↗</a></p>'
    # The stable page has no automatic destructive downgrade; candidate sources use a separate checkout.
    release_link = f' · <a href="{e(r["release"])}">{e(l["release"])} ↗</a>' if r.get("release") else ""
    usage+=f'<p><a href="{src}">{e(l["source"])} ↗</a>{release_link}</p>'
    usage+="".join(f'<p><a href="{repo}actions/runs/{e(run)}">{e(l["ci"])} {e(run)} ↗</a></p>' for run in r.get("ci",[]))
    intro=f'<section class="rd-doc-intro"><a href="{route(locale,"updates")}">← {e(l["back"])}</a><p class="rd-note">{e(l[r["state"]])} · {e(l["date"])} {e(r["date"])}</p><h1>{e(r["id"])}</h1><p>{e(r["summary"][locale])}</p><p><a href="{src}"><code style="overflow-wrap:anywhere">{e(r["commit"])}</code> ↗</a> · <a href="/versions.json">{e(l["data"])} ↗</a></p></section>'
    return intro+'<div class="rd-doc-content version-page">'+section("changes",changes)+section("sizes","".join(sizes))+section("tests",tests)+section("field",field)+section("quality",quality)+section("install",usage)+section("community",f'<p><a href="{route(locale)}#community">{e(l["community"])} ↗</a> · <a href="{repo}">GitHub ↗</a></p>')+'</div>'


def updates(t: dict, locale: str) -> str:
    d=home_data(locale);release=native_release()
    version=release["stable_tag"] if release["published"] else release["preview_version"]
    rows = [f'<article class="update-row"><time datetime="2027-01-02">2027-01-02</time><div><h2>{e(d["stableVersion"] if release["published"] else d["previewVersion"])} · {e(version)}</h2><p>{e(d["installNote"] if release["published"] else d["buildNote"])}</p><p><a href="{e(release["source_url"])}">{e(d["nativeUse"])} ↗</a> · <a href="{route(locale)}#battle-records">{e(d["bench"])} ↗</a></p></div></article>', f'<article class="update-row"><time datetime="2027-01-02">2027-01-02</time><div>{refinement_link(locale)}{policy_link(locale)}{engine_research(locale,t,compact=True)}</div></article>', f'<h2>{e(d["oldHistory"])}</h2>']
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
    return version_index(locale)+f'<section class="rd-doc-content"><div class="updates-list">{"".join(rows)}</div></section>'


def faq(t: dict) -> str:
    cards = "".join(f'<article class="pixel-card faq-card"><h2>{e(item["question"])}</h2><p>{e(item["answer"])}</p></article>'
                    for item in t["faq_items"])
    return f'<section class="page-section wrap"><div class="faq-grid">{cards}</div></section>'


def more(locale: str, p: dict) -> str:
    cards = "".join(link_card(locale, key, p, i) for i, key in enumerate(MORE_NAV, 1))
    return f'<section class="page-section wrap"><div class="card-grid">{cards}</div></section>'


def page_body(locale: str, page: str, t: dict, p: dict, fit: dict, repo_url: str | None,
              articles: list[dict]) -> str:
    featured_href = article_route(articles[0]["default_locale"], articles[0]["slug"])
    if page == "home":
        return home(locale, t, p, fit, featured_href)
    intro_class = "rd-doc-intro" if page in {"start","updates"} else "page-hero wrap article-index-hero" if page == "articles" else "page-hero wrap"
    intro = (f'<section class="{intro_class}"><span class="eyebrow">QIMING / {e(page.upper())}</span>'
             f'<h1>{e(p["labels"][page])}</h1><p>{e(p["lead"][page])}</p></section>')
    contents = {"start": lambda: start(locale, t, p, repo_url), "how": lambda: how(locale, t, fit, featured_href),
                "domains": lambda: domains(t), "cases": lambda: cases(t, p), "prompts": lambda: prompts(t),
                "feedback": lambda: feedback(p), "story": lambda: story(t), "updates": lambda: updates(t, locale),
                "faq": lambda: faq(t), "more": lambda: more(locale, p),
                "articles": lambda: articles_index(locale, articles)}
    return intro + contents[page]()


def render(locale: str, t: dict, repo_url: str | None, site_url: str, page: str = "home", p: dict | None = None,
           fit: dict | None = None, articles: list[dict] | None = None, article: dict | None = None, version_entry: dict | None = None) -> str:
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
    canonical = site_url + (version_route(locale,version_entry["id"]) if version_entry else article_route(locale, article["slug"]) if article else route(locale, page))
    d=home_data(locale)
    title = (f'{version_entry["id"]} · {version_entry["summary"][locale]} | Qiming × Reforge' if version_entry else f'{article["title"][locale]} | Qiming × Reforge' if article else
             d["seoTitle"] if page == "home" else f'{p["labels"][page]} | Qiming × Reforge')
    description = version_entry["summary"][locale] if version_entry else article["summary"][locale] if article else d["seoDescription"] if page == "home" else p["summary"][page]
    share_image=site_url+f"/assets/share-{locale}.png"
    alternates = (article["source"] if article else LOCALES)
    alternate = "".join(f'<link rel="alternate" hreflang="{code}" href="{e(site_url + (version_route(code,version_entry["id"]) if version_entry else article_route(code, article["slug"]) if article else route(code, page)))}">' for code in alternates)
    alternate += (f'<link rel="alternate" hreflang="x-default" href="{e(site_url + article_route(article["default_locale"], article["slug"]))}">'
                  if article else f'<link rel="alternate" hreflang="x-default" href="{e(site_url + (version_route("zh-CN",version_entry["id"]) if version_entry else route("zh-CN",page)))}">')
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
        if rel["published"]:app["downloadUrl"]=rel["linux_install_url"]
        graph.append(app)
        graph[0]["about"] = {"@id": site_url + "/#application"}
    if version_entry:
        graph.append({"@type":"TechArticle","headline":title,"description":description,"dateModified":version_entry["date"],"inLanguage":locale,"mainEntityOfPage":canonical,"version":version_entry["id"],"citation": "https://github.com/cat9999aaa/qiming-skill/tree/"+version_entry["commit"]})
    if article:
        graph.append({"@type": "Article", "headline": article["title"][locale], "datePublished": article["published"],
                      "inLanguage": locale, "mainEntityOfPage": canonical})
    if page != "home":
        crumbs = [
            {"@type": "ListItem", "position": 1, "name": p["labels"]["home"], "item": site_url + route(locale)},
            {"@type": "ListItem", "position": 2, "name": p["labels"][page], "item": site_url + route(locale, page)}]
        if version_entry:
            crumbs.append({"@type":"ListItem","position":3,"name":version_entry["id"],"item":canonical})
        elif article:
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
  <meta name="theme-color" content="#10131b">
  <meta name="description" content="{e(description)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{e(canonical)}">
  {alternate}
  <meta property="og:type" content="{'article' if article or version_entry else 'website'}">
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
  {home_header(locale,version_entry["id"] if version_entry else None) if page in {"home","start","updates"} and not article else header(locale, page, p)}
  <main id="main">{version_body(locale,t,version_entry) if version_entry else longform_article(article, locale, p['labels'], articles) if article else page_body(locale, page, t, p, fit, repo_url, articles)}</main>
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
    for r in version_catalog()["versions"]:
        alts="".join(f'    <xhtml:link rel="alternate" hreflang="{code}" href="{xml_escape(site_url+version_route(code,r["id"]))}"/>\n' for code in LOCALES)
        alts+=f'    <xhtml:link rel="alternate" hreflang="x-default" href="{xml_escape(site_url+version_route("zh-CN",r["id"]))}"/>\n'
        for locale in LOCALES:entries.append(f'  <url>\n    <loc>{xml_escape(site_url+version_route(locale,r["id"]))}</loc>\n{alts}  </url>\n')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(entries) + '</urlset>\n')


def build(out: Path, repo_url: str | None, site_url: str) -> None:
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
            (target / "index.html").write_text(render(locale, content[locale], repo_url, site_url, page, pages[locale], fits[locale], articles), encoding="utf-8")
        for item in version_catalog()["versions"]:
            target=out/version_route(locale,item["id"]).lstrip("/");target.mkdir(parents=True,exist_ok=True)
            (target/"index.html").write_text(render(locale,content[locale],repo_url,site_url,"updates",pages[locale],fits[locale],articles,version_entry=item),encoding="utf-8")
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
    (out / "release.json").write_text(json.dumps({"repo_url": repo_url, "site_url": site_url, "published": bool(repo_url), "native": native_release(), "development": {key:value for key,value in refinement_data("zh-CN")[0].items() if key!="locales"}, "policy_candidate": {key:value for key,value in policy_data("zh-CN")[0].items() if key!="locales"}, "native_loop_candidate": {key:value for key,value in engine_data("zh-CN")[0].items() if key!="locales"}, **{key: value for key, value in json.loads((HERE.parent / "skills/qiming/assets/contracts/version.json").read_text(encoding="utf-8")).items() if key in {"version", "release", "release_channel"}}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out/"versions.json").write_text(json.dumps(version_catalog(),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=json.loads((HERE/"battle_records.json").read_text(encoding="utf-8"))
    (out/"field-report.json").write_text(json.dumps({"updated_at":report["field_report_updated_at"],"reports":report["field_reports"]},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    llms=["# Qiming × Reforge", "", "> Blood-native personal experience learning engine; CLI and stdin/stdout JSON, no required official frontend. Community GUIs and thin adapters are optional; stable features, candidates and research goals are distinct.", "", "The public installer is the verified Linux x86_64/glibc release shown in the localized documentation. Internal previews are not released installers. Refinement 1.1.0 source development version has Windows 11 x64 real-machine validation; it is not a published installer.", "", "## Official pages"]
    for locale in LOCALES:
        llms.extend(f"- [{locale} {page}]({site_url+route(locale,page)})" for page in ("home","start","updates","how"))
        llms.append(f"- [{locale} community interface protocol]({site_url+route(locale)}#community)")
        llms.extend(f"- [{locale} {r['id']} {r['state']}]({site_url+version_route(locale,r['id'])})" for r in version_catalog()["versions"])
        llms.append(f"- [{locale} field reports]({site_url+route(locale)}#field-reports)")
    llms.extend(["", "## Evidence",f"- [Version catalog JSON]({site_url}/versions.json)",f"- [Anonymized field report JSON]({site_url}/field-report.json)",f"- [Source and release history]({repo_url})" if repo_url else ""])
    (out/"llms.txt").write_text("\n".join(llms)+"\n",encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n", encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(site_url, articles), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "dist")
    parser.add_argument("--repo-url")
    parser.add_argument("--site-url")
    args = parser.parse_args()
    release = json.loads((HERE / "release.json").read_text(encoding="utf-8"))
    build(args.out, args.repo_url or release["repo_url"], args.site_url or release["site_url"])


if __name__ == "__main__":
    main()
