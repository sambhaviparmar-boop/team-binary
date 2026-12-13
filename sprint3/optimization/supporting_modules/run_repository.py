"""Bounded PostgreSQL persistence for non-operational Sprint 3 run evidence.

Callers supply an explicit connection. Store opens an atomic transaction or
a savepoint inside a caller-managed transaction. This repository does not
provision the schema or map research candidates to operational IDs.
"""

from datetime import datetime
import hashlib
import json
from typing import Any, Mapping
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from sprint3.optimization.final_recommendation.api_contract import RecommendationResponse


_RECORD_SQL = """
SELECT as_of, solver_name, solver_version, request_snapshot, input_snapshot,
       provenance_snapshot, result_summary
FROM optimization_runs WHERE run_id = %s
"""
_STATUS = {
    "OPTIMAL": "optimal", "FEASIBLE": "feasible_limit", "INFEASIBLE": "infeasible",
    "INSUFFICIENT_DATA": "blocked_data", "UNSUPPORTED": "unsupported",
    "INVALID_INPUT": "invalid_request", "SOLVER_UNAVAILABLE": "solver_unavailable",
    "NOT_SOLVED": "failed",
}


class RunEvidenceRepository:
    """Store and retrieve immutable recommendation snapshots in migration 004."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def store(
        self, run_id: UUID, response: RecommendationResponse, *, as_of: datetime,
        solver_name: str, solver_version: str,
        request_snapshot: Mapping[str, Any], input_snapshot: Mapping[str, Any],
    ) -> None:
        if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
            raise ValueError("Run evidence needs a timezone-aware as_of.")
        summary = response.to_json_compatible()
        if summary["operational_ready"]:
            raise ValueError("This repository only stores non-operational run evidence.")
        if as_of > response.generated_at:
            raise ValueError("as_of must not follow recommendation generation.")
        status = _STATUS.get(response.recommendation.solver_status)
        if status is None:
            raise ValueError("Unsupported persistence status for this run.")
        request = dict(request_snapshot)
        inputs = dict(input_snapshot)
        provenance = {"classification": "non_operational_evidence", "sources": summary["data_provenance"]}
        values = (as_of, solver_name, solver_version, request, inputs, provenance, summary)
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO optimization_runs
                    (run_id, created_at, as_of, status, run_type, solver_name, solver_version,
                     request_snapshot, input_snapshot, provenance_snapshot, result_summary,
                     objective_value, objective_currency)
                VALUES (%s, %s, %s, %s, 'optimizer', %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_id) DO NOTHING
            """, (run_id, response.generated_at, as_of, status, solver_name, solver_version,
                  Jsonb(request), Jsonb(inputs), Jsonb(provenance), Jsonb(summary),
                  summary["expected_cost"], summary["currency"]))
            if cursor.rowcount == 0:
                cursor.execute(_RECORD_SQL, (run_id,))
                if cursor.fetchone() != values:
                    raise ValueError("Run ID already identifies different evidence.")

    def retrieve(self, run_id: UUID) -> dict[str, Any] | None:
        with self.connection.cursor() as cursor:
            cursor.execute(_RECORD_SQL, (run_id,))
            row = cursor.fetchone()
        return row[-1] if row else None


class ValidationEvidenceRepository:
    """Archive and retrieve non-operational demo results and exact UTF-8 exports."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def store(self, mode: str, result: Any, exports: Mapping[str, str]) -> str:
        snapshot = {"mode": mode, "result": result, "exports": dict(exports)}
        serialized = json.dumps(snapshot, sort_keys=True, allow_nan=False, ensure_ascii=False)
        evidence_id = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        with self.connection.transaction(), self.connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO sprint3_evidence.validation_runs (evidence_id, mode, result, exports)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (evidence_id) DO NOTHING
            """, (evidence_id, mode, Jsonb(result), Jsonb(snapshot["exports"])))
        return evidence_id

    def retrieve(self, evidence_id: str) -> dict[str, Any] | None:
        with self.connection.cursor() as cursor:
            cursor.execute("""
                SELECT mode, result, exports
                FROM sprint3_evidence.validation_runs
                WHERE evidence_id = %s
            """, (evidence_id,))
            row = cursor.fetchone()
        if row is None:
            return None
        mode, result, exports = row
        return {"mode": mode, "result": result, "exports": exports}
