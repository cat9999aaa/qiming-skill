"""Static-site regression checks. All builds are isolated from the checked-in distribution."""
from html import escape, unescape
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("qiming_site_build", ROOT / "site" / "build.py")
site = module_from_spec(SPEC)
SPEC.loader.exec_module(site)
RELEASE = json.loads((ROOT / "site/release.json").read_bytes())
URL = RELEASE["site_url"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    directory = tmp_path_factory.mktemp("trial-site")
    site.build(directory, RELEASE["repo_url"], URL)
    return directory


def graph(page):
    raw = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    return {item["@type"]: item for item in json.loads(raw[1])["@graph"]}


def test_pages_and_fragments(built):
    pages = {"/" + f.relative_to(built).as_posix().removesuffix("index.html"): f.read_text(encoding="utf8")
             for f in built.rglob("index.html")}
    locations = ET.parse(built / "sitemap.xml").findall("{*}url/{*}loc")
    assert len(locations) == len(pages)
    assert {x.text for x in locations} == {URL + p for p in pages}
    for path, page in pages.items():
        assert f'rel="canonical" href="{URL + path}"' in page
        assert len(re.findall(r"<h1\b", page)) == 1
        assert 'hreflang="x-default"' in page
        assert 'class="skip-link"' in page
        graph(page)
        for href in re.findall(r'<a [^>]*href="([^"]+)"', page):
            url = urlsplit(urljoin(URL + path, unescape(href)))
            if url.netloc != urlsplit(URL).netloc:
                continue
            if url.path in pages:
                if url.fragment:
                    assert f'id="{url.fragment}"' in pages[url.path], (path, href)
            else:
                assert (built / url.path.lstrip("/")).is_file(), (path, href)
    for name in ("llms.txt", "llms-full.txt"):
        doc = (built / name).read_text(encoding="utf8")
        assert doc.startswith("# Qiming") and RELEASE["native"]["stable_tag"] in doc
        assert all(URL + site.route(lang, "start") in doc for lang in site.LOCALES)
    assert site.AUDIT_EXAMPLE in (built / "llms-full.txt").read_text(encoding="utf8")


@pytest.mark.parametrize("locale", site.LOCALES)
def test_stable_start_and_labels(built, locale):
    def get(topic):
        return (built / site.route(locale, topic).lstrip("/") / "index.html").read_text(encoding="utf8")

    d = site.home_data(locale)
    home, start, updates, faq = map(get, ("home", "start", "updates", "faq"))
    app = graph(home)["SoftwareApplication"]
    assert app["softwareVersion"] == RELEASE["native"]["stable_tag"]
    assert app["downloadUrl"] == RELEASE["native"]["linux_install_url"]
    assert "HowTo" in graph(start) and "FAQPage" in graph(faq)
    assert "v1.0.0" in updates and "GLIBC_2.38" in updates
    assert 'data-channel=' not in updates
    assert d["brand"] in re.search("<title>(.*?)</title>", start)[1]
    assert 'name="theme-color" content="#0b0909"' in home
    candidate = RELEASE["policy_candidate"]["version"]
    assert candidate in home.split('id="refinement"', 1)[1]
    assert candidate not in home.split('id="refinement"', 1)[0]
    assert "qiming reforge loop demo" in start.split('id="task-policy"', 1)[1]
    for page in (home, start):
        assert site.AUDIT_EXAMPLE in unescape(page)
        assert "reforge/examples" not in page and "learn spec.json" not in page
        assert set(re.findall('data-default-label="([^"]+)"', page)) == {d["copy"]}
        assert "qiming init --root . --dry-run" in page
    assert 'qiming init --root . --dry-run\nqiming init' not in home
    controls = re.findall(r'role="tab" aria-selected="(.*?)" tabindex="(-?\d)" aria-controls="(.*?)"', home)
    assert len(controls) == 4 and [b for _, b, _ in controls].count("0") == 1
    for selected, index, panel in controls:
        assert (selected == "true") == (index == "0")
        tab = panel.replace("panel-", "tab-")
        assert f'id="{panel}" role="tabpanel" aria-labelledby="{tab}"' in home
    links = re.findall(r'<a ([^>]+)>(?:code |raw JSON |script )?↗</a>', home)
    assert len(links) >= 11
    assert len({re.search(r'aria-label="([^"]+)"', attrs)[1] for attrs in links}) == len(links)


def test_release_generator_and_isolation(tmp_path):
    dest = tmp_path / "release"
    commit = "d" * 40
    subprocess.run([sys.executable, str(ROOT / "native/scripts/release_notes.py"), "--commit", commit,
                    "--out", str(dest)], check=True)
    source = dest / "release-notes.json"
    notes = json.loads(source.read_bytes())
    out = tmp_path / "html"
    subprocess.run([sys.executable, str(ROOT / "site/build.py"), "--out", str(out),
                    "--release-notes", str(source)], check=True)
    for locale in site.LOCALES:
        page = (out / site.route(locale, "updates").lstrip("/") / "index.html").read_text(encoding="utf8")
        assert 'data-channel="preview"' in page
        assert notes["url"] in page and commit in page
        assert all(escape(value) in page for value in notes["locales"][locale].values())
        assert graph(page)["SoftwareApplication"]["softwareVersion"] == RELEASE["native"]["stable_tag"]
    notes["locales"]["en"]["added"] = "<b>plain & simple</b>"
    notes.update(version="99.0.0", channel="stable", url=site.PROJECT + "/releases/tag/v99.0.0")
    source.write_text(json.dumps(notes), encoding="utf8")
    site.build(out, RELEASE["repo_url"], URL, source)
    page = (out / "en/updates/index.html").read_text(encoding="utf8")
    assert 'data-channel="stable"' in page and "&lt;b&gt;plain &amp; simple&lt;/b&gt;" in page
    assert graph(page)["SoftwareApplication"]["softwareVersion"] == RELEASE["native"]["stable_tag"]
    assert "99.0.0" not in (out / "release.json").read_text(encoding="utf8")
    notes["url"] = "https://example.org/unrelated"
    source.write_text(json.dumps(notes), encoding="utf8")
    with pytest.raises(ValueError):
        site.load_notes(source)
    notes["url"] = site.PROJECT + "/releases/tag/v99.0.0"
    del notes["locales"]["ja"]["rollback"]
    source.write_text(json.dumps(notes), encoding="utf8")
    with pytest.raises(ValueError):
        site.load_notes(source)
