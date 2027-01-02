#!/usr/bin/env python3
"""Generate index.html from topics.sqlite.

The database is the only place content is edited. This script reads it, checks it
for broken references, and writes one self-contained index.html using the CSS
and JavaScript in static/style.css and static/app.js.
Only the Python standard library is needed.

    python3 build.py                      # topics.sqlite -> index.html
    python3 build.py my.sqlite out.html   # custom paths
"""
import json, re, sqlite3, sys
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote
from datetime import datetime


HERE = Path(__file__).parent
DB_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'topics.sqlite'
OUT_PATH = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'index.html'

SITE_TITLE = 'Tracing the Sunnah'

# Evidence layers -> card group on a topic page, in display order.
LAYER_GROUPS = [
    ('Quranic evidence', {'Quran'}),
    ('Prophetic reports', {'Prophetic report'}),
    ('Historical anchors', {'Historical anchor'}),
    ('Companion and early practice', {'Companion practice', 'Companion / early practice'}),
    ('Successor and communal transmission', {'Successor / community practice', 'Successor / early practice', 'Successor report'}),
    ('Early legal texts', {'Legal text'}),
]
EARLY_PRACTICE_LAYERS = LAYER_GROUPS[3][1] | LAYER_GROUPS[4][1]

# Old addresses that should still open the right page.
LEGACY_HASHES = {
    'repeating-prayers-and-differing-intentions': 'repeating-an-obligatory-prayer',
    **{'placement-of-hands--' + i: 'bowing-and-prostration--' + i for i in ('H06', 'H07', 'H08')},
    **{'supplication-after-prayer--' + i: 'bowing-and-prostration--' + i for i in ('D03', 'D04')},
}


# ---------------------------------------------------------------- helpers
def slug(s):
    return re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', s.lower()))

def t(s):
    """Escape text content."""
    return escape('' if s is None else str(s), quote=False)

def a(s):
    """Escape an attribute value."""
    return escape('' if s is None else str(s), quote=True)

def url(u):
    """Percent-encode non-ASCII characters in a URL, leaving existing escapes alone."""
    return quote(u or '', safe=":/?#[]@!$&'()*+,;=%~")

def ext_link(href, label, cls=None):
    c = f' class="{cls}"' if cls else ''
    return f'<a{c} href="{a(url(href))}" rel="noopener noreferrer" target="_blank">{label}</a>'

def ids_of(s):
    return (s or '').split()

def date_label(kind, lo, hi):
    if lo is None and hi is None:
        rng = ''
    elif lo is None:
        rng = 'Before Hijra' if hi == 0 else f'By {hi} AH'
    elif hi is None:
        rng = f'From {lo} AH'
    elif lo == hi:
        rng = f'{lo} AH'
    else:
        rng = f'{"Hijra" if lo == 0 else f"{lo} AH"}–{hi} AH'
    return f'{kind} · {rng}' if rng else kind


# ---------------------------------------------------------------- load
def load(db):
    db.row_factory = sqlite3.Row
    q = lambda sql, *p: [dict(r) for r in db.execute(sql, p)]
    d = {}
    d['areas'] = [r['area'] for r in q('SELECT area FROM areas ORDER BY sort_order')]
    d['evidence'] = {r['id']: r for r in q('SELECT * FROM evidence_by_area')}
    d['evidence_order'] = [r['id'] for r in q('SELECT id FROM evidence ORDER BY rowid')]
    d['findings'] = q('SELECT * FROM findings ORDER BY rowid')
    d['directory'] = {r['topic']: r for r in q('SELECT * FROM topic_directory')}
    d['pages'] = {r['topic']: r for r in q('SELECT * FROM topic_pages')}
    d['links'] = q('SELECT * FROM chronology_links ORDER BY id')
    d['link_topics'] = defaultdict(list)
    for r in q('SELECT * FROM link_topics ORDER BY topic, seq'):
        d['link_topics'][r['topic']].append(r['link_id'])
    d['comparisons'] = {r['id']: r for r in q('SELECT * FROM school_comparisons ORDER BY id')}
    d['comparison_topics'] = defaultdict(list)
    for r in q('SELECT * FROM comparison_topics ORDER BY topic, seq'):
        d['comparison_topics'][r['topic']].append(r['comparison_id'])
    # The same source can be directly relevant to more than one topic.
    # Store each topical excerpt separately without duplicating source metadata.
    d['evidence_text'] = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='topic_evidence_text'").fetchone():
        for r in q('SELECT * FROM topic_evidence_text'):
            d['evidence_text'][(r['topic'], r['evidence_id'])] = {
                k: r[k] for k in ('issue', 'witness')
            }
    d['positions'] = defaultdict(list)
    for r in q('SELECT * FROM topic_positions ORDER BY topic, seq'):
        d['positions'][r['topic']].append(r)
    d['synthesis'] = defaultdict(list)
    for r in q('SELECT * FROM topic_synthesis ORDER BY topic, seq'):
        d['synthesis'][r['topic']].append(r['html'])
    d['related'] = defaultdict(list)
    for r in q('SELECT * FROM topic_related ORDER BY topic, seq'):
        d['related'][r['topic']].append(r['related_topic'])
    d['judgments'] = q('SELECT * FROM critical_judgments ORDER BY rowid')
    d['judgments_by_ev'] = defaultdict(list)
    for j in d['judgments']:
        d['judgments_by_ev'][j['evidence_id']].append(j)
    d['works'] = q('SELECT * FROM works ORDER BY rowid')
    d['methodology'] = q('SELECT * FROM methodology ORDER BY rowid')
    d['regions'] = q('SELECT * FROM regional_threads ORDER BY rowid')
    return d


def check(d):
    """Stop the build on broken references; warn about likely omissions."""
    errors, warnings = [], []
    ev, topics = d['evidence'], {f['topic'] for f in d['findings']}
    def need_ids(where, ids):
        for i in ids:
            if i not in ev:
                errors.append(f'{where}: unknown evidence id {i!r}')
    for f in d['findings']:
        need_ids(f'findings[{f["topic"]}]', ids_of(f['evidence_ids']))
        if f['topic'] not in d['pages']:
            errors.append(f'topic {f["topic"]!r} has no row in topic_pages (needs a question)')
        if f['topic'] not in d['directory']:
            errors.append(f'topic {f["topic"]!r} has no row in topic_directory (needs an area)')
        elif d['directory'][f['topic']]['area'] not in d['areas']:
            errors.append(f'area {d["directory"][f["topic"]]["area"]!r} is missing from the areas table')
    finding_ids = {f['topic']: set(ids_of(f['evidence_ids'])) for f in d['findings']}
    for (topic, i) in d['evidence_text']:
        need_ids(f'topic_evidence_text[{topic}, {i}]', [i])
        if topic not in topics or (i in ev and i not in finding_ids.get(topic, set()) and ev[i]['topic'] != topic):
            errors.append(f'topic_evidence_text[{topic}, {i}]: evidence not present in topic')
    for i, r in ev.items():
        if r['topic'] not in topics:
            errors.append(f'evidence {i}: topic {r["topic"]!r} not in findings')
    for l in d['links']:
        need_ids(f'chronology_links[{l["id"]}]', ids_of(l['evidence_ids']))
    placed = {l for ls in d['link_topics'].values() for l in ls}
    for l in d['links']:
        if l['id'] not in placed:
            warnings.append(f'chronology link {l["id"]} is not shown on any topic page (add it to link_topics)')
    for c in d['comparisons'].values():
        need_ids(f'school_comparisons[{c["id"]}]', ids_of(c['evidence_ids']))
    for r in d['regions']:
        need_ids(f'regional_threads[{r["region"]}]', ids_of(r['evidence_ids']))
    for tp, rows in d['positions'].items():
        for r in rows:
            need_ids(f'topic_positions[{tp} #{r["seq"]}]', ids_of(r['evidence_ids']))
    for tp, rel in d['related'].items():
        for r in rel:
            if r not in topics:
                errors.append(f'topic_related[{tp}]: unknown topic {r!r}')
    for j in d['judgments']:
        need_ids(f'critical_judgments[{j["id"]}]', [j['evidence_id']])
    return errors, warnings


# ---------------------------------------------------------------- page model
def build_model(d):
    ev = d['evidence']
    by_topic = defaultdict(list)
    for i in d['evidence_order']:
        by_topic[ev[i]['topic']].append(i)
    topics = []
    for f in d['findings']:
        name = f['topic']
        shown = list(dict.fromkeys(ids_of(f['evidence_ids']) + by_topic[name]))
        topics.append(dict(name=name, slug=slug(name), finding=f, area=d['directory'][name]['area'],
                           page=d['pages'][name], shown=shown))
    order = {ar: n for n, ar in enumerate(d['areas'])}
    topics.sort(key=lambda tp: (order[tp['area']], tp['name'].casefold()))
    return topics


class Renderer:
    def __init__(self, d, topics):
        self.d, self.topics = d, topics
        self.ev = d['evidence']
        self.by_name = {tp['name']: tp for tp in topics}

    # ---- shared pieces
    def ref(self, i, here=None):
        """Inline link to an evidence card; stays on the current page if the card is there."""
        r = self.ev[i]
        target = here['slug'] if here and i in here['shown'] else slug(r['topic'])
        return (f'<a class="inline-ref" href="#{target}--{a(i)}">{t(r["source"])} '
                f'<span class="ref-id">({t(i)})</span></a>')

    def refs(self, ids, here=None):
        return '<ul class="refs">' + ''.join(f'<li>{self.ref(i, here)}</li>' for i in ids) + '</ul>'

    def relationship(self, l, here=None):
        return ('<article class="relationship">'
                f'<div class="relation-type">{t(l["classification"])}</div><h4>{t(l["relation"])}</h4>'
                f'<p>{t(l["basis"])}</p>'
                +                 '<details class="compact"><summary>Supporting sources</summary>'
                f'{self.refs(ids_of(l["evidence_ids"]), here)}</details></article>')

    def judgment(self, j):
        death = f' (d. {t(j["death_ah"])} AH)' if j['death_ah'] else ''
        reason = f'<p>{t(j["reason"])}</p>' if j['reason'] else ''
        provenance = (f'<p class="meta">{t(j["provenance"])}</p>'
                      if j['provenance'] and j['provenance'] != 'Previously indexed attribution' else '')
        return ('<div class="judgment-card">'
                f'<div class="meta">{t(j["assessment_scope"])} · {t(j["id"])}</div>'
                f'<h4>{t(j["authority"])}{death} — {t(j["judgment"])}</h4>'
                f'<p><b>Subject:</b> {t(j["subject"])}</p>{reason}'
                f'<p>{ext_link(j["url"], t(j["source_ref"]) + " ↗")}</p>'
                f'{provenance}</div>')

    def contextual_evidence(self, i, tp):
        base = self.ev[i]
        text = self.d['evidence_text'].get((tp['name'], i))
        return {**base, **text} if text is not None else base

    # ---- evidence card
    def source_details(self, r):
        """One structured classification section; show transmission only when present."""
        if r['layer'] == 'Quran':
            return ''
        judgments = self.d['judgments_by_ev'].get(r['id'], [])
        chain = (r['core_chain'] or '').strip()
        # Printed-name lists may combine several routes. They are not a
        # reconstructed chain and must not be presented as one.
        printed = chain.startswith('Source-listed transmitters (printed order):')
        if printed:
            chain = chain.split(':', 1)[1].strip()
        elif '→' not in chain:
            chain = ''
        chain = re.sub(r';?\s*see (?:the )?linked (?:Arabic chain|Arabic transmission|full isnad)\.?', '', chain, flags=re.I).strip(' ;')
        rows = []
        for j in judgments:
            scope = j['assessment_scope']
            # Source titles are already shown on the card or in the judgment citation.
            # Only show a subject when it identifies a distinct narrator, route or wording.
            subject = j['subject'].strip()
            show_subject = (scope != 'Collection inclusion'
                            and subject.casefold() not in
                            {j['source_ref'].strip().casefold(), r['source'].strip().casefold()})
            citation = (f' <span class="meta">({ext_link(j["url"], t(j["source_ref"]))})</span>'
                        if j['url'] and url(j['url']) != url(r['url']) else '')
            detail = (f'<p class="meta">{t(scope)}: {t(j["subject"])}</p>' if show_subject else '')
            reason = f'<p>{t(j["reason"])}</p>' if j['reason'] else ''
            rows.append(f'<div class="judgment-card"><p><b>{t(j["authority"])}</b> — {t(j["judgment"])}{citation}</p>{detail}{reason}</div>')
        classification = ''.join(rows)
        details = ''
        heading = 'Transmitters named in the source' if printed else 'Chain of transmission'
        if chain:
            chain_html = f'<p class="chain" dir="auto">{t(chain)}</p>'
            details = (f'<details class="compact"><summary>{heading}</summary>{chain_html}</details>'
                       if classification else chain_html)
        xref = (r['cross_reference'] or '').strip()
        cited = {url(r['url']), *(url(j['url']) for j in judgments)}
        if xref and url(xref) not in cited:
            details += f'<p>{ext_link(xref, "Related source")}</p>'
        if classification:
            return ('<div class="technical source-classification"><b>Hadith classification</b>'
                    + classification + details + '</div>')
        if details and chain:
            return f'<details class="technical source-transmission"><summary>{heading}</summary>' + details + '</details>'
        if details:
            return '<div class="technical">' + details + '</div>'
        return ''

    def card(self, i, tp):
        r = self.contextual_evidence(i, tp)
        related = ''
        if r['topic'] != tp['name'] and (tp['name'], i) not in self.d['evidence_text']:
            related = (f'<p class="related-note">Related evidence from '
                       f'<a href="#{slug(r["topic"])}">{t(r["topic"])}</a></p>')
        source_link = ext_link(r["url"], t(r["source"]) + ' <span aria-hidden="true">↗</span>', "source-link")
        return (f'<article class="evidence-card" data-evidence-id="{a(i)}" id="{tp["slug"]}--{a(i)}" tabindex="-1">\n'
                f'<div class="ev-head"><div><h4>{t(r["issue"])}</h4><div class="attribution">{t(r["authority"])}</div></div>'
                f'<span class="ref-id">{t(i)}</span></div>\n'
                f'{related}<p class="witness">{t(r["witness"])}</p>\n'
                f'<p class="source-line">{source_link}</p>\n'
                '<dl class="evidence-meta">'
                f'<div><dt>Reported period</dt><dd>{t(r["event_period"])}</dd></div>'
                '</dl>\n'
                f'{self.source_details(r)}</article>')

    # ---- topic page sections
    def evidence_section(self, tp):
        later = tp['page']['includes_later_texts']
        out = [f'<section class="study-section" id="{tp["slug"]}--evidence"><h2>Primary evidence</h2>']
        for label, layers in LAYER_GROUPS:
            ids = [i for i in tp['shown'] if self.ev[i]['layer'] in layers]
            if not ids:
                continue
            if label == 'Early legal texts' and later:
                label = 'Early and later legal texts'
            out.append(f'<h3 class="evidence-group">{t(label)}</h3>')
            out += [self.card(i, tp) for i in ids]
        grouped = {l for _, ls in LAYER_GROUPS for l in ls}
        stray = [i for i in tp['shown'] if self.ev[i]['layer'] not in grouped]
        if stray:
            out.append('<h3 class="evidence-group">Other evidence</h3>')
            out += [self.card(i, tp) for i in stray]
        out.append('</section>')
        return ''.join(out)

    def period_item(self, i, tp):
        r = self.contextual_evidence(i, tp)
        dating = f'<p class="meta">{t(r["dating_basis"])}</p>' if r['dating_basis'] else ''
        return (f'<li><div><b>{t(r["event_period"])}</b>'
                + (f'<span class="date-kind">{t(date_label(r["date_kind"], r["ah_from"], r["ah_to"]))}</span>' if any(n is not None and not re.search(r'(?<!\d)' + str(n) + r'(?!\d)', r['event_period']) for n in (r['ah_from'], r['ah_to'])) else '')
                + '</div>'
                f'<div><p>{t(r["issue"])} — {t(r["authority"])}</p>{dating}'
                f'{self.ref(i, tp)}</div></li>')

    def period_list(self, heading, ids, tp, tag='ul', intro=''):
        if not ids:
            return ''
        cls = 'period-list' if tag == 'ol' else 'period-list bounds'
        return (f'<h3>{heading}</h3>{intro}<{tag} class="{cls}">'
                + ''.join(self.period_item(i, tp) for i in ids) + f'</{tag}>')

    def chronology_section(self, tp):
        ev, shown = self.ev, tp['shown']
        pick = lambda cond: [i for i in shown if cond(ev[i])]
        sort_date = lambda ids: sorted(ids, key=lambda i: (ev[i]['ah_from'] if ev[i]['ah_from'] is not None else ev[i]['ah_to'] or 0))
        anchored = sort_date(pick(lambda r: r['date_kind'] in ('Anchored', 'Dated', 'Inferred date')))
        bounds = sort_date(pick(lambda r: r['date_kind'] == 'Bounded' and r['layer'] != 'Legal text'))
        links = {l['id']: l for l in self.d['links']}
        placed = self.d['link_topics'].get(tp['name'], [])
        in_links = {i for l in placed for i in ids_of(links[l]['evidence_ids'])}
        relative = pick(lambda r: r['date_kind'] == 'Relative' and r['id'] not in in_links)
        early = pick(lambda r: r['date_kind'] == 'Undated' and r['layer'] in EARLY_PRACTICE_LAYERS)
        legal = sort_date(pick(lambda r: r['date_kind'] == 'Bounded' and r['layer'] == 'Legal text'))
        out = [f'<section class="study-section" id="{tp["slug"]}--chronology">'
               '<h2>Historical development and abrogation assessment</h2>']
        out.append(self.period_list('Anchored or inferred dates', anchored, tp, 'ol'))
        out.append(self.period_list('Broader historical bounds', bounds, tp))
        if placed:
            out.append('<h3>Relative sequence and legal significance</h3>')
            out += [self.relationship(links[l], tp) for l in placed]
        out.append(self.period_list('Additional relative-order reports', relative, tp))
        out.append(self.period_list('Companion and early practice', early, tp))
        out.append(self.period_list('Later legal documentation', legal, tp))
        if not (anchored or bounds or relative or early or legal or placed):
            out.append(self.period_list('Prophetic reports', shown, tp))
        out.append('</section>')
        return ''.join(out)

    def has_positions(self, tp):
        name = tp['name']
        return bool(self.d['comparisons'] and self.d['comparison_topics'].get(name)
                    or self.d['positions'].get(name) or tp['page']['positions_note'])

    def positions_section(self, tp):
        if not self.has_positions(tp):
            return ''
        page = tp['page']
        heading = ('Companion, Successor and early or later juristic positions' if page['includes_later_texts']
                   else 'Companion, Successor and early juristic positions')
        out = [f'<section class="study-section" id="{tp["slug"]}--positions"><h2>{heading}</h2>']
        notes = [self.d['comparisons'][c] for c in self.d['comparison_topics'].get(tp['name'], [])]
        for c in notes:
            out.append(f'<div class="compare-note"><h4>{t(c["authorities"])}</h4><p>{t(c["observation"])}</p>'
                       + (f'<p class="limit">{t(c["limitation"])}</p>' if c['limitation'] else '')
                       + f'{self.refs(ids_of(c["evidence_ids"]), tp)}</div>')
        rows = self.d['positions'].get(tp['name'], [])
        if rows:
            if page['positions_subheading']:
                out.append(f'<h3>{t(page["positions_subheading"])}</h3>')
            out.append('<div class="comparison-table">' + ''.join(
                f'<div class="compare-row"><div><b>{t(r["authority"])}</b><p class="meta">{t(r["role"])}</p></div>'
                f'<div><p>{t(r["statement"])}</p>{self.refs(ids_of(r["evidence_ids"]), tp) if r["evidence_ids"] else ""}</div></div>'
                for r in rows) + '</div>')
        if page['positions_note']:
            out.append(f'<p class="limit">{t(page["positions_note"])}</p>')
        out.append('</section>')
        return ''.join(out)

    def topic_page(self, n, tp):
        f, s = tp['finding'], tp['slug']
        out = [f'<article class="view topic-page" data-topic="{a(tp["name"])}" id="{s}" tabindex="-1">\n'
               f'<div class="breadcrumb"><a href="#topics">All topics</a><span aria-hidden="true"> / </span>{t(tp["area"])}</div>\n'
               f'<header class="topic-head"><h1>{t(tp["name"])}</h1><p class="question">{t(tp["page"]["question"])}</p></header>\n'
               f'<div class="finding"><div class="finding-label">Assessment</div>'
               f'<h2>{t(f["status"])}</h2><p>{t(f["assessment"])}</p></div>\n'
               f'<nav aria-label="On this topic" class="section-nav"><a href="#{s}--evidence">Evidence ({len(tp["shown"])})</a>'
               f'<a href="#{s}--chronology">Chronology</a>'
               + (f'<a href="#{s}--positions">Positions</a>' if self.has_positions(tp) else '')
               + '</nav>\n']
        syn = self.d['synthesis'].get(tp['name'])
        if syn:  # stored as trusted HTML fragments (may contain <b>)
            out.append('<section class="study-section synthesis"><h2>Key observations</h2>'
                       + ''.join(f'<p>{p}</p>' for p in syn) + '</section>\n')
        out.append(self.evidence_section(tp) + '\n')
        out.append(self.chronology_section(tp) + '\n')
        out.append(self.positions_section(tp) + '\n')
        rel = self.d['related'].get(tp['name'])
        if rel:
            out.append('<section class="study-section related"><h2>Related studies</h2><div class="related-links">'
                       + ''.join(f'<a href="#{slug(r)}">{t(r)} →</a>' for r in rel) + '</div></section>\n')
        prev = self.topics[n - 1] if n > 0 else None
        nxt = self.topics[n + 1] if n + 1 < len(self.topics) else None
        out.append('<div class="pager">'
                   + (f'<a class="pager-link" href="#{prev["slug"]}">← {t(prev["name"])}</a>' if prev else '')
                   + (f'<a class="pager-link" href="#{nxt["slug"]}">{t(nxt["name"])} →</a>' if nxt else '')
                   + '</div>\n</article>')
        return ''.join(out)

    # ---- chrome
    def by_area(self):
        groups = defaultdict(list)
        for tp in self.topics:
            groups[tp['area']].append(tp)
        return [(ar, groups[ar]) for ar in self.d['areas'] if groups[ar]]

    def header(self):
        opts = ''.join(f'<optgroup label="{a(ar)}">' + ''.join(
            f'<option value="{tp["slug"]}">{t(tp["name"])}</option>' for tp in tps) + '</optgroup>'
            for ar, tps in self.by_area())
        return ('<header class="topbar"><div class="top-inner"><a class="brand" href="#topics">' + SITE_TITLE + '</a>'
                '<nav aria-label="Main navigation" class="topnav"><a href="#topics">All topics</a>'
                '<a href="#index">Evidence index</a><a href="#relationships">Chronology</a>'
                '<a href="#hadith-criticism">Hadith criticism</a><a href="#methods">Sources &amp; method</a>'
                '<button id="print" type="button">Print</button></nav></div>'
                '<label class="mobile-select"><span>Study topic</span><select id="topic-select">'
                f'<option value="topics">All topics</option>{opts}'
                '<option value="hadith-criticism">Hadith criticism</option></select></label></header>')

    def sidebar(self):
        groups = ''.join(f'<div class="nav-group" data-nav-group="{a(ar)}"><h3>{t(ar)}</h3>' + ''.join(
            f'<a data-nav-topic="{tp["slug"]}" href="#{tp["slug"]}">{t(tp["name"])}</a>' for tp in tps) + '</div>'
            for ar, tps in self.by_area())
        return ('<aside class="sidebar"><div class="side-inner"><h2>Study topics</h2>'
                '<label class="side-search"><span class="sr-only">Filter topics</span>'
                '<input id="nav-search" placeholder="Find a topic…" type="search"></label>'
                f'<nav aria-label="Topic navigation" class="topic-nav">{groups}</nav>'
                '<p class="meta" hidden="" id="nav-empty">No matching topics.</p></div></aside>')

    def catalog(self):
        groups = ''.join(
            f'<section class="catalog-group" data-area="{a(ar)}"><h2>{t(ar)}</h2><div class="topic-grid">' + ''.join(
                f'<a class="topic-tile" data-catalog-topic="{tp["slug"]}" href="#{tp["slug"]}"><div>'
                f'<h3>{t(tp["name"])}</h3><p>{t(tp["page"]["question"])}</p></div>'
                f'<span class="tile-bottom">{len(tp["shown"])} evidence entries <span aria-hidden="true">→</span></span></a>'
                for tp in tps) + '</div></section>'
            for ar, tps in self.by_area())
        return ('<section class="view catalog" id="topics" tabindex="-1"><header class="topic-head">'
                '<h1>Explore the study</h1><p class="question">Choose an issue to read its evidence, chronological '
                'assessment and early juristic positions together.</p></header>'
                '<label class="catalog-search"><span>Find a topic, narrator or source</span>'
                '<input id="catalog-search" placeholder="e.g. recitation, Ibn Umar, Asr" type="search"></label>'
                f'<p aria-live="polite" class="meta" id="catalog-count">{len(self.topics)} topics</p>{groups}'
                '<p hidden="" id="catalog-empty">No matching topics. Try a different topic name or source.</p></section>')

    def index_view(self):
        return ('<section class="view" id="index" tabindex="-1"><header class="topic-head"><h1>Evidence index</h1>'
                f'<p class="question">Search all {len(self.ev)} records, including source details and transmission. '
                'Open a study to read each record in context.</p></header><div class="index-controls">'
                '<label>Search sources and evidence<input id="index-search" placeholder="e.g. Muslim 395a, Ibn Umar, sujud" type="search"></label>'
                '<label>Area<select id="index-area"><option value="">All areas</option></select></label>'
                '<label>Topic<select id="index-topic"><option value="">All topics</option></select></label>'
                '<label>Evidence layer<select id="index-layer"><option value="">All layers</option></select></label>'
                '<label>Date status<select id="index-date"><option value="">All date statuses</option></select></label>'
                '<label>Order<select id="index-sort"><option value="topic">By topic</option>'
                '<option value="date">By recorded date bound</option></select></label></div>'
                '<div class="index-actions"><p aria-live="polite" class="meta" id="index-count"></p>'
                '<button id="export-csv">Export filtered evidence (CSV)</button></div><div id="index-results"></div>'
                '<noscript><p>Interactive searching requires JavaScript. All records remain available within the '
                'static topic studies.</p></noscript></section>')

    def relationships_view(self):
        n = len(self.d['links'])
        return ('<section class="view" id="relationships" tabindex="-1"><header class="topic-head">'
                f'<h1>Chronology across topics</h1><p class="question">Compare all {n} recorded chronological and '
                'contextual relationships. A sequence may establish a change, an exception, or only a difference in '
                'practice.</p></header>' + ''.join(self.relationship(l) for l in self.d['links']) + '</section>')

    def criticism_view(self):
        js = self.d['judgments']
        opt = lambda vals: ''.join(f'<option value="{a(v)}">{t(v)}</option>' for v in sorted(set(vals)))
        return ('<section class="view" id="hadith-criticism" tabindex="-1"><header class="topic-head">'
                '<h1>Hadith criticism</h1><p class="question">Compare named assessments of the same report, variant, '
                'chain or narrator.</p></header>'
                '<div class="index-controls"><label>Search judgments<input id="crit-search" type="search" '
                'placeholder="e.g. X155, Abu Zura, raising hands"></label><label>Authority<select id="crit-authority">'
                f'<option value="">All authorities</option>{opt(j["authority"] for j in js)}</select></label>'
                '<label>Scope<select id="crit-scope"><option value="">All scopes</option>'
                f'{opt(j["assessment_scope"] for j in js)}</select></label></div>'
                f'<p id="crit-count" class="meta" aria-live="polite">{len(js)} judgments and collection entries</p>'
                '<div id="crit-results"></div><noscript>Open the individual evidence pages to see the judgments '
                'without JavaScript.</noscript></section>')

    def methods_view(self):
        d = self.d
        method = ''.join(f'<div class="method-row"><h3>{t(m["topic"])}</h3><p>{t(m["note"])}</p></div>'
                         for m in d['methodology'])
        regions = ''.join(
            f'<article class="compare-note"><h3>{t(r["region"])}</h3><p><b>{t(r["authorities"])}</b></p>'
            f'<p>{t(r["observation"])}</p>'
            + (f'<p class="limit">{t(r["limitation"])}</p>' if r['limitation'] else '')
            + f'{self.refs(ids_of(r["evidence_ids"]))}</article>'
            for r in d['regions'])
        comps = ''.join(
            f'<article class="compare-note"><h3>{t(c["topic"])} · {t(c["authorities"])}</h3><p>{t(c["observation"])}</p>'
            + (f'<p class="limit">{t(c["limitation"])}</p>' if c['limitation'] else '')
            + f'{self.refs(ids_of(c["evidence_ids"]))}</article>'
            for c in d['comparisons'].values())
        works = []
        for w in d['works']:
            cov = ids_of(w['coverage'])
            if cov and all(i in self.ev for i in cov):
                cov_html = self.refs(cov)
            elif w['coverage']:
                cov_html = f'<p class="meta">Coverage: {t(w["coverage"])}</p>'
            else:
                cov_html = ''
            death = f'd. {t(w["death_ah"])} AH' if w['death_ah'] is not None else ''
            works.append(f'<div class="work-row"><div><b>{t(w["author"])}</b><p class="meta">{death}</p></div>'
                         f'<div><h3>{ext_link(w["url"], t(w["work"]) + " ↗")}</h3><p>{t(w["role"])}</p>{cov_html}</div></div>')
        return ('<section class="view" id="methods" tabindex="-1"><header class="topic-head"><h1>Sources and methodology</h1>'
                '<p class="question">How the study distinguishes transmission, chronology and normative authority.</p></header>'
                f'<section class="study-section"><h2>Research method</h2>{method}</section>'
                f'<section class="study-section"><h2>Regional transmission threads</h2>{regions}</section>'
                f'<section class="study-section"><h2>Comparisons across early jurists</h2>{comps}</section>'
                '<section class="study-section"><h2>Source works</h2>'
                f'{"".join(works)}</section></section>')

    def footer(self):
        return (f'<footer class="footer">Last updated {datetime.now().date()} · {len(self.topics)} topic studies · '
                f'{len(self.ev)} evidence entries · {len(self.d["links"])} chronological and contextual relationships</footer>')

    def dataset(self):
        """The subset of the database that the page's search, index and CSV export use."""
        keymap = [('id', 'ID'), ('topic', 'Topic'), ('layer', 'Layer'), ('issue', 'Issue'),
                  ('authority', 'Narrator or author'), ('witness', 'Witness'), ('date_kind', 'Date kind'),
                  ('event_period', 'Event period'), ('ah_from', 'AH from'), ('ah_to', 'AH to'),
                  ('source', 'Source'), ('url', 'URL'), ('area', 'Area'),
                  ('core_chain', 'Transmission / attribution'), ('cross_reference', 'Related source')]
        records = [{k2: self.ev[i][k1] for k1, k2 in keymap} for i in self.d['evidence_order']]
        for row in records:
            row['Hadith classification'] = '; '.join(
                f'{j["authority"]}: {j["judgment"]}' for j in self.d['judgments_by_ev'].get(row['ID'], []))
        findings = [[f['topic'], f['status'], f['assessment'], f['evidence_ids']]
                    for f in self.d['findings']]
        legacy = {**LEGACY_HASHES, **{tp['slug'] + '--limits': tp['slug'] + '--chronology' for tp in self.topics}}
        # Preserve both former recitation topic URLs, including their evidence links.
        merged = 'recitation-in-congregational-prayer'
        merged_page = next((tp for tp in self.topics if tp['slug'] == merged), None)
        if merged_page:
            for old in ('recitation-behind-imam', 'congregational-recitation'):
                legacy[old] = merged
                for suffix in ('evidence', 'chronology', 'positions', *merged_page['shown']):
                    legacy[old + '--' + suffix] = merged + '--' + suffix
                legacy[old + '--limits'] = merged + '--chronology'
        data = {'records': records, 'findings': findings, 'critical_judgments': self.d['judgments'],
                'legacy': legacy}
        # "</" must not appear inside a <script> element
        return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

    def document(self):
        css_path, js_path = HERE / 'static' / 'style.css', HERE / 'static' / 'app.js'
        for path in (css_path, js_path):
            if not path.is_file():
                sys.exit(f'Missing required static asset: {path}')
        css = css_path.read_text(encoding='utf-8')
        js = js_path.read_text(encoding='utf-8')
        pages = '\n'.join(self.topic_page(n, tp) for n, tp in enumerate(self.topics))
        return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
                '<meta content="width=device-width,initial-scale=1" name="viewport">'
                f'<title>{SITE_TITLE}</title>\n<style>\n{css}</style></head><body>'
                + self.header()
                + '<div class="layout">' + self.sidebar() + '<main id="main"><noscript><p class="limit">This file can '
                'be read without JavaScript: use the topic links to jump to any study. Interactive topic switching and '
                'searching require JavaScript.</p></noscript>'
                + self.catalog() + '\n' + pages + '\n' + self.index_view() + self.relationships_view()
                + self.criticism_view() + self.methods_view() + self.footer() + '</main></div>\n'
                f'<script id="dataset" type="application/json">{self.dataset()}</script>\n'
                f'<script>\n{js}</script></body></html>\n')

def check_database_integrity(db):
    errors = []
    if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        errors.append('SQLite integrity check failed')
    if db.execute('PRAGMA foreign_key_check').fetchone():
        errors.append('SQLite foreign key check failed')
    retired = {
        'evidence': ('authentication', 'assessment'),
        'chain_audit': ('assessment',),
        'topic_evidence_text': ('assessment',),
        'chronology_links': ('confidence', 'caveat'),
        'findings': ('research_gap',),
    }
    for table, columns in retired.items():
        for column in columns:
            if db.execute(f"SELECT 1 FROM {table} WHERE COALESCE({column}, '') <> '' LIMIT 1").fetchone():
                errors.append(f'Retired field populated: {table}.{column}')
    tables = [
        ('findings', 'topic', 'finding_evidence', 'topic'),
        ('chronology_links', 'id', 'link_evidence', 'link_id'),
        ('school_comparisons', 'id', 'comparison_evidence', 'comparison_id'),
        ('regional_threads', 'region', 'regional_evidence', 'region'),
    ]
    for table, key, join_table, join_key in tables:
        for id_, refs in db.execute(f'SELECT {key}, evidence_ids FROM {table}'):
            actual = {r[0] for r in db.execute(
                f'SELECT evidence_id FROM {join_table} WHERE {join_key}=?', (id_,))}
            if set(ids_of(refs)) != actual:
                errors.append(f'{table}: {id_} has inconsistent source references')
    for id_, topic in db.execute(
        'SELECT e.id,e.topic FROM evidence e LEFT JOIN finding_evidence f '
        'ON e.id=f.evidence_id AND e.topic=f.topic WHERE f.evidence_id IS NULL'
    ):
        errors.append(f'{id_} is not registered in its own topic {topic}')
    for row in db.execute(
        'SELECT e.id FROM evidence e LEFT JOIN chain_audit a ON e.id=a.evidence_id WHERE a.evidence_id IS NULL'
    ):
        errors.append(f'{row[0]} is missing source metadata')
    return errors


def main():
    db = sqlite3.connect(DB_PATH)
    d = load(db)
    errors, warnings = check(d)
    errors += check_database_integrity(db)
    for w in warnings:
        print('warning:', w)
    if errors:
        for e in errors:
            print('error:', e)
        sys.exit(f'{len(errors)} problem(s) in the database; index.html was not written.')
    topics = build_model(d)
    html = Renderer(d, topics).document()
    OUT_PATH.write_text(html, encoding='utf-8')
    print(f'Wrote {OUT_PATH} ({len(html.encode()) / 1024:.0f} KB): {len(topics)} topics, '
          f'{len(d["evidence"])} evidence records, {len(d["links"])} relationships.')


if __name__ == '__main__':
    main()
