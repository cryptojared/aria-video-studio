"""
UGC delivery pipeline HTTP surface.

Same JSON contract as scripts/ugc_*.py (aria.ugc.v1). Internal: these routes
are unauthenticated so an orchestration agent on the same host can POST a job.
Do not expose them on the public internet without a gate.
"""
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from ugc_contract import CONTRACT_SPEC, http_status
from ugc_ingest import run as ingest_run
from ugc_orient import run as orient_run
from ugc_organize import run as organize_run
from ugc_pipeline import run as pipeline_run
from ugc_roughcut import run as roughcut_run

router = APIRouter()


def _respond(result: dict) -> JSONResponse:
    return JSONResponse(status_code=http_status(result), content=result)


@router.get("/contract")
def get_contract():
    """Machine-readable contract for ugcmp_aria."""
    return CONTRACT_SPEC


@router.post("/ingest")
def ingest(payload: dict = Body(...)):
    return _respond(ingest_run(payload))


@router.post("/orient")
def orient(payload: dict = Body(...)):
    return _respond(orient_run(payload))


@router.post("/organize")
def organize(payload: dict = Body(...)):
    return _respond(organize_run(payload))


@router.post("/roughcut")
def roughcut(payload: dict = Body(...)):
    return _respond(roughcut_run(payload))


@router.post("/run")
def run_pipeline(payload: dict = Body(...)):
    return _respond(pipeline_run(payload))
