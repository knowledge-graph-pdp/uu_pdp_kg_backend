#!/usr/bin/env python3
"""Deterministic, offline official HTML/PDF -> JSON -> RDF structural pipeline."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS, XSD

PDP = Namespace('https://pdp-graph.example.org/ontology#')
DATA = Namespace('https://pdp-graph.example.org/data/')
PROV = Namespace('http://www.w3.org/ns/prov#')
ROOT = Path(__file__).resolve().parents[1]


def normalized(value):
    return ' '.join(value.split())


class Element:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return ''.join(c.text() if isinstance(c, Element) else c for c in self.children)

    def find(self, predicate):
        if predicate(self):
            return self
        for c in self.children:
            if isinstance(c, Element):
                found = c.find(predicate)
                if found is not None:
                    return found
        return None


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Element()
        self.stack = [self.root]
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = Element(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {'br', 'img', 'meta', 'input', 'link', 'hr', 'source', 'wbr'}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack)-1, 0, -1):
            if self.stack[index].tag == tag:
                self.stack = self.stack[:index]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_pdf(root):
    from pypdf import PdfReader, __version__
    pages = [p.extract_text() for p in PdfReader(root / 'data/sources/uu_27_2022.pdf').pages]
    write_json(root / 'data/sources/uu_27_2022.pdf_pages.json', {
        'extractor': 'pypdf', 'version': __version__, 'mode': 'plain',
        'pdf_sha256': digest(root / 'data/sources/uu_27_2022.pdf'), 'pages': pages})


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def build(root=ROOT):
    manifest = json.loads((root / 'data/sources/manifest.json').read_text())
    for source in manifest['sources']:
        if digest(root / source['path']) != source['sha256']:
            raise ValueError('Source hash mismatch: ' + source['path'])
    cache_path = root / 'data/sources/uu_27_2022.pdf_pages.json'
    if digest(cache_path) != manifest['pdf_extraction']['sha256']:
        raise ValueError('PDF extraction cache hash mismatch')
    cached = json.loads(cache_path.read_text())
    if cached['pdf_sha256'] != manifest['sources'][0]['sha256']:
        raise ValueError('PDF extraction cache does not match PDF')
    pages = cached['pages']
    # The enacted statute occupies PDF pages 1-34. The explanation starts at 35.
    pdf_sections = {}
    current = None
    for page_no, page in enumerate(pages[:34], 1):
        for line in page.splitlines():
            marker = line.strip().lstrip("'. ")
            marker = {'Pasal I': 'Pasal 1', 'Pasa722': 'Pasal 22', 'Pasal2T': 'Pasal 27', 'Pasal 7O': 'Pasal 70', 'Pasal T2': 'Pasal 72'}.get(marker, marker)
            match = re.fullmatch(r'Pasal\s+(\d+)', marker)
            if match:
                current = int(match[1])
                pdf_sections.setdefault(current, {'pages': [], 'lines': []})
            if current:
                section = pdf_sections[current]
                if page_no not in section['pages']:
                    section['pages'].append(page_no)
                section['lines'].append(line)
    document = Document((root / 'data/sources/uu_27_2022.official.html').read_text())
    content = document.root.find(lambda n: n.attrs.get('id') == 'produk-content')
    if content is None:
        raise ValueError('Official document content missing')
    units, article, parts = [], None, []

    def add(identifier, kind, number, parent, text, raw):
        unit = {'id': identifier, 'type': kind, 'number': str(number), 'parent_id': parent,
                'text': normalized(text), 'raw_text': raw,
                'source_pages': pdf_sections[article]['pages'],
                'page_scope': 'containing_article', 'text_source': 'official_html',
                'source_locator': f'#produk-content / Pasal {article}',
                'legal_verified': False}
        units.append(unit)
        return unit

    def items(node, parent, kind):
        for number, li in enumerate([c for c in node.children if isinstance(c, Element) and c.tag == 'li'], 1):
            marker = chr(96+number) if kind == 'huruf' else str(number)
            identifier = parent + '_' + kind + '_' + marker
            add(identifier, kind, marker, parent, li.text(), li.text())
            for child in li.children:
                if isinstance(child, Element) and child.tag == 'ol':
                    items(child, identifier, 'huruf' if kind == 'ayat' else 'angka')

    def flush():
        if article is None:
            return
        identifier = f'Pasal_{article}'
        text = '\n'.join(n.text() for n in parts)
        add(identifier, 'pasal', article, 'UU_27_2022', text, text)
        has_ayat = bool(re.search(r'^\([1Il]\)', '\n'.join(pdf_sections[article]['lines']), re.M))
        for node in parts:
            if node.tag == 'ol':
                items(node, identifier, 'ayat' if has_ayat else ('angka' if article == 1 else 'huruf'))

    for node in content.children:
        if not isinstance(node, Element):
            continue
        text = normalized(node.text())
        if text.startswith('PENJELASAN'):
            flush()
            article = None
            break
        match = re.fullmatch(r'Pasal (\d+)', text)
        if match:
            flush()
            article, parts = int(match[1]), []
        elif article and text:
            # Chapter/section headings and promulgation are not article body.
            if re.match(r'BAB\s|Bagian\s|Disahkan di|Agar setiap orang', text) or ('text-align:center' in node.attrs.get('style','') and node.find(lambda n: n.tag == 'strong')):
                continue
            if article == 76 and parts:
                continue
            parts.append(node)
    numbers = [int(u['number']) for u in units if u['type'] == 'pasal']
    if numbers != list(range(1,77)):
        raise ValueError(f'Article coverage invalid: {numbers}')
    return {'schema_version': 1, 'document_id': 'UU_27_2022',
            'scope': 'Original promulgated 2022 statute, articles 1-76; excludes Penjelasan and subsequent legal developments.',
            'sources': manifest['sources'], 'units': units}


def to_rdf(result):
    graph = Graph()
    for prefix, namespace in [('pdp', PDP), ('d', DATA), ('prov', PROV), ('dcterms', DCTERMS)]:
        graph.bind(prefix, namespace)
    doc = DATA.UU_27_2022
    graph.add((doc, RDF.type, PDP.LegalDocument))
    for index, source in enumerate(result['sources']):
        identifier = DATA[f'UU_27_2022_Source_{index}']
        graph.add((identifier, RDF.type, PROV.Entity))
        graph.add((identifier, DCTERMS.source, URIRef(source['url'])))
        graph.add((identifier, PDP.sha256, Literal(source['sha256'])))
        graph.add((identifier, DCTERMS.date, Literal(source['retrieved_at'])))
    for unit in result['units']:
        subject = DATA[unit['id']]
        graph.add((subject, RDF.type, PDP[unit['type'].capitalize()]))
        graph.add((subject, RDFS.label, Literal(unit['id'].replace('_', ' '), lang='id')))
        graph.add((subject, PDP.fullText, Literal(unit['text'], lang='id')))
        graph.add((subject, PDP.rawText, Literal(unit['raw_text'], lang='id')))
        graph.add((subject, PDP.legalVerified, Literal(False)))
        graph.add((subject, PROV.wasDerivedFrom, DATA.UU_27_2022_Source_1))
        graph.add((subject, PDP.pageEvidence, DATA.UU_27_2022_Source_0))
        graph.add((subject, PDP.pageScope, Literal('containing_article')))
        graph.add((subject, PDP.isPartOf, DATA[unit['parent_id']]))
        graph.add((DATA[unit['parent_id']], PDP.hasPart, subject))
        for page in unit['source_pages']:
            graph.add((subject, PDP.sourcePage, Literal(page, datatype=XSD.integer)))
    return graph


def audit(result):
    ids = {u['id'] for u in result['units']}
    refs = []
    for unit in result['units']:
        if unit['type'] != 'pasal':
            continue
        for match in re.finditer(r'Pasal\s+(\d+)(?:\s+ayat\s*\((\d+)\))?(?:\s+huruf\s+([a-z]))?', unit['text']):
            target = f'Pasal_{int(match[1])}'
            if match[2]: target += '_ayat_' + match[2]
            if match[3]: target += '_huruf_' + match[3]
            refs.append({'from': unit['id'], 'text': match[0], 'target': target, 'resolved': target in ids})
    return {'article_count': sum(u['type']=='pasal' for u in result['units']),
            'unit_counts': {kind: sum(u['type']==kind for u in result['units']) for kind in ['pasal','ayat','huruf','angka']},
            'references': refs, 'unresolved_references': [r for r in refs if not r['resolved']],
            'source_defects': ['Official HTML contains transcription artifacts such as Pasal 46(3) me ngenai and some blank cross-reference anchors; no silent legal-text corrections applied.'],
            'reference_scope': 'Explicit Pasal N [ayat (N)] [huruf x] only; ranges, repeated ayat/huruf and implicit same-article references require review.',
            'legal_verified': False, 'human_review_required': True,
            'limitations': ['Official HTML transcription is not an authenticated legal consolidation.', 'PDF embedded OCR contains missing and corrupt words; retained unchanged for audit.', 'Page numbers identify containing article, not exact paragraph or letter location.', 'List numbering reconstructed from HTML list nesting and PDF paragraph markers; manually review against page images.', 'Chapter headings excluded; no semantic obligations, sanctions or concepts inferred.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract-pdf', action='store_true', help='Re-extract pinned PDF using tooling pypdf dependency')
    args = parser.parse_args()
    if args.extract_pdf:
        extract_pdf(ROOT)
    result = build()
    out = ROOT / 'data/generated'
    out.mkdir(exist_ok=True)
    write_json(out / 'uu_27_2022.json', result)
    write_json(out / 'uu_27_2022.audit.json', audit(result))
    # Sorted N-Triples is valid Turtle and byte-deterministic (no blank nodes).
    graph = to_rdf(result)
    (out / 'uu_27_2022.ttl').write_text(''.join(sorted(graph.serialize(format='nt').splitlines(keepends=True))), encoding='utf-8')
    print(f'Generated {len(result["units"])} structural units, {len(graph)} triples.')

if __name__ == '__main__':
    main()
