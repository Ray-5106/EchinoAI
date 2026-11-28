"""Text/structured ML model: TF-IDF (words + char n-grams) + WHO sign vector -> logistic regression.
Gradient boosting or an ensemble can be swapped in later, as long as predict_logits() stays the same.
"""
import numpy as np
from scipy.sparse import hstack, csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.decomposition import TruncatedSVD

from .extract import extract_signs, sign_vector
from .rules import STAGES

S2I = {s: i for i, s in enumerate(STAGES)}


class TextStageModel:
    def __init__(self, C=4.0, svd_dim=48):
        self.word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, sublinear_tf=True, max_features=30000)
        self.clf = LogisticRegression(C=C, max_iter=3000)
        self.svd = TruncatedSVD(n_components=svd_dim, random_state=0)

    def _feats(self, texts, signs_list, fit=False):
        if fit:
            W, Ch = self.word.fit_transform(texts), self.char.fit_transform(texts)
        else:
            W, Ch = self.word.transform(texts), self.char.transform(texts)
        S = csr_matrix(np.array([sign_vector(s) for s in signs_list]) * 2.0)
        return hstack([W, Ch, S]).tocsr()

    def fit(self, texts, y, signs_list=None):
        signs_list = signs_list or [extract_signs(t) for t in texts]
        X = self._feats(texts, signs_list, fit=True)
        self.clf.fit(X, y)
        self.svd.fit(self.word.transform(texts))
        return self

    def predict_logits(self, texts, signs_list=None):
        signs_list = signs_list or [extract_signs(t) for t in texts]
        X = self._feats(texts, signs_list)
        logits = self.clf.decision_function(X)
        # ensure full STAGES column order even if a class was missing in training
        out = np.full((len(texts), len(STAGES)), -10.0)
        out[:, self.clf.classes_] = logits
        return out

    def embed(self, texts, signs_list=None):
        """Embedding for the Hopfield memory: semantic text summary (SVD) + interpretable sign vector."""
        signs_list = signs_list or [extract_signs(t) for t in texts]
        T = self.svd.transform(self.word.transform(texts))
        T = T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
        S = np.array([sign_vector(s) for s in signs_list])
        S = S / np.maximum(np.linalg.norm(S, axis=1, keepdims=True), 1e-9)
        return np.hstack([T * 0.6, S * 1.0])
