"""Optional, local text classifier. No sklearn dependency at inference time.

Only offline training writes artifacts. JSON contains numeric weights, not executable code.
"""
import json
import logging
import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.constants.categories import category_allowed

MODEL_DIR = Path(__file__).resolve().parents[2] / 'category_models'
VERSION = 1
MIN_PROBABILITY = 0.65
MIN_MARGIN = 0.15
MAX_BYTES = 20_000_000
LOG = logging.getLogger(__name__)
NOISE = set('UPI DR CR NEFT IMPS RTGS TFR TRF TO FROM BY PAYMENT PAID VIA REF TXN TRANSFER'.split())


def words(text):
    return [w for w in re.findall(r'[A-Z]+', (text or '')[:1000].upper())
            if len(w) >= 2 and w not in NOISE]


def features(text):
    tokens = words(text)
    counts = Counter('w:' + w for w in tokens)
    for w in tokens:
        padded = ' ' + w + ' '
        for n in (3, 4):
            counts.update('c:' + padded[i:i+n] for i in range(len(padded)-n+1))
    return counts


def model_path(user_id=None):
    directory = Path(os.environ.get('CATEGORY_MODEL_DIR', str(MODEL_DIR)))
    return directory / ('starter.json' if user_id is None else f'user_{int(user_id)}.json')


def _predict(model, description, direction):
    block = model['directions'].get(direction)
    if not block:
        return None
    labels = block['labels']
    if len(labels) < 2 or not all(category_allowed(c, direction) for c in labels):
        return None
    vocab = block['vocab']
    counts = features(description)
    # An unknown personal name with only coincidental character overlap is not enough.
    if not any(k.startswith('w:') and k in vocab for k in counts):
        return None
    values = [(vocab[k], (1 + math.log(v)) * block['idf'][vocab[k]])
              for k, v in counts.items() if k in vocab]
    norm = math.sqrt(sum(v*v for _, v in values))
    if not norm:
        return None
    scores = [b + sum(w[i]*v/norm for i,v in values)
              for w,b in zip(block['coef'], block['intercept'])]
    if len(labels) == 2 and len(scores) == 1:
        # sklearn binary logistic regression uses one logit for classes_[1].
        scores = [0.0, scores[0]]
    if len(scores) != len(labels) or not all(math.isfinite(s) for s in scores):
        return None
    peak = max(scores)
    exp = [math.exp(s-peak) for s in scores]
    total = sum(exp)
    ranked = sorted(range(len(labels)), key=lambda i: exp[i], reverse=True)
    best, second = ranked[:2]
    probability = exp[best]/total
    if probability < MIN_PROBABILITY or (exp[best]-exp[second])/total < MIN_MARGIN:
        return None
    return labels[best], probability


@lru_cache(maxsize=32)
def _load(path, stamp, size, owner):
    if size > MAX_BYTES:
        raise ValueError('model file too large')
    with open(path, encoding='utf-8') as f:
        model = json.load(f)
    if model['version'] != VERSION or model['owner'] != owner:
        raise ValueError('model version or owner mismatch')
    if not isinstance(model['directions'], dict):
        raise ValueError('invalid model')
    return model


def predictor_for_user(user_id):
    """Load this user's model and optional non-personal starter; never another user's model."""
    models = []
    for owner in (int(user_id), None):
        path = model_path(owner)
        try:
            stat = path.stat()
            model = _load(str(path.resolve()), stat.st_mtime_ns, stat.st_size, owner)
            models.append((model, 'personal' if owner is not None else 'starter'))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            LOG.warning('Ignoring unavailable or invalid category model (%s)', 'personal' if owner is not None else 'starter')
    if not models:
        return None

    def predict(description, direction):
        if direction not in ('Income', 'Expense'):
            return None
        for model, kind in models:
            try:
                result = _predict(model, description, direction)
                if result:
                    category, score = result
                    return category, score, kind
            except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError):
                LOG.warning('Ignoring invalid category model prediction')
        return None
    return predict
