import csv
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, unquote_plus, urlparse

import requests
from bs4 import BeautifulSoup
from parse_dteg import parse

ROOT = Path(__file__).resolve().parent
SOURCE = 'https://www.launchcanada.org/teams'
CSV = ROOT / 'rules.csv'
META = ROOT / 'dteg.json'


def download(url):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r


def find_pdf():
    page = download(SOURCE)
    soup = BeautifulSoup(page.text, 'html.parser')
    # Prefer a link whose URL names the document; otherwise use its heading.
    links = soup.find_all('a', href=True)
    candidates = []
    for a in links:
        url = urljoin(page.url, a['href'])
        label = unquote_plus(url + ' ' + a.get_text(' ', strip=True))
        if re.search(r'\bDTEG\b|design.{0,12}test.{0,12}evaluation', label, re.I):
            candidates.append(url)
    if not candidates:
        for h in soup.find_all(re.compile(r'^h[1-6]$')):
            if re.search(r'design.{0,12}test.{0,12}evaluation', h.get_text(' ', strip=True), re.I):
                for node in h.find_all_next(['a', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                    if node.name != 'a':
                        break
                    if node.get('href'):
                        candidates.append(urljoin(page.url, node['href']))
                        break
    candidates = list(dict.fromkeys(candidates))
    if len(candidates) != 1:
        raise RuntimeError(f'Expected one DTEG link; found {candidates!r}')
    if urlparse(candidates[0]).scheme != 'https':
        raise RuntimeError('DTEG link must use HTTPS')
    return candidates[0]


def update():
    url = find_pdf()
    response = download(url)
    pdf = response.content
    if not pdf.startswith(b'%PDF-'):
        raise RuntimeError('Downloaded document is not a PDF')
    digest = hashlib.sha256(pdf).hexdigest()
    old = json.loads(META.read_text(encoding='utf-8')) if META.exists() else {}
    if CSV.exists() and old.get('sha256') == digest and old.get('url') == response.url:
        print('PDF unchanged')
        return
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'DTEG.pdf'
        path.write_bytes(pdf)
        rules = parse(str(path))
        ids = [r['rule_id'] for r in rules]
        if not rules or len(ids) != len(set(ids)) or any(
            not r['description'].strip() or not re.match(r'^\d+\.\d+\s+\S', r['section']) for r in rules
        ):
            raise RuntimeError('Invalid rule extraction; keeping existing CSV')
        if CSV.exists():
            with CSV.open(encoding='utf-8-sig', newline='') as f:
                previous = list(csv.DictReader(f))
            if len(rules) < .8 * len(previous):
                raise RuntimeError('Rule count fell by more than 20%; review parser')
        elif len(rules) < 20:
            raise RuntimeError('Unexpectedly few rules; review parser')
        output = Path(tmp) / 'rules.csv'
        with output.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['rule_id', 'description', 'section'], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rules)
        CSV.write_bytes(output.read_bytes())
    META.write_text(json.dumps({'url': response.url, 'sha256': digest, 'rule_count': len(rules)}, indent=2) + '\n', encoding='utf-8')
    print(f'Updated {len(rules)} rules from {response.url}')


if __name__ == '__main__':
    update()
