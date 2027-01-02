"""Permanent version pages: no browser or network required in CI."""
import importlib.util
import json
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlparse
from xml.etree import ElementTree

spec = importlib.util.spec_from_file_location('qiming_site_builder', Path(__file__).with_name('build.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.graph=[]; self.in_graph=False
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='link': self.links.append(attrs)
        if tag=='script' and attrs.get('type')=='application/ld+json': self.in_graph=True
    def handle_endtag(self, tag):
        if tag=='script': self.in_graph=False
    def handle_data(self, data):
        if self.in_graph: self.graph.append(data)

class VersionPages(unittest.TestCase):
    def test_permanent_localized_version_routes(self):
        cfg=json.loads((builder.HERE/'release.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory); builder.build(out,cfg['repo_url'],cfg['site_url'])
            version_data=json.loads((out/'versions.json').read_text(encoding='utf-8'))
            self.assertEqual(version_data,builder.version_catalog())
            sitemap={x.text for x in ElementTree.parse(out/'sitemap.xml').findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
            for item in version_data['versions']:
                for locale in builder.LOCALES:
                    path=builder.version_route(locale,item['id']); url=cfg['site_url']+path
                    html=(out/path.lstrip('/')/'index.html').read_text(encoding='utf-8'); page=Page(); page.feed(html)
                    self.assertEqual([x['href'] for x in page.links if x.get('rel')=='canonical'],[url])
                    alts={x['hreflang']:x['href'] for x in page.links if x.get('hreflang')}
                    self.assertEqual(set(alts),set(builder.LOCALES)|{'x-default'})
                    self.assertEqual(alts['x-default'],cfg['site_url']+builder.version_route('zh-CN',item['id']))
                    self.assertTrue(all((out/urlparse(v).path.lstrip('/')/'index.html').is_file() for v in alts.values()))
                    self.assertIn(url,sitemap)
                    self.assertTrue(any(x.get('@type')=='TechArticle' and x['version']==item['id'] for x in json.loads(''.join(page.graph))['@graph']))
                    for key in ('changes','sizes','tests','field','quality','install','community'):
                        self.assertIn(f'id="version-{key}"',html)
                    if not item.get('generation'):
                        self.assertIn(builder.e(version_data['labels'][locale]['noQuality']),html)
                    index=(out/builder.route(locale,'updates').lstrip('/')/'index.html').read_text(encoding='utf-8')
                    self.assertIn(path,index)
