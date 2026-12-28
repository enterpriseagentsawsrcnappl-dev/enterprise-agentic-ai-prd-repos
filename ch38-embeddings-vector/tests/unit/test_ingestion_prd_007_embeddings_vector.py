from agentic.embeddings.embeddings import LocalHashEmbedder, vector_literal




def test_local_embedder_dimensions_norm_and_determinism():
    emb = LocalHashEmbedder(1536)
    a = emb.embed_query("paid time off accrual")
    b = emb.embed_query("paid time off accrual")
    assert len(a) == 1536
    assert a == b
    assert abs(sum(x * x for x in a) - 1.0) < 1e-6


def test_local_embedder_similarity_orders_related_text_first():
    emb = LocalHashEmbedder(1536)
    q = emb.embed_query("meal allowance travel cap")
    related = emb.embed_query("Meal allowance during travel is capped at 75 USD per day.")
    unrelated = emb.embed_query("Badge replacement costs fifteen dollars.")
    dot = lambda x, y: sum(i * j for i, j in zip(x, y))  # noqa: E731
    assert dot(q, related) > dot(q, unrelated)


def test_vector_literal_format():
    assert vector_literal([0.5, -1.0]).startswith("[0.50000000,-1.00000000")

