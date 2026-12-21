"""Read the netlist Altium writes into a schematic PDF's bookmarks (Components -> pins, Nets -> pins + net labels).

Don Superfo's schematics are Altium prints; with "net information" on, the PDF outline carries the compiled
connectivity: level 3 'Components' and 'Nets', level 4 a component or net name, level 5 'Pins' / 'NetLabels' /
'Ports', level 6 'REF-PIN' entries; under Components the 'REF-PIN' entries are level 5.  This is his netlist, not a reading of the drawing.

    python3 -I tools/altium_netlist.py SCHEMATIC.pdf [OUT.json]
"""
import json
import sys

import pymupdf


def read(path):
    toc = pymupdf.open(path).get_toc(simple=True)
    comps, nets, labels = {}, {}, {}
    section = name = sub = None
    for level, title, _page in toc:
        if level == 3:
            section = title
        elif level == 4:
            name = title
            if section == 'Components':
                comps.setdefault(name, [])
            elif section == 'Nets':
                nets.setdefault(name, [])
        elif level == 5:
            sub = title
            if section == 'Components':      # a component's pins sit one level up from a net's
                comps[name].append(title)
        elif level == 6:
            if section == 'Components':
                comps[name].append(title)
            elif section == 'Nets' and sub == 'Pins':
                ref, _sep, pin = title.rpartition('-')
                nets[name].append([ref, pin])
            elif section == 'Nets':
                labels.setdefault(name, []).append([sub, title])
    return {'source': path, 'components': comps, 'nets': nets, 'labels': labels}


if __name__ == '__main__':
    data = read(sys.argv[1])
    out = json.dumps(data, indent=1, sort_keys=True)
    if len(sys.argv) > 2:
        open(sys.argv[2], 'w').write(out + '\n')
    pins = sum(len(val) for val in data['nets'].values())
    print('%d components, %d nets, %d net pins' % (len(data['components']), len(data['nets']), pins))
