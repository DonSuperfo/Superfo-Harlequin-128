"""Primitives of an Altium schematic print (PDF with net information), for tools/altium_pdf2sch.py.

Altium writes hidden Courier "markers" beside the drawing: PI<ref>0<pin> on every pin, CO<ref> at each component
(part), NL<net> at each net label.  Several may share one text span, so positions come from the characters.  The
drawing itself is black strokes of one width (0.24 pt) plus 1.44 pt buses; bodies are white-filled shapes; junctions
are small black-filled circles.

    prims = extract(pdf_path)      # {'markers': [...], 'texts': [...], 'paths': [...]}
All coordinates in PDF points, y down (pymupdf's).
"""
import re

import pymupdf

MARKER = re.compile(r'^(PI|CO|NL)\S+$')


def _words_from_chars(chars):
    """[(text, x0, y0, x1, y1)] split at spaces."""
    words, cur = [], []
    for char in chars:
        if char['c'].isspace():
            if cur:
                words.append(cur)
            cur = []
        else:
            cur.append(char)
    if cur:
        words.append(cur)
    out = []
    for word in words:
        out.append((''.join(chan['c'] for chan in word), min(chan['bbox'][0] for chan in word), min(chan['bbox'][1] for chan in word),
                    max(chan['bbox'][2] for chan in word), max(chan['bbox'][3] for chan in word)))
    return out


def extract(path):
    page = pymupdf.open(path)[0]
    markers, texts = [], []
    raw = page.get_text('rawdict')
    for block in raw['blocks']:
        for line in block.get('lines', []):
            direction = line.get('dir', (1, 0))
            for span in line['spans']:
                for text, x_start, y_start, x_end, y_end in _words_from_chars(span['chars']):
                    if span['font'].startswith('Courier') and MARKER.match(text):
                        markers.append({'kind': text[:2], 'name': text[2:], 'box': [x_start, y_start, x_end, y_end]})
                    else:
                        texts.append({'text': text, 'box': [x_start, y_start, x_end, y_end], 'font': span['font'],
                                      'size': span['size'], 'dir': [round(direction[0], 3), round(direction[1], 3)],
                                      'origin': list(span['origin']) if False else None})
    paths = []
    for drw in page.get_drawings():
        items = []
        for item in drw['items']:
            if item[0] == 'l':
                items.append(['l', [item[1].x, item[1].y], [item[2].x, item[2].y]])
            elif item[0] == 'c':
                items.append(['c', [item[1].x, item[1].y], [item[2].x, item[2].y], [item[3].x, item[3].y],
                              [item[4].x, item[4].y]])
            elif item[0] == 're':
                rect = item[1]
                items.append(['re', [rect.x0, rect.y0, rect.x1, rect.y1]])
            elif item[0] == 'qu':
                quad = item[1]
                items.append(['qu', [[pnt.x, pnt.y] for pnt in (quad.ul, quad.ur, quad.lr, quad.ll)]])
        paths.append({'type': drw['type'], 'color': list(drw.get('color') or []),
                      'fill': list(drw.get('fill') or []), 'width': drw.get('width') or 0,
                      'close': bool(drw.get('closePath')), 'rect': [drw['rect'].x0, drw['rect'].y0, drw['rect'].x1,
                                                                   drw['rect'].y1], 'items': items})
    return {'page': [page.rect.width, page.rect.height], 'markers': markers, 'texts': texts, 'paths': paths}


if __name__ == '__main__':
    import json
    import sys
    data = extract(sys.argv[1])
    print(len(data['markers']), 'markers,', len(data['texts']), 'texts,', len(data['paths']), 'paths')
    if len(sys.argv) > 2:
        json.dump(data, open(sys.argv[2], 'w'))
