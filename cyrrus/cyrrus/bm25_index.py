"""
Per-session inverted index for BM25 fact ranking.

Replicates the scoring of bm25.BM25Ranker/bm25_rank_facts EXACTLY (same
parameters, same document construction, same float operation order, same
tie-breaking) but accumulates scores only over the postings of the query
terms, using an inverted index. This keeps retrieval proportional to the
matched postings rather than the whole corpus while guaranteeing identical
rankings.

Standard library only, Python 3.9 compatible.
"""
import heapq
import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

from .bm25 import _expand_keyword_with_aliases, _select_query_terms

_DROP_CAP = 100
_TRACE_CAP = 100


def _tokenize(text: str) -> List[str]:
    if not text:
        return []
    return re.findall(r"\w+", text.lower())


class SessionFactIndex:
    """Inverted index over one session's active facts.

    Built from the same (keyword, value, tokens) rows that
    retrieve_current(limit=None) returns; ranking matches bm25_rank_facts
    on those rows bit-for-bit.
    """

    def __init__(
        self,
        facts: Sequence[Tuple[str, str, int]],
        k1: float = 1.5,
        b: float = 0.75,
        epsilon: float = 0.25,
    ):
        self.k1 = k1
        self.b = b
        self.epsilon = epsilon
        # Facts may carry a 4th element: last_accessed (epoch seconds). Rows
        # without one are treated as always fresh (fail-open).
        self.facts = []
        self.accessed: List[Optional[float]] = []
        self.kw_index: Dict[str, int] = {}
        for pos, f in enumerate(facts):
            self.facts.append((f[0], f[1], f[2]))
            self.accessed.append(f[3] if len(f) > 3 else None)
            self.kw_index[f[0]] = pos
        self.corpus_size = len(self.facts)

        # Per-doc term frequencies are transient (built once to populate the
        # inverted index, then discarded); only the postings, df and the
        # length-normalization term are retained. doc order = facts order,
        # which is retrieve_current's ORDER BY last_accessed DESC — the same
        # order bm25_rank_facts would see, so tie-breaking matches.
        # term -> [(doc_idx, freq)] with doc_idx ascending
        self.postings: Dict[str, List[Tuple[int, int]]] = {}
        self.df: Dict[str, int] = {}
        doc_lengths: List[int] = []

        for idx, (kw, val, _tok) in enumerate(self.facts):
            kw_expanded = _expand_keyword_with_aliases(kw)
            doc = f"{kw_expanded} : {val}" if val else kw_expanded
            toks = _tokenize(doc)
            doc_lengths.append(len(toks))
            freqs: Dict[str, int] = {}
            for t in toks:
                freqs[t] = freqs.get(t, 0) + 1
            for t, f in freqs.items():
                self.df[t] = self.df.get(t, 0) + 1
                self.postings.setdefault(t, []).append((idx, f))

        if self.corpus_size == 0:
            self.avgdl = 0.0
            self.idf: Dict[str, float] = {}
            self.avg_idf = 0.0
            self.doc_norm: List[float] = []
            return

        self.avgdl = sum(doc_lengths) / self.corpus_size
        self.idf = {
            term: math.log((self.corpus_size - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in self.df.items()
        }
        idf_sum = sum(self.idf.values())
        self.avg_idf = idf_sum / len(self.idf) if self.idf else 0.0

        # Precomputed length-normalization term: k1 * (1 - b + b * dl/avgdl).
        # Identical expression to BM25Ranker._score_term's denominator part.
        self.doc_norm = [
            self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl if self.avgdl > 0 else 0.0))
            for dl in doc_lengths
        ]

    def rank(
        self,
        user_input: str,
        limit: int = 3,
        score_threshold: float = 0.0,
        explain: bool = False,
        max_df_fraction: float = 0.5,
        remove_stopwords: bool = True,
        with_terms: bool = False,
        min_accessed: Optional[float] = None,
    ):
        """Rank facts against user_input.

        Returns (ranked, dropped) where ranked is a list of
        (score, keyword, value, tokens) and dropped is a capped list of
        {"key": kw, "reason": ...} for facts not included.

        ``min_accessed`` is an epoch-seconds cutoff for topic expiry (M3.5):
        facts whose last_accessed is older are excluded from ranking even
        when they match, and surfaced with reason "expired" instead of
        silently disappearing. Facts without a timestamp are never expired.

        With ``explain=True`` a third list is returned: ranked candidates in
        score order as (score, keyword, value, tokens, included,
        dropped_reason), capped at limit + 100.  The first ``limit`` entries
        are included; the rest were ranked below the injection cap.

        Query terms present in at least ``max_df_fraction`` of the session's
        facts are ignored (unless every term would be removed) and stopwords
        are dropped.  ``with_terms=True`` adds match metadata.
        """
        if self.corpus_size == 0:
            meta = {
                "query_terms": _tokenize(user_input),
                "selected_terms": [],
                "stopword_terms": [],
                "high_df_terms": [],
                "matched_terms": [],
                "fallback_all_terms": False,
                "max_df_fraction": max_df_fraction,
            }
            if explain and with_terms:
                return [], [], [], meta
            if explain:
                return [], [], []
            if with_terms:
                return [], [], meta
            return [], []

        raw_terms = _tokenize(user_input)
        query_terms, stopwords, high_df, fallback = _select_query_terms(
            raw_terms,
            self.df,
            self.corpus_size,
            max_df_fraction=max_df_fraction,
            remove_stopwords=remove_stopwords,
        )
        meta = {
            "query_terms": raw_terms,
            "selected_terms": query_terms,
            "stopword_terms": stopwords,
            "high_df_terms": high_df,
            "matched_terms": [
                t for t in query_terms if self.postings.get(t)
            ],
            "fallback_all_terms": fallback,
            "max_df_fraction": max_df_fraction,
        }

        # Term-oriented accumulation over postings into a flat array. Every
        # document receives a score (0.0 when no query term matches), so a
        # negative score_threshold naturally admits zero-score docs while a
        # non-negative one excludes them — identical to BM25Ranker.score_query
        # for both signs. Query-term order is preserved per document and
        # unseen terms contribute exactly 0.0, so per-doc float sums are
        # bit-identical to BM25Ranker.score_query.
        acc = [0.0] * self.corpus_size
        postings = self.postings
        doc_norm = self.doc_norm
        idf = self.idf
        k1p1 = self.k1 + 1.0
        for t in query_terms:
            plist = postings.get(t)
            if plist is None:
                continue
            t_idf = idf[t]
            for idx, f in plist:
                acc[idx] += t_idf * f * k1p1 / (f + doc_norm[idx])
        filtered = [
            (idx, s) for idx, s in enumerate(acc) if s > score_threshold
        ]
        expired_scored: List[Tuple[int, float]] = []
        if min_accessed is not None:
            accessed = self.accessed
            still_active = []
            for idx, s in filtered:
                seen = accessed[idx]
                if seen is None or seen >= min_accessed:
                    still_active.append((idx, s))
                else:
                    expired_scored.append((idx, s))
            filtered = still_active
        expired_idx = {idx for idx, _s in expired_scored}

        # Deterministic tie-break: (score desc, keyword asc, doc index asc).
        # The keyword is the stable fact id, so the order is independent of
        # the row/recency order the index was built from. This mirrors
        # bm25_rank_facts exactly.
        #
        # DELIBERATE BEHAVIOR CHANGE: ties used to break by doc index (the
        # last_accessed DESC row order), so touch() could reorder ties and a
        # cached index would diverge from a fresh ranking.
        facts = self.facts

        def _key(item):
            idx, score = item
            return (-score, facts[idx][0], idx)

        take = limit + _TRACE_CAP if explain else limit
        if len(filtered) > take:
            top = heapq.nsmallest(take, filtered, key=_key)
        else:
            filtered.sort(key=_key)
            top = filtered

        ranked_out = []
        for idx, score in top[:limit]:
            kw, val, tok = self.facts[idx]
            ranked_out.append((score, kw, val, tok))

        included = {idx for idx, _ in top[:limit]}
        dropped = []
        for idx, (kw, _v, _t) in enumerate(self.facts):
            if idx in included:
                continue
            reason = "expired" if idx in expired_idx else "below threshold"
            dropped.append({"key": kw, "reason": reason})
            if len(dropped) >= _DROP_CAP:
                break
        if explain:
            explained = []
            for pos, (idx, score) in enumerate(top):
                kw, val, tok = self.facts[idx]
                if pos < limit:
                    explained.append((score, kw, val, tok, True, None))
                else:
                    explained.append(
                        (score, kw, val, tok, False, "below_limit")
                    )
            if expired_scored:
                for idx, score in expired_scored[:_TRACE_CAP]:
                    kw, val, tok = self.facts[idx]
                    explained.append(
                        (score, kw, val, tok, False, "expired")
                    )
                explained.sort(key=lambda e: -e[0])
            if with_terms:
                return ranked_out, dropped, explained, meta
            return ranked_out, dropped, explained
        if with_terms:
            return ranked_out, dropped, meta
        return ranked_out, dropped
