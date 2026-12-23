"""Keep the same L2 regularization across supported scikit-learn APIs."""
from inspect import signature


def make_logistic_regression(*, C: float, **kwargs):
    from sklearn.linear_model import LogisticRegression

    if 'alpha' in signature(LogisticRegression).parameters:
        return LogisticRegression(alpha=1 / C, **kwargs)
    return LogisticRegression(C=C, **kwargs)
