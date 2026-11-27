import argparse
import csv

import numpy as np
# pip install scikit-learn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from scipy.sparse import vstack, csr_matrix


class Search:
    def __init__(self, path):
        with open(path, encoding='utf-8-sig', newline='') as f:
            self.rules = list(csv.DictReader(f))
        if not self.rules:
            raise ValueError('CSV contains no rules')
        self.docs = [r['description'] + ' ' + r['section'] for r in self.rules]
        self.word = TfidfVectorizer(ngram_range=(1, 2), stop_words='english')
        self.char = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5))
        self.words = self.word.fit_transform(self.docs)
        self.chars = self.char.fit_transform(self.docs)
        self.sections = sorted({r['section'] for r in self.rules})
        self.groups = np.array([self.sections.index(r['section']) for r in self.rules])

        self.categories = normalize(vstack([
            csr_matrix(self.words[self.groups == i].mean(axis=0))
            for i in range(len(self.sections))]))

    def search(self, query, limit=10):
        query = query.strip()
        if not query:
            return []
        q = self.word.transform([query])
        word = (self.words @ q.T).toarray().ravel()
        char = (self.chars @ self.char.transform([query]).T).toarray().ravel()
        category = (self.categories @ q.T).toarray().ravel()[self.groups]
        scores = .55 * word + .30 * char + .15 * category
        for i, rule in enumerate(self.rules):
            if query.casefold() == rule['rule_id'].casefold():
                scores[i] = 1.0
            elif rule['rule_id'].casefold().startswith(query.casefold()):
                scores[i] = max(scores[i], 0.8)
        return [(float(scores[i]), self.rules[i]) for i in
                np.argsort(-scores)[:limit] if scores[i] > 0]


def create_app(search):
    from flask import Flask, request, render_template_string, jsonify
    app = Flask(__name__)

    @app.get('/search')
    def api_search():
        return jsonify([dict(rule, score=score) for score, rule in
                        search.search(request.args.get('q', ''), 20)])

    @app.get('/')
    def index():
        q = request.args.get('q', '')
        # AI baby
        return render_template_string('''<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>DTEG search</title><style>
body{font:16px system-ui;margin:32px auto;padding:0 3%;}
input{font:inherit;width:100%;box-sizing:border-box;padding:8px}
article{border-bottom:1px solid #ccc;padding:12px 0}small{color:#666}
</style></head><body><h1>DTEG rule search</h1>
<form id="search-form"><input id="query" name="q" value="{{ q }}" placeholder="Search rules" autofocus></form>
<div id="results">{% for score, r in results %}<article><b>{{ r.rule_id }}</b> {{ r.section }}
<small> ({{ '%.3f'|format(score) }})</small><p>{{ r.description }}</p></article>
{% else %}{% if q %}<p>No matches.</p>{% endif %}{% endfor %}
</div>
<script>
const input = document.getElementById('query');
const results = document.getElementById('results');
let timer, controller, version = 0;
async function update(v) {
    controller = new AbortController();
    try {
        const response = await fetch('/search?q=' + encodeURIComponent(input.value),
                                     {signal: controller.signal});
        if (!response.ok) throw new Error('Search failed');
        const rules = await response.json();
        if (v !== version) return;
        results.replaceChildren();
        for (const rule of rules) {
            const article = document.createElement('article');
            const title = document.createElement('b');
            title.textContent = rule.rule_id;
            const score = document.createElement('small');
            score.textContent = ' (' + rule.score.toFixed(3) + ')';
            const description = document.createElement('p');
            description.textContent = rule.description;
            article.append(title, ' ' + rule.section, score, description);
            results.append(article);
        }
        if (!rules.length && input.value.trim()) results.textContent = 'No matches.';
    } catch (error) {
        if (error.name !== 'AbortError' && v === version)
            results.textContent = 'Search failed. Try again.';
    }
}
function schedule(delay) {
    clearTimeout(timer);
    if (controller) controller.abort();
    const v = ++version;
    if (!input.value.trim()) { results.replaceChildren(); return; }
    timer = setTimeout(() => update(v), delay);
}
input.addEventListener('input', () => schedule(150));
document.getElementById('search-form').addEventListener('submit', event => {
    event.preventDefault();
    schedule(0);
});
</script></body></html>''', q=q, results=search.search(q, 20))

    return app


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('csv', nargs='?', default='rules.csv')
    cli.add_argument('--web', action='store_true')
    args = cli.parse_args()
    index = Search(args.csv)
    if args.web:
        create_app(index).run(host='127.0.0.1', port=5000)
    else:
        while True:
            try:
                query = input('Search: ').strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not query:
                break
            for score, rule in index.search(query):
                print(f'{score:.3f} | {rule["rule_id"]} | {rule["section"]}')
                print(rule['description'], end='\n\n')
