import re
import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from app import create_app

app = create_app("testing")
rule_endpoints = set(rule.endpoint for rule in app.url_map.iter_rules())

template_dir = Path("app/templates")
pattern = re.compile(r'url_for\(\s*[\'\"]([a-zA-Z0-9_\.]+)[\'\"]')
broken = []

for t_file in template_dir.rglob("*.html"):
    content = t_file.read_text(encoding="utf-8")
    for match in pattern.finditer(content):
        endpoint = match.group(1)
        if endpoint not in rule_endpoints and endpoint != "static":
            broken.append((t_file.name, endpoint))

if broken:
    print("Broken endpoints found:", broken)
else:
    print("SUCCESS: ALL url_for endpoints in all HTML templates are VALID and match registered routes!")
