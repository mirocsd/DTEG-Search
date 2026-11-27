import argparse
import csv
import re
from collections import defaultdict

# pip install pymupdf
import fitz 

RULE = re.compile(r'^R(\d+\.\d+\.\d+)(?![\d.])\s*(.*)$')
SECTION = re.compile(r'^(\d+\.\d+)\s+(.+)$')

def lines(page):
    rows = defaultdict(list)
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                x, y = span['origin']
                if page.rect.height * .07 < y < page.rect.height * .91:
                    rows[round(y)].append(span)

    for _, spans in sorted(rows.items()):
        spans.sort(key=lambda s: s['origin'][0])
        text = ' '.join(s['text'].strip() for s in spans if s['text'].strip())
        if text:
            styled = any((s['flags'] & 18) == 18 or
                         ('bold' in s['font'].lower() and 'italic' in s['font'].lower())
                         for s in spans if s['text'].strip())
            yield text, styled, spans[0]['origin'][0]


def parse(pdf):
    sections, rules = {}, []
    current = None
    start_x = 0
    in_body = False
    with fitz.open(pdf) as doc:
        for page in doc:
            for text, styled, x in lines(page):
                if re.search(r'\.{3,}\s*\d+$', text):
                    continue  # table of contents

                if re.match(r'^1\.0\s+INTRODUCTION\s*$', text, re.I):
                    in_body = True

                if not in_body:
                    continue

                if re.match(r'^(REFERENCES|APPENDIX\s+[A-Z]\s*:)', text, re.I):
                    current = None
                    continue

                heading = SECTION.match(text)
                if heading and not styled:
                    sections[heading[1]] = heading[2]
                    current = None
                    continue
                
                match = RULE.match(text)
                if match and styled:
                    current = {'rule_id': 'R' + match[1], 'description': match[2],
                               'section': match[1].rsplit('.', 1)[0]}
                    rules.append(current)
                    start_x = x
                elif current is not None:
                    if styled and x > start_x + 10:
                        current['description'] += ' ' + text
                    else:
                        current = None

    seen = set()
    for rule in rules:
        section = rule['section']
        if section not in sections:
            print(f'no section heading for {rule["rule_id"]}')

        # zero padding for sorting
        number = '.'.join(f'{int(n):02d}' for n in section.split('.'))
        rule['section'] = f'{number} {sections[section].replace("&", "AND")}' if section in sections else number
        rule['description'] = ' '.join(rule['description'].split())
        if rule['rule_id'] in seen:
            print(f'Warning: duplicate {rule["rule_id"]}')
        if not rule['description']:
            print(f'Warning: empty {rule["rule_id"]}')
        seen.add(rule['rule_id'])

    return rules


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('pdf')
    cli.add_argument('csv', nargs='?', default='rules.csv')
    args = cli.parse_args()
    rules = parse(args.pdf)
    if not rules:
        raise SystemExit('no rules brochacho')

    with open(args.csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['rule_id', 'description', 'section'])
        writer.writeheader()
        writer.writerows(rules)
    print(f'found {len(rules)} rules in {args.pdf} and saved em to {args.csv}')
