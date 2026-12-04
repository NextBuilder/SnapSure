import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
web = root / "snapsure" / "web"
out = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist" / "snapsure-demo.html"
html = (web / "index.html").read_text()
data = json.dumps(json.loads((web / "demo.json").read_text()), separators=(",", ":")).replace("</", "<\\/")
html = html.replace("<script>\nconst $", f"<script>window.SNAPSURE_DEMO = {data};</script>\n<script>\nconst $", 1)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html)
print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")
