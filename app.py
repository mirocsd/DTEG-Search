from pathlib import Path
from search_dteg import Search, create_app

app = create_app(Search(Path(__file__).with_name('rules.csv')))
