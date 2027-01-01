import pandas as pd

site = 'https://petroglyf.iverfinne.no'
drawings = pd.read_csv(site + '/data/petroglyf-drawings.csv', storage_options={'Accept-Encoding': 'gzip'},
                       index_col='id', keep_default_na=False, na_values=[''])  # NA is Namibia
early = drawings.query("name == 'ship' and date_basis == 'figure' and date_to <= -1400")
outlines = pd.read_json(site + '/vector-data/supplement-aspeberget-moyano-2025-wave1.json.gz')

svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 420" fill="#ff2c12">'
for i, id in enumerate(early.sample(20, random_state=11).index):
    box, path, rule = outlines[id]
    svg += f'<svg viewBox="{box}" x="{i % 5 * 200}" y="{i // 5 * 110}" width="180" height="90" fill-rule="{rule}">'
    svg += f'<a href="{site}/vectors/?inspect={id}"><title>Ship {id}</title><path d="{path}"/></a></svg>'
open('ships.svg', 'w').write(svg + '</svg>')
