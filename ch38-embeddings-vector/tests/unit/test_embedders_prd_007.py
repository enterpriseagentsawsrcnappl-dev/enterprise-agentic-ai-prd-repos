import math
import sys
import types

import pytest

from agentic.core.config import Settings
from agentic.embeddings import embeddings as emb_mod
from agentic.embeddings.embeddings import (
    AzureOpenAIEmbedder,
    LocalHashEmbedder,
    build_embedder,
    embedder_model_name,
    vector_literal,
)


def _settings(**overrides):
    base = dict(_env_file=None)
    base.update(overrides)
    return Settings(**base)


def test_embed_documents_returns_one_vector_per_text_in_order():
    emb = LocalHashEmbedder(64)
    texts = ["alpha beta", "gamma delta", "alpha beta"]
    vectors = emb.embed_documents(texts)
    assert len(vectors) == 3
    assert vectors[0] == vectors[2]
    assert vectors[0] == emb.embed_query("alpha beta")
    assert vectors[0] != vectors[1]


def test_empty_text_yields_zero_vector_not_division_error():
    emb = LocalHashEmbedder(16)
    vec = emb.embed_query("the a an of")  # all stop words -> no features
    assert vec == [0.0] * 16


def test_stop_words_do_not_change_the_embedding():
    emb = LocalHashEmbedder(256)
    assert emb.embed_query("policy of the company") == emb.embed_query("policy company")


def test_case_and_punctuation_are_normalised():
    emb = LocalHashEmbedder(256)
    assert emb.embed_query("Meal, ALLOWANCE!") == emb.embed_query("meal allowance")


def test_features_include_unigram_counts_and_bigrams():
    feats = LocalHashEmbedder(8)._features("Travel travel, policy")
    assert feats["travel"] == 2
    assert feats["policy"] == 1
    assert feats["travel_travel"] == 1
    assert feats["travel_policy"] == 1


def test_default_dimensions_is_1536():
    assert LocalHashEmbedder().dimensions == 1536
    assert len(LocalHashEmbedder().embed_query("x y")) == 1536


def test_model_name_and_build_for_local_provider():
    s = _settings(embedding_provider="local_hash", embedding_dimensions=32)
    emb = build_embedder(s)
    assert isinstance(emb, LocalHashEmbedder)
    assert emb.dimensions == 32
    assert embedder_model_name(emb) == "local-hash-v1"


def test_model_name_falls_back_to_class_name():
    class Plain:
        pass

    assert embedder_model_name(Plain()) == "Plain"


class _FakeAzureClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def embed_documents(self, texts):
        return [[float(len(t))] for t in texts]

    def embed_query(self, text):
        return [float(len(text)), 0.5]


@pytest.fixture
def fake_azure(monkeypatch):
    module = types.ModuleType("langchain_openai")
    module.AzureOpenAIEmbeddings = _FakeAzureClient
    monkeypatch.setitem(sys.modules, "langchain_openai", module)
    return module


def _azure_settings(**overrides):
    base = dict(
        embedding_provider="azure_openai",
        azure_openai_endpoint="https://example.openai.azure.com",
        azure_openai_api_key="key-123",
        azure_openai_embedding_deployment="emb-deploy",
        azure_openai_api_version="2024-10-21",
        embedding_dimensions=1536,
    )
    base.update(overrides)
    return _settings(**base)


def test_azure_embedder_passes_deployment_and_secret_to_client(fake_azure):
    emb = AzureOpenAIEmbedder(_azure_settings())
    kwargs = emb._client.kwargs
    assert kwargs["azure_endpoint"] == "https://example.openai.azure.com"
    assert kwargs["api_key"] == "key-123"
    assert kwargs["api_version"] == "2024-10-21"
    assert kwargs["azure_deployment"] == "emb-deploy"
    assert kwargs["dimensions"] == 1536
    assert kwargs["max_retries"] == 2
    assert kwargs["timeout"] == 20
    assert emb.model_name == "emb-deploy"
    assert emb.dimensions == 1536


def test_azure_embedder_delegates_embedding_calls(fake_azure):
    emb = AzureOpenAIEmbedder(_azure_settings())
    assert emb.embed_documents(["ab", "c"]) == [[2.0], [1.0]]
    assert emb.embed_query("abc") == [3.0, 0.5]


def test_build_embedder_selects_azure_when_configured(fake_azure):
    emb = build_embedder(_azure_settings())
    assert isinstance(emb, AzureOpenAIEmbedder)
    assert embedder_model_name(emb) == "emb-deploy"


@pytest.mark.parametrize(
    "overrides",
    [
        {"azure_openai_endpoint": None},
        {"azure_openai_api_key": None},
    ],
)
def test_azure_embedder_requires_endpoint_and_key(fake_azure, overrides):
    with pytest.raises(RuntimeError, match="requires AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY"):
        AzureOpenAIEmbedder(_azure_settings(**overrides))


def test_vector_literal_has_eight_decimals_and_no_spaces():
    assert vector_literal([1.0, 0.123456789]) == "[1.00000000,0.12345679]"
    assert " " not in vector_literal([0.1, 0.2, 0.3])


def test_vector_literal_empty_vector():
    assert vector_literal([]) == "[]"


def test_local_embedder_output_is_unit_length_for_nonempty_text():
    vec = LocalHashEmbedder(128).embed_documents(["quarterly revenue report"])[0]
    assert math.isclose(math.sqrt(sum(v * v for v in vec)), 1.0, rel_tol=1e-9)
