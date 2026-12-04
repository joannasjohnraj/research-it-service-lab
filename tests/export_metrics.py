"""Emit synthetic metrics for promtool; no live application/database is used."""
import importlib.util
import tempfile
from pathlib import Path
spec = importlib.util.spec_from_file_location('tracker', Path(__file__).parents[1] / 'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
with tempfile.TemporaryDirectory() as folder:
    app.DB_PATH = Path(folder) / 'sample.sqlite3'
    app.initialize()
    app.METRICS.observe('GET', 200, 0.02)
    app.METRICS.observe('POST', 303, 0.05)
    app.METRICS.observe('GET', 503, 0.01)
    print(app.METRICS.render(), end='')
