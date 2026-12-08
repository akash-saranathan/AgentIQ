"""Tab 6 and Tab 7 APIs: pre-production readiness and simulated production monitoring, both computed from stored
evaluations, with their failure drill-downs."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.app.analytics import monitoring as mon
from backend.app.analytics import readiness as rd
from backend.app.analytics.seed_preprod import seed_preprod
from backend.app.analytics.seed_production import seed_production
from backend.app.analytics.reevaluate import reevaluate_seeded, version_status
from backend.app.evaluation.rubric import METRICS
from backend.app.storage.db import connect
from backend.app.versions import AGENT_VERSION

router = APIRouter(prefix="/api/analytics")

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_METRIC_KEYS = {key for key, *_ in METRICS}


def _error(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": code, "message": message})


def _filters(source: str, scenario: str | None, cohort: str | None, date_from: str | None, date_to: str | None,
             rubric_version: str | None) -> rd.Filters:
    if source not in (*rd.SOURCES, "all"):
        raise _error("FILTER_INVALID", "Source must be seeded, executed or all.")
    if cohort and cohort not in rd.COHORTS:
        raise _error("FILTER_INVALID", "Cohort must be normal or abnormal.")
    for value in (date_from, date_to):
        if value and not _DATE.match(value):
            raise _error("FILTER_INVALID", "Dates must be written as YYYY-MM-DD.")
    if date_from and date_to and date_from > date_to:
        raise _error("FILTER_INVALID", "The start date is after the end date.")
    return rd.Filters(source=source, scenario_id=scenario or None, cohort=cohort or None, date_from=date_from or None,
                      date_to=date_to or None, rubric_version=rubric_version or None)


def _versions(conn: Any, candidate: str | None, baseline: str | None) -> tuple[str | None, str | None]:
    """Default candidate: the current release if it has data, else the latest label. Default baseline: the
    release before the candidate."""
    known = rd.options(conn)["agent_versions"]
    if not candidate:
        candidate = AGENT_VERSION if AGENT_VERSION in known else (known[-1] if known else None)
    if baseline is None:
        earlier = [v for v in known if candidate is None or v < candidate]
        baseline = earlier[-1] if earlier else None
    return candidate, (baseline or None)


@router.post("/preprod/seed")
def seed(request: Request) -> dict[str, Any]:
    """Build the illustrative pre-production dataset if any of it is missing. Idempotent."""
    conn = connect(request.app.state.settings.database_path)
    try:
        built = seed_preprod(conn)
        total = conn.execute("SELECT COUNT(*) FROM analytics_cases WHERE source = 'seeded' AND environment = 'preprod'"
                             ).fetchone()[0]
        return {"built": built, "seeded_conversations": total}
    finally:
        conn.close()


@router.get("/preprod")
def preprod(request: Request, candidate: str | None = None, baseline: str | None = None, source: str = "seeded",
            scenario: str | None = None, cohort: str | None = None, date_from: str | None = None,
            date_to: str | None = None, rubric_version: str | None = None) -> dict[str, Any]:
    f = _filters(source, scenario, cohort, date_from, date_to, rubric_version)
    conn = connect(request.app.state.settings.database_path)
    try:
        cand, base = _versions(conn, candidate, baseline)
        return {**rd.dashboard(conn, f, cand, base), "evaluation_versions": version_status(conn)}
    finally:
        conn.close()


@router.get("/preprod/failures")
def preprod_failures(request: Request, candidate: str | None = None, metric: str | None = None,
                     critical: bool = False, source: str = "seeded", scenario: str | None = None,
                     cohort: str | None = None, date_from: str | None = None, date_to: str | None = None,
                     rubric_version: str | None = None) -> dict[str, Any]:
    """Every failed result behind a dashboard number, so the count on screen can be opened row by row."""
    if metric and metric not in _METRIC_KEYS:
        raise _error("FILTER_INVALID", "Unknown metric.")
    f = _filters(source, scenario, cohort, date_from, date_to, rubric_version)
    conn = connect(request.app.state.settings.database_path)
    try:
        cand, _ = _versions(conn, candidate, "")
        items = rd.failures(conn, f, cand, metric, critical)
        return {"candidate_version": cand, "metric": metric, "critical_only": critical, "count": len(items),
                "failures": items}
    finally:
        conn.close()


def _prod_filters(window: str, date_from: str | None, date_to: str | None, version: str | None, scenario: str | None,
                  cohort: str | None, source: str, metric: str | None) -> mon.ProdFilters:
    if window not in mon.WINDOWS:
        raise _error("FILTER_INVALID", "The current window must be the last 7, 14 or 21 days, all days, or a custom "
                                       "range.")
    if window == "custom":
        if not date_from or not date_to:
            raise _error("FILTER_INVALID", "A custom range needs a start date and an end date.")
        for value in (date_from, date_to):
            if not _DATE.match(value):
                raise _error("FILTER_INVALID", "Dates must be written as YYYY-MM-DD.")
        if date_from > date_to:
            raise _error("FILTER_INVALID", "The start date is after the end date.")
    else:
        date_from = date_to = None  # dates only shape a custom range
    if source not in (*rd.SOURCES, "all"):
        raise _error("FILTER_INVALID", "Provenance must be seeded, executed or all.")
    if cohort and cohort not in rd.COHORTS:
        raise _error("FILTER_INVALID", "Cohort must be normal or abnormal.")
    if metric and metric not in _METRIC_KEYS:
        raise _error("FILTER_INVALID", "Unknown metric.")
    return mon.ProdFilters(window=window, range_from=date_from, range_to=date_to, agent_version=version or None, scenario_id=scenario or None,
                           cohort=cohort or None, source=source, metric=metric or "factual_accuracy")


@router.get("/evaluation-versions")
def evaluation_versions(request: Request) -> dict[str, Any]:
    """How many dashboard conversations are scored with the current evaluation logic, and how many are not."""
    conn = connect(request.app.state.settings.database_path)
    try:
        return version_status(conn)
    finally:
        conn.close()


@router.post("/reevaluate-seeded")
def reevaluate(request: Request) -> dict[str, Any]:
    """Re-evaluate the illustrative (seeded) conversations with the current logic. Earlier results are kept, and no
    model is called: the seeded judge part is a fixed reply. Executed runs are left as they are."""
    conn = connect(request.app.state.settings.database_path)
    try:
        done = reevaluate_seeded(conn)
        return {"reevaluated": done, **version_status(conn)}
    finally:
        conn.close()


@router.post("/production/seed")
def production_seed(request: Request) -> dict[str, Any]:
    """Build the illustrative simulated production dataset if any of it is missing. Idempotent."""
    conn = connect(request.app.state.settings.database_path)
    try:
        built = seed_production(conn)
        total = conn.execute("SELECT COUNT(*) FROM analytics_cases WHERE source = 'seeded' "
                             "AND environment = 'simulated_prod'").fetchone()[0]
        return {"built": built, "seeded_conversations": total}
    finally:
        conn.close()


@router.get("/production")
def production(request: Request, window: str = "7", date_from: str | None = None, date_to: str | None = None,
               version: str | None = None, scenario: str | None = None, cohort: str | None = None,
               source: str = "seeded", metric: str | None = None) -> dict[str, Any]:
    f = _prod_filters(window, date_from, date_to, version, scenario, cohort, source, metric)
    conn = connect(request.app.state.settings.database_path)
    try:
        return {**mon.dashboard(conn, f), "evaluation_versions": version_status(conn)}
    except mon.WindowError as e:
        raise _error("FILTER_INVALID", str(e)) from e
    finally:
        conn.close()


@router.get("/production/failures")
def production_failures(request: Request, window: str = "7", date_from: str | None = None,
                        date_to: str | None = None, version: str | None = None, scenario: str | None = None,
                        cohort: str | None = None, source: str = "seeded", metric: str | None = None,
                        critical: bool = False, period: str = "current") -> dict[str, Any]:
    """Every failed result behind an alert or a monitoring number, in the current (or baseline) window."""
    if period not in ("current", "baseline"):
        raise _error("FILTER_INVALID", "Period must be current or baseline.")
    f = _prod_filters(window, date_from, date_to, version, scenario, cohort, source, metric)
    conn = connect(request.app.state.settings.database_path)
    try:
        return {"metric": metric, "critical_only": critical, **mon.drill(conn, f, metric, critical, period)}
    except mon.WindowError as e:
        raise _error("FILTER_INVALID", str(e)) from e
    finally:
        conn.close()
