import json
from pathlib import Path
from host_adapter import compare
here = Path(__file__).resolve().parent
rows = json.loads((here / 'observed_sample.json').read_text())
print('candidate' if compare(here / 'reforge', rows) else 'baseline')
