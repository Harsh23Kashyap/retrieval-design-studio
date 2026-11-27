"""Small exhaustive lexical retrieval grammar; no upstream demo code is used."""

from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
import heapq
import math
import pickle
import re

TOKEN = re.compile(r"\w+", re.UNICODE)


def tokens(text):
    return TOKEN.findall(text.lower())


@dataclass(frozen=True)
class Design:
    ranker: str
    chunk: int
    depth: int
    cache: int

    @property
    def index_id(self):
        return f"{self.ranker}-{'whole' if not self.chunk else self.chunk}"

    @property
    def id(self):
        return f"{self.index_id}-k{self.depth}-{'lru128' if self.cache else 'off'}"


DESIGNS = tuple(Design(r, c, k, cache) for r in ("bm25", "tfidf")
                for c in (0, 128, 64) for k in (5, 10) for cache in (0, 128))


class Index:
    def __init__(self, corpus, ranker, chunk):
        self.ranker, self.chunk = ranker, chunk
        self.doc_ids = sorted(corpus)
        self.unit_docs, bags = [], []
        for document in self.doc_ids:
            row = corpus[document]
            title, abstract = tokens(row["title"]), tokens(row["text"])
            pieces = ([abstract] if not chunk else
                      [abstract[i:i + chunk] for i in range(0, len(abstract), chunk)]) or [[]]
            for piece in pieces:
                self.unit_docs.append(document)
                bags.append(Counter(title + piece))
        self.n = len(bags)
        lengths = [sum(bag.values()) for bag in bags]
        average = sum(lengths) / self.n if self.n else 1
        df = Counter(term for bag in bags for term in bag)
        self.idf = {term: math.log((1 + self.n) / (1 + count)) + 1
                    for term, count in df.items()}
        self.postings = defaultdict(list)
        for unit, bag in enumerate(bags):
            if ranker == "tfidf":
                weights = {term: (1 + math.log(count)) * self.idf[term]
                           for term, count in bag.items()}
                norm = math.sqrt(sum(value * value for value in weights.values())) or 1
                for term, value in weights.items():
                    self.postings[term].append((unit, value / norm))
            elif ranker == "bm25":
                for term, count in bag.items():
                    idf = math.log(1 + (self.n - df[term] + .5) / (df[term] + .5))
                    value = idf * count * 2.2 / (count + 1.2 * (.25 + .75 * lengths[unit] / average))
                    self.postings[term].append((unit, value))
            else:
                raise ValueError(f"Unknown ranker {ranker}")
        self.postings = dict(self.postings)

    def features(self, query):
        words = tokens(query)
        lengths = [len(self.postings.get(term, ())) for term in set(words)]
        return [1.0, math.log1p(len(words)), math.log1p(len(set(words))),
                math.log1p(sum(lengths)), math.log1p(max(lengths, default=0))]

    def search(self, query, depth=10):
        counts = Counter(tokens(query))
        if self.ranker == "tfidf":
            weights = {term: (1 + math.log(count)) * self.idf.get(term, math.log(1 + self.n) + 1)
                       for term, count in counts.items()}
            norm = math.sqrt(sum(value * value for value in weights.values())) or 1
            weights = {term: value / norm for term, value in weights.items()}
        else:
            weights = counts
        scores = defaultdict(float)
        for term, query_weight in weights.items():
            for unit, weight in self.postings.get(term, ()):
                scores[unit] += query_weight * weight
        documents = {}
        for unit, score in scores.items():
            document = self.unit_docs[unit]
            if score > documents.get(document, 0):
                documents[document] = score
        return tuple(heapq.nsmallest(depth, documents.items(), key=lambda row: (-row[1], row[0])))

    def artifact_bytes(self):
        return len(pickle.dumps(self, protocol=5))


class Retriever:
    def __init__(self, index, depth, capacity):
        self.index, self.depth, self.capacity = index, depth, capacity
        self.cache = OrderedDict()
        self.last_hit = False

    def search(self, query):
        self.last_hit = bool(self.capacity and query in self.cache)
        if self.last_hit:
            self.cache.move_to_end(query)
            return self.cache[query]
        result = self.index.search(query, self.depth)
        if self.capacity:
            self.cache[query] = result
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)
        return result


def recall(ranking, relevant):
    return sum(document in relevant for document, _ in ranking) / len(relevant) if relevant else 0.0


def ndcg(ranking, relevant, depth):
    dcg = sum(1 / math.log2(i + 2) for i, (document, _) in enumerate(ranking) if document in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), depth)))
    return dcg / ideal if ideal else 0.0
