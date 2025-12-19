from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from langchain.chains import RetrievalQA
from langchain.prompts import PromptTemplate
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_community.embeddings.fake import FakeEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_openai import ChatOpenAI, OpenAIEmbeddings


ALLOWED_EXTS = {".pdf", ".txt"}


@dataclass
class RagResult:
    answer: str
    sources: List[dict]
    timings_ms: dict


def _list_documents(docs_dir: Path) -> List[Path]:
    if not docs_dir.exists():
        return []
    paths: List[Path] = []
    for p in sorted(docs_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in ALLOWED_EXTS:
            paths.append(p)
    return paths


def _load_documents(paths: List[Path]):
    docs = []
    for path in paths:
        if path.suffix.lower() == ".pdf":
            loader = PyPDFLoader(str(path))
            docs.extend(loader.load())
        elif path.suffix.lower() == ".txt":
            loader = TextLoader(str(path), encoding="utf-8")
            docs.extend(loader.load())
    return docs


def _get_embeddings():
    # Real embeddings (best) when OPENAI_API_KEY is available.
    # If not set, fall back to FakeEmbeddings so the app can still run end-to-end.
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAIEmbeddings()
    return FakeEmbeddings(size=1536)


def build_or_load_vector_store(
    *,
    docs_dir: Path,
    index_dir: Path,
    chunk_size: int,
    chunk_overlap: int,
    force_rebuild: bool,
) -> Tuple[FAISS, dict]:
    timings = {}

    index_dir.mkdir(parents=True, exist_ok=True)
    faiss_marker = index_dir / "index.faiss"

    if faiss_marker.exists() and not force_rebuild:
        t0 = time.time()
        vs = FAISS.load_local(str(index_dir), _get_embeddings(), allow_dangerous_deserialization=True)
        timings["load_index_ms"] = int((time.time() - t0) * 1000)
        return vs, timings

    paths = _list_documents(docs_dir)
    if not paths:
        raise FileNotFoundError(f"No documents found in {docs_dir}")

    t0 = time.time()
    raw_docs = _load_documents(paths)
    timings["load_docs_ms"] = int((time.time() - t0) * 1000)

    t1 = time.time()
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = splitter.split_documents(raw_docs)
    timings["split_ms"] = int((time.time() - t1) * 1000)

    t2 = time.time()
    vs = FAISS.from_documents(chunks, _get_embeddings())
    timings["embed_and_index_ms"] = int((time.time() - t2) * 1000)

    t3 = time.time()
    vs.save_local(str(index_dir))
    timings["save_index_ms"] = int((time.time() - t3) * 1000)

    return vs, timings


def answer_question(
    *,
    question: str,
    docs_dir: Path,
    index_dir: Path,
    top_k: int,
    chunk_size: int,
    chunk_overlap: int,
    model_name: str,
) -> RagResult:
    timings = {}

    t0 = time.time()
    vs, index_timings = build_or_load_vector_store(
        docs_dir=docs_dir,
        index_dir=index_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        force_rebuild=False,
    )
    timings.update(index_timings)
    timings["vectorstore_ready_ms"] = int((time.time() - t0) * 1000)

    retriever = vs.as_retriever(search_kwargs={"k": top_k})

    prompt = PromptTemplate(
        input_variables=["context", "question"],
        template=(
            "You are an intelligent clinical query assistant. Use ONLY the provided context. "
            "If the context is insufficient, say you do not have enough evidence and ask a clarifying question.\n\n"
            "Return your response in this structure:\n"
            "1) Answer (2-6 sentences, concise, clinician-friendly)\n"
            "2) Evidence (bullet list with short quotes/paraphrases)\n"
            "3) Safety/limitations (1-3 bullets; include dose-check reminder if any medication is mentioned)\n\n"
            "Context:\n{context}\n\n"
            "Question: {question}\n"
        ),
    )

    llm = ChatOpenAI(model=model_name, temperature=0)

    qa = RetrievalQA.from_chain_type(
        llm=llm,
        chain_type="stuff",
        retriever=retriever,
        return_source_documents=True,
        chain_type_kwargs={"prompt": prompt},
    )

    t1 = time.time()
    out = qa({"query": question})
    timings["llm_ms"] = int((time.time() - t1) * 1000)

    source_docs = out.get("source_documents", [])
    sources = []
    for d in source_docs:
        meta = d.metadata or {}
        src = meta.get("source", "")
        try:
            src = Path(str(src)).name if src else ""
        except Exception:  # noqa: BLE001
            pass

        page = meta.get("page")
        if isinstance(page, int):
            page = page + 1
        sources.append(
            {
                "source": src,
                "page": page,
                "snippet": (d.page_content or "").strip()[:500],
            }
        )

    return RagResult(answer=out.get("result", ""), sources=sources, timings_ms=timings)
