"""FastAPI scoring service entry point."""

import asyncio
import os
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from app.schemas import HealthResponse, ScoreRequest, ScoreResponse, ScoredItem, TrainResponse
from app.scoring import ModelRegistry, score_hybrid

MODEL_DIR = Path(os.getenv("MODEL_DIR", "models"))

app = FastAPI(title="Feed Ranking Scorer", version="0.1.0")

_registry = ModelRegistry.get()


@app.on_event("startup")
async def startup():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    loaded = _registry.load()
    if loaded:
        print(f"Model loaded: {_registry.version}")
    else:
        print("No model found at startup — will use fallback scoring until /train is called")


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        status="ok",
        model_loaded=_registry.loaded,
        model_version=_registry.version,
    )


@app.post("/score", response_model=ScoreResponse)
def score(request: ScoreRequest):
    if not request.candidates:
        return ScoreResponse(model_version="none", scores=[])

    registry = ModelRegistry.get()
    scored = score_hybrid(
        user_id=request.user_id,
        candidates=request.candidates,
        registry=registry,
    )
    scored_sorted = sorted(scored, key=lambda x: x.score, reverse=True)

    version = registry.version if registry.loaded else "popularity-recency-fallback"
    return ScoreResponse(model_version=version, scores=scored_sorted)


@app.post("/train", response_model=TrainResponse)
async def train():
    """Trigger async model training. Returns immediately with artifact path and metrics."""
    import subprocess

    script = Path(__file__).parent.parent / "training" / "train_embedding_model.py"
    if not script.exists():
        raise HTTPException(status_code=500, detail=f"Training script not found: {script}")

    env = os.environ.copy()
    env["MODEL_DIR"] = str(MODEL_DIR)

    proc = await asyncio.create_subprocess_exec(
        sys.executable, str(script),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout, stderr = await proc.communicate()

    if proc.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=f"Training failed: {stderr.decode()[-500:]}"
        )

    # Reload the newly trained model
    _registry.load()

    # Parse metrics from stdout (last line is JSON)
    import json
    metrics = {}
    for line in stdout.decode().splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                metrics = json.loads(line)
            except json.JSONDecodeError:
                pass

    return TrainResponse(
        model_version=_registry.version or "embedding-v1",
        artifact_path=str(MODEL_DIR / "embedding_ranker.pt"),
        metrics=metrics,
    )
