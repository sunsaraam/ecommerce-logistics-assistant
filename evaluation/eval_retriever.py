import json
import math
from retriever import retrieve_context

def dcg_at_k(relevances: list[float], k: int) -> float:
    return sum(rel / math.log2(idx + 2) for idx, rel in enumerate(relevances[:k]))

def evaluate(k: int = 3):
    with open("rag_eval_dataset.json", "r", encoding="utf-8") as f:
        dataset = json.load(f)

    hits, mrr_total, ndcg_total = 0, 0.0, 0.0
    details = []

    for row in dataset:
        q = row["query"]
        qrels = row["qrels"]
        retrieved = retrieve_context(q, top_k=k)
        retrieved_ids = [d["id"] for d in retrieved]

        # HitRate@K (нашёлся ли документ с оценкой 1.0 в топ-K)
        exact_ids = {doc_id for doc_id, rel in qrels.items() if rel >= 1.0}
        hit = 1 if any(doc_id in exact_ids for doc_id in retrieved_ids) else 0
        hits += hit

        # MRR (обратный ранг первого точного совпадения)
        rr = 0.0
        for rank, doc_id in enumerate(retrieved_ids, start=1):
            if doc_id in exact_ids:
                rr = 1.0 / rank
                break
        mrr_total += rr

        # nDCG@K (с учётом градации 1.0 и 0.5)
        rels = [qrels.get(doc_id, 0.0) for doc_id in retrieved_ids]
        ideal_rels = sorted(qrels.values(), reverse=True)
        idcg = dcg_at_k(ideal_rels, k)
        ndcg = (dcg_at_k(rels, k) / idcg) if idcg > 0 else 0.0
        ndcg_total += ndcg

        details.append({
            "query_id": row["query_id"],
            "query": q,
            "expected": qrels,
            "retrieved_top3": retrieved_ids,
            "hit_at_3": hit,
            "rr": round(rr, 4),
            "ndcg_at_3": round(ndcg, 4)
        })

    n = len(dataset)
    summary = {
        "k": k,
        "total_queries": n,
        "HitRate_at_3": round(hits / n, 4),
        "MRR": round(mrr_total / n, 4),
        "nDCG_at_3": round(ndcg_total / n, 4),
        "details": details
    }

    with open("rag_eval_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"Всего запросов: {n}")
    print(f"HitRate@3: {summary['HitRate_at_3']}")
    print(f"MRR:       {summary['MRR']}")
    print(f"nDCG@3:    {summary['nDCG_at_3']}")

if __name__ == "__main__":
    evaluate(k=3)
