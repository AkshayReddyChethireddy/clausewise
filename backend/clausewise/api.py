"""FastAPI app: upload contracts, browse clauses/terms/risks, search and ask with citations."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .analyze import analyze
from .ingest import UnsupportedFile, extract_text
from .models import Answer, ContractAnalysis, SearchHit
from .qa import LLMClient, answer
from .search import ClauseIndex
from .store import ContractStore

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=5, ge=1, le=20)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class ContractResponse(BaseModel):
    id: str
    filename: str
    analysis: ContractAnalysis


def create_app(store: Optional[ContractStore] = None, llm: Optional[LLMClient] = None,
               seed: Optional[bool] = None) -> FastAPI:
    store = store or ContractStore(os.getenv("CLAUSEWISE_DB", ":memory:"))
    llm = llm or LLMClient()
    app = FastAPI(title="ClauseWise", version="0.1.0",
                  description="Contract intelligence with grounded extraction, risk rules and cited search.")
    app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
                       allow_methods=["*"], allow_headers=["*"])

    if seed if seed is not None else os.getenv("CLAUSEWISE_SEED", "1") == "1":
        if not store.all_ids():
            for path in sorted(SAMPLES_DIR.glob("*.txt")):
                text = extract_text(path.name, path.read_bytes())
                store.add(path.name, text, analyze(text))

    def load(cid: str):
        found = store.get(cid)
        if not found:
            raise HTTPException(404, f"contract {cid} not found")
        return found

    @app.get("/api/health")
    def health():
        return {"status": "ok", "llm": llm.enabled}

    @app.post("/api/contracts", response_model=ContractResponse, status_code=201)
    async def upload(file: UploadFile = File(...)):
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "file larger than 5 MB")
        try:
            text = extract_text(file.filename or "upload.txt", data)
        except UnsupportedFile as e:
            raise HTTPException(415, str(e))
        if len(text.strip()) < 50:
            raise HTTPException(422, "no readable text found in the file")
        result = analyze(text)
        cid = store.add(file.filename or "upload.txt", text, result)
        return ContractResponse(id=cid, filename=file.filename or "upload.txt", analysis=result)

    @app.get("/api/contracts")
    def list_contracts():
        return store.list()

    @app.get("/api/contracts/{cid}", response_model=ContractResponse)
    def get_contract(cid: str):
        filename, _, result = load(cid)
        return ContractResponse(id=cid, filename=filename, analysis=result)

    @app.delete("/api/contracts/{cid}", status_code=204)
    def delete_contract(cid: str):
        if not store.delete(cid):
            raise HTTPException(404, f"contract {cid} not found")

    @app.post("/api/contracts/{cid}/search", response_model=list[SearchHit])
    def search_contract(cid: str, req: SearchRequest):
        _, _, result = load(cid)
        return [h.model_copy(update={"contract_id": cid}) for h in ClauseIndex(result.clauses).search(req.query, req.k)]

    @app.post("/api/search", response_model=list[SearchHit])
    def search_all(req: SearchRequest):
        hits: list[SearchHit] = []
        for cid in store.all_ids():
            _, _, result = store.get(cid)
            hits += [h.model_copy(update={"contract_id": cid}) for h in ClauseIndex(result.clauses).search(req.query, 3)]
        return sorted(hits, key=lambda h: h.score, reverse=True)[: req.k]

    @app.post("/api/contracts/{cid}/ask", response_model=Answer)
    def ask(cid: str, req: AskRequest):
        _, _, result = load(cid)
        return answer(req.question, result.clauses, llm)

    # Serve the built React app (frontend/dist) from the same origin when it is present.
    dist = Path(os.getenv("CLAUSEWISE_FRONTEND", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
    if dist.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()
