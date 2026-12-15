"""Rebuild the small offline model. Training only, no customer data."""

import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from catalog import CATALOG, norm

names, labels = [], []
for code, (name, units, synonyms) in CATALOG.items():
    for term in [name, *synonyms.split("|")]:
        names.append(norm(term))
        labels.append(code)

clf = make_pipeline(
    TfidfVectorizer(analyzer="char", ngram_range=(1, 3), sublinear_tf=True),
    LogisticRegression(alpha=1 / 15, max_iter=400, random_state=7),
).fit(names, labels)

vec, reg = clf.steps[0][1], clf.steps[1][1]
model = dict(
    vocab=vec.get_feature_names_out().tolist(),
    idf=vec.idf_.tolist(),
    labels=reg.classes_.tolist(),
    weights=reg.coef_.tolist(),
    bias=reg.intercept_.tolist(),
)
Path(__file__).with_name("model.json").write_text(
    json.dumps(model, ensure_ascii=False), encoding="utf8"
)

from engine import scores

for word, expected in zip(
    names + ["燕尾夹25mm", "水笔黑色", "电脑", "复印纸2", "A4纸纸纸"],
    clf.predict_proba(
        names + ["燕尾夹25mm", "水笔黑色", "电脑", "复印纸2", "A4纸纸纸"]
    ),
):
    assert max(abs(a - b) for a, b in zip(expected, scores(norm(word)))) < 1e-8
print("Export and score parity OK", len(names), "training examples")
