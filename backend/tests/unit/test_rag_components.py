"""Unit tests for prompt construction, citation verification, abstention, and eval metrics."""

from app.evaluation.metrics import mean_reciprocal_rank, ndcg_at_k, precision_at_k, recall_at_k
from app.rag.pipeline import resolve_citations
from app.rag.prompt_builder import build_grounded_prompt
from app.vectorstore.retrieval import RetrievedChunk


def _chunk(cid: str, content: str, page: int = 1) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=cid,
        document_id="doc_1",
        file_name="policy.pdf",
        page=page,
        section="Leave",
        content=content,
        score=0.9,
    )


def test_prompt_builder_deduplicates_and_enforces_token_budget():
    c1 = _chunk("c1", "A" * 800, page=1)
    c2 = _chunk("c2", "A" * 800, page=2)  # near-duplicate of c1
    c3 = _chunk("c3", "B" * 800, page=3)
    c4 = _chunk("c4", "C" * 800, page=4)

    pkg = build_grounded_prompt("What is A?", [c1, c2, c3, c4], max_context_tokens=450)
    assert "S1" in pkg.source_map
    assert len(pkg.source_map) == 2  # c2 deduplicated, c4 dropped over token budget
    assert "untrusted data" in pkg.system_prompt.lower()


def test_resolve_citations_discards_fabricated_source_ids():
    source_map = {"S1": _chunk("doc_1_chunk_0001", "Annual leave is 24 days.", page=4)}
    status, answer, sources = resolve_citations(
        "Employees get 24 days [S1] and free flights [S99].",
        source_map,
    )
    assert status == "answered"
    assert "[S1]" in answer
    assert "[S99]" not in answer
    assert len(sources) == 1
    assert sources[0].chunk_id == "doc_1_chunk_0001"
    assert sources[0].page == 4


def test_resolve_citations_handles_insufficient_evidence():
    source_map = {"S1": _chunk("doc_1_chunk_0001", "Annual leave is 24 days.")}
    status, answer, sources = resolve_citations(
        "INSUFFICIENT_EVIDENCE: The document does not mention dental coverage.",
        source_map,
    )
    assert status == "insufficient_evidence"
    assert "dental coverage" in answer
    assert sources == []


def test_resolve_citations_preserves_sources_on_partial_answer():
    source_map = {
        "S1": _chunk("doc_1_chunk_0001", "Projects include AI Mock Interview using FastAPI and React.", page=1)
    }
    status, answer, sources = resolve_citations(
        "INSUFFICIENT_EVIDENCE: Date of birth is missing. However, his project used FastAPI and React [S1].",
        source_map,
    )
    assert status == "answered"
    assert len(sources) == 1
    assert sources[0].source_id == "S1"
    assert "FastAPI" in answer


def test_evaluation_metrics_calculations():
    retrieved = ["c3", "c1", "c4", "c2", "c5"]
    relevant = ["c1", "c2"]
    assert precision_at_k(retrieved, relevant, k=5) == 0.4
    assert recall_at_k(retrieved, relevant, k=5) == 1.0
    assert mean_reciprocal_rank(retrieved, relevant) == 0.5
    assert 0.0 < ndcg_at_k(retrieved, relevant, k=5) <= 1.0
