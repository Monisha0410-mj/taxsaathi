"""Calculator endpoints. Inputs are used for the calculation and thrown away: nothing is saved or written to a log."""

from dataclasses import fields
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import ConfigDict, Field, create_model

from src.api.auth import require_user
from src.tax_calculator.models import AGES, MAX_AMOUNT, PERIODS, RESIDENCY, TaxInputs
from src.tax_calculator.pdf_report import build_pdf
from src.tax_calculator.regime_comparison import compare
from src.tax_calculator.tax_explainer import CONSULT, ESTIMATE_NOTE, build_insights
from src.tax_calculator.tax_year_config import DEFAULT_YEAR, RULESETS, UNSUPPORTED_YEARS

router = APIRouter(prefix="/api/tax", dependencies=[Depends(require_user)])
NO_STORE = {"Cache-Control": "no-store"}


def _request_model():
    spec: dict[str, Any] = {}
    for f in fields(TaxInputs):
        if f.type is float:
            spec[f.name] = (float, Field(default=0.0, ge=0, le=MAX_AMOUNT, allow_inf_nan=False))
        elif f.type is bool:
            spec[f.name] = (bool, False)
        else:
            spec[f.name] = (str, Field(default=f.default, max_length=12))
    return create_model("TaxRequest", __config__=ConfigDict(extra="forbid"), **spec)


TaxRequest = _request_model()


def run(payload: Any) -> tuple[TaxInputs, dict[str, Any]]:
    inputs = TaxInputs.from_dict(payload.model_dump())
    try:
        result = compare(inputs)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return inputs, result


@router.get("/years")
def years() -> dict[str, Any]:
    return {
        "default": DEFAULT_YEAR, "ages": list(AGES), "residency": list(RESIDENCY), "periods": list(PERIODS),
        "years": [{"key": r.key, "label": r.label, "act": r.act, "verification": r.verification, "gains": bool(r.gains), "notes": list(r.notes)} for r in RULESETS.values()],
        "unsupported": UNSUPPORTED_YEARS,
    }


@router.post("/calculate")
def calculate(payload: TaxRequest) -> Response:  # type: ignore[valid-type]
    inputs, result = run(payload)
    result["insights"] = build_insights(inputs, result)
    result["estimate_note"], result["consult"] = ESTIMATE_NOTE, CONSULT
    import json
    return Response(json.dumps(result), media_type="application/json", headers=NO_STORE)


@router.post("/pdf")
def pdf(payload: TaxRequest) -> Response:  # type: ignore[valid-type]
    inputs, result = run(payload)
    headers = {**NO_STORE, "Content-Disposition": 'attachment; filename="taxsaathi-tax-estimate.pdf"'}
    return Response(build_pdf(inputs, result), media_type="application/pdf", headers=headers)
