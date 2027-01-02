# Qiming website

Article layout and release checks: [ARTICLE_STYLE.md](ARTICLE_STYLE.md).

Live site: https://qiming.dashen.wang/

The official site is a dependency-free static build. `content.json` retains the four existing localized editions; `page_content.json` contains topic-level metadata, navigation, the self-managed site case, and the sanitized field report. `fit_content.json` provides plain-language fit and non-fit boundaries in all four languages. `articles/catalog.json` is the article index; the six Simplified Chinese sources in `articles/` form a focused field-guide series. The original `/articles/organize-your-work/` URL remains the series overview. The four localized `/articles/` pages list each article and state the language of its full text; translations of index metadata do not imply translated article bodies. Simplified Chinese uses the root URL; Traditional Chinese uses `/zh-TW/`, Japanese `/ja/`, and English `/en/`. Each locale has separate pages for getting started, how it works, domains, cases, articles, prompts, feedback, story, updates, FAQ, and a More menu. `assets/` contains the Qiming logo, favicon, pixel-inspired styles, and copy interaction.

Build and preview locally:

```sh
python3 site/build.py
python3 -m http.server 8765 --directory site/dist
```

Open `http://localhost:8765/` and `http://localhost:8765/start/`. The local preview reads `site/release.json`. The public repository is `https://github.com/cat9999aaa/qiming-skill`; the start page builds its command and copyable Agent prompt from that URL.

For another release source, change `repo_url` in `site/release.json` and rebuild. A null URL shows a pending state without a broken command. `--repo-url` overrides the local release setting for test builds. The `site_url` setting controls canonical, multilingual alternate and sitemap URLs; set it to the public HTTPS origin before publishing.

Source inspiration: [Omarchy's homepage](https://omarchy.us/) for its direct value-to-action structure. The pixel grid, cards, colors, logo, and copy are original to Qiming and do not use Omarchy, Evangelion, or NERV assets.

## Search and content maintenance

Each topic has its own canonical URL, description, visible `h1`, four-language alternate links, JSON-LD for visible entities, and sitemap entry. Article details advertise only languages with actual full text. `robots.txt` allows public crawlers, including OAI-SearchBot. These help pages be discovered and understood; they do not guarantee search ranking or AI citations. Update the relevant content files when a topic changes. Long articles are edited as Markdown and rendered with the site's small dependency-free block renderer. Keep field reports labeled with attribution, sample size, and limits; never publish private project paths, domains, machine identifiers, or credentials.

## Release notes

Every public version needs a readable entry in all four `content.json` editions and matching GitHub release notes. State the concrete problem, what changed, how the user can use it (include copyable Agent prompts where useful), how existing projects upgrade, and the verification limits. Explain internal terms through examples. A version number, PR number, commit hash or "updated management" is not a user-facing change description. Keep source attribution and technical evidence after the explanation. Update the localized public README highlights as well. The updates renderer supports optional `sections` with `title`, `body`, and `prompt`, plus a release link; reuse this layout for later releases.

## Production hosting

The official domain `https://qiming.dashen.wang/` is hosted directly on Cloudflare Pages project `qiming-skill`. Its DNS record is a proxied (orange-cloud) CNAME to `qiming-skill.pages.dev`. The build output is `site/dist/`; upload its contents, with `index.html` at the root, for each release. The earlier ChatGPT Sites address is a secondary published copy, not the origin for this domain. Rebuild the static files before publishing so canonical, `hreflang`, robots and sitemap URLs continue to point at the official domain.


## Daily evidence board

The homepage renders `battle_records.json` for all four locales. Each verified measurement has a unique evidence ID, date, units, before/after values, scope and localized limits. Append a new record only when a distinct test has produced valid measurements; do not relabel historical results as new. Update the evidence date only with evidence. Candidate verification is distinct from a public release. The daily updater must never publish private project names, identifiers, logs, paths, secrets or internal commercial details. Rebuild and verify all locales before publishing via the existing Cloudflare Pages deployment. The dual-droplet SVG and editorial treatment are original.

The home page reuses the install/band CSS from [Blood upstream](https://github.com/anomalyco/blood/blob/4590b3b9dba7efeabe9ea24cb996fe2e79b92153/site/builder/styles.css), ©2026 Anomaly, under MIT. See assets/blood-license.txt. Original Qiming demos are deterministic and local; no live model calls are made. Add publicly verified bounty entries as objects with localized title and outcome (all four locale keys), amount, public source and unique evidence ID. Leave the list empty until a public result is verifiable.

### Native release switch

Only after the verified stable Linux release artifact is available, set both `native.stable_tag` and `native.linux_install_url` in `release.json`. The URL must point to the exact tag's `install.sh` release asset. When either is absent, the homepage and start/version pages show the development preview and source-build instructions; no stable install command is emitted. `native.source_url` pins the preview source to an actual 40-character Git commit. Keep the legacy Skill version metadata separate from the native release status.

### Field reports / social sharing

The homepage field section and public `field-report.json` are generated directly from the anonymized aggregate `field_reports` in `battle_records.json`. Keep status (observation / verified / internal preview), scope and limitations. The compilation timestamp is not continuous telemetry. The four original 1200×630 PNGs in assets are used by Open Graph and X summary-large-image metadata, with absolute canonical-domain URLs; regenerate with `python site/make_share_images.py` only when artwork needs updating. Actual search indexing or X card cache refresh is not guaranteed. `llms.txt` lists the same official localized pages without changing crawler permissions.

## Per-version evidence pages

`versions/catalog.json` is the single append-only version index. Add one entry for each verified source candidate, tag, or release. IDs are immutable (`v1.2.0-rc.9` → `/updates/v1.2.0-rc.9/` and the three localized equivalents). Keep four-language `summary` and `boundary`, source commit, evidence date and state; only list a public release URL once the release and assets are independently verified. Use `artifacts` with distinct `core`, `package`, `installer`, `prototype`, or `parameters` kinds and exact byte count, platform and SHA-256 when available. Missing measurements stay missing, not zero. Reference exact `battle_records.json` IDs in `tests` and `field`; do not copy anonymous team metrics into unrelated release pages. The optional `generation` array requires a named exact model, four-language summary, public HTTPS originals (`baseline_url` and `candidate_url`) and a public independent evidence URL. No original means the page explicitly says unmeasured. Never publish private logs or data.

Run `python site/build.py` to regenerate the version pages, `/versions.json`, sitemap and AI-readable index with localized canonical/alternate links. No new publication or engine configuration is needed; these are website evidence pages, not a runtime frontend. Older routes and history entries remain intact.
