"""D2 role-assignment pass: static graph + skeletons in, per-file roles out.

Two layers, strictly separated:
  1. deterministic: liveness_for() derives liveness from the extractor's tri-state
     caller_status. The LLM output schema (FileRoleLLM) has NO liveness field — the
     model cannot express an opinion that would need clamping. Derive; never ask.
  2. LLM (haiku, structured outputs): assigns topical roles from a fixed vocabulary,
     grounded on graph facts + file skeletons (signatures/docstrings, no bodies).

Vocabulary has an escape valve: Role.OTHER, valid only with a substantive rationale
(schema-enforced). Force-fitting the nearest label would be the J3 failure shape —
a plausible-but-wrong label with no signal it was a stretch.

Roles describe what a file IS, not which planner node gets it. Node mapping (J3 +
the D1 handler) lives in the planner, not here.
"""
from __future__ import annotations

import os
import time
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, field_validator, model_validator

from agenty.staticgraph import CallerStatus, FileNode, build_graph, file_skeleton


class Role(str, Enum):
    ENTRY_WIRING = "entry_wiring"          # app assembly, startup, router mounting
    HTTP_ENDPOINTS = "http_endpoints"      # route handlers / request surface
    CONFIG_SECRETS = "config_secrets"      # settings, keys, env plumbing
    DATA_MODEL = "data_model"              # ORM / persistence models
    DATA_ACCESS = "data_access"            # queries, serialization to/from storage
    EXTERNAL_CALLS = "external_calls"      # outbound HTTP / third-party APIs / LLM calls
    BUSINESS_LOGIC = "business_logic"      # domain services
    SCHEMAS_CONTRACTS = "schemas_contracts"  # request/response shapes, validation
    TESTS = "tests"
    TOOLING = "tooling"                    # scripts, migrations, build glue
    PACKAGE_INIT = "package_init"          # package initializer (often empty / re-exports)
    OTHER = "other"                        # escape valve — substantive rationale required


class Liveness(str, Enum):
    LIVE = "live"
    UNKNOWN = "unknown"
    DORMANT_OR_DEAD = "dormant_or_dead"


def liveness_for(status: CallerStatus) -> Liveness:
    """Liveness is a FACT derived from the extractor, not an LLM judgment. Total
    mapping over the tri-state; there is deliberately no path for a model to
    upgrade unknown->live or dead->live (the §2 failure shape)."""
    return {
        CallerStatus.HAS_CALLERS: Liveness.LIVE,
        CallerStatus.UNKNOWN_DYNAMIC: Liveness.UNKNOWN,
        CallerStatus.CONFIRMED_ZERO: Liveness.DORMANT_OR_DEAD,
    }[status]


class FileRoleLLM(BaseModel):
    """What the LLM emits per file. NO liveness field — see liveness_for()."""
    path: str
    roles: list[Role]
    rationale: str

    @field_validator("roles")
    @classmethod
    def _nonempty(cls, v: list[Role]) -> list[Role]:
        if not v:
            raise ValueError("at least one role required")
        return v

    @model_validator(mode="after")
    def _other_needs_substance(self) -> "FileRoleLLM":
        if Role.OTHER in self.roles and len(self.rationale.strip()) < 20:
            raise ValueError(
                "Role.OTHER requires a substantive rationale explaining why no "
                "vocabulary label fits — an unexplained OTHER is as opaque as a "
                "force-fitted wrong label"
            )
        return self


class RolesOutput(BaseModel):
    files: list[FileRoleLLM]


class FileRole(BaseModel):
    """Final record: LLM roles + code-derived liveness."""
    path: str
    roles: list[Role]
    rationale: str
    liveness: Liveness


def _deterministic_labels(graph: dict[str, FileNode],
                          skeletons: dict[str, str]) -> dict[str, FileRoleLLM]:
    """Files labelable without an LLM. Empty __init__.py is package_init by
    definition — sending it to the model burns tokens and returns OTHER noise
    (observed in the first live coverage run)."""
    pre = {}
    for rel in graph:
        if rel.rsplit("/", 1)[-1] == "__init__.py" and not skeletons.get(rel, "").strip():
            pre[rel] = FileRoleLLM(path=rel, roles=[Role.PACKAGE_INIT],
                                   rationale="empty package initializer (deterministic label)")
    return pre


_INSTRUCTIONS = """\
You are labeling files of a Python repository with topical roles. For EVERY file
listed below, choose one or more roles from this fixed vocabulary:

  entry_wiring, http_endpoints, config_secrets, data_model, data_access,
  external_calls, business_logic, schemas_contracts, tests, tooling,
  package_init, other

Rules:
- Ground every choice in the FACTS block (import graph) and SKELETON (signatures,
  docstrings, decorators). Do not invent behavior not visible there.
- 'other' is allowed ONLY when no label fits, and then the rationale must say why.
- Files with caller_status=unknown_dynamic may be invoked dynamically (decorator
  registration, dynamic import, string dispatch); do NOT describe them as dead or
  unused in your rationale.
- Label every file exactly once; use the exact paths given.
"""


def render_roles_prompt(graph: dict[str, FileNode], skeletons: dict[str, str]) -> str:
    parts = [_INSTRUCTIONS]
    for rel in sorted(graph):
        n = graph[rel]
        parts.append(f"### FILE: {rel}")
        parts.append(
            f"FACTS: caller_status={n.caller_status.value}; "
            f"imported_by={n.imported_by or '[]'}; imports={n.imports or '[]'}"
        )
        if n.dynamic_markers:
            parts.append(f"DYNAMIC_MARKERS: {n.dynamic_markers} (may be invoked dynamically)")
        sk = skeletons.get(rel, "")
        parts.append(f"SKELETON:\n{sk}" if sk else "SKELETON: (empty file)")
        parts.append("")
    return "\n".join(parts)


_MODEL = "claude-haiku-4-5"
_MAX_TOKENS = 16384
_MAX_ATTEMPTS = 5
_BATCH = 25  # files per LLM call — keeps outputs well under the token cap


def _parse_batch(client, prompt: str) -> list[FileRoleLLM]:
    last_err: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(min(2 ** attempt, 10))
        try:
            resp = client.messages.parse(
                model=_MODEL,
                max_tokens=_MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
                output_format=RolesOutput,
            )
            if resp.parsed_output is None:
                raise ValueError(f"no parsed output (stop_reason={resp.stop_reason})")
            return resp.parsed_output.files
        except Exception as e:  # noqa: BLE001 - retry on any failure (API or parse)
            last_err = e
    raise ValueError(f"role assignment failed after {_MAX_ATTEMPTS} tries: {last_err}") from last_err


def assign_roles(repo_root: Path, model: str = _MODEL) -> list[FileRole]:
    """Build graph + skeletons, label in batches, join code-derived liveness.

    Post-conditions enforced here, not trusted from the model: every repo file
    labeled exactly once; hallucinated paths rejected."""
    import anthropic

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key and not key.isascii():
        raise ValueError("ANTHROPIC_API_KEY contains non-ASCII characters")
    client = anthropic.Anthropic()

    repo_root = Path(repo_root)
    graph = build_graph(repo_root)
    skeletons = {rel: file_skeleton(repo_root / rel) for rel in graph}

    labeled: dict[str, FileRoleLLM] = _deterministic_labels(graph, skeletons)
    rels = sorted(graph)
    to_llm = [r for r in rels if r not in labeled]
    for i in range(0, len(to_llm), _BATCH):
        batch = to_llm[i:i + _BATCH]
        prompt = render_roles_prompt({r: graph[r] for r in batch},
                                     {r: skeletons[r] for r in batch})
        for fr in _parse_batch(client, prompt):
            if fr.path not in graph:
                continue  # hallucinated path — drop, never invent a file
            labeled[fr.path] = fr

    missing = [r for r in rels if r not in labeled]
    if missing:
        raise ValueError(f"role assignment incomplete; unlabeled files: {missing}")

    return [
        FileRole(path=rel, roles=labeled[rel].roles, rationale=labeled[rel].rationale,
                 liveness=liveness_for(graph[rel].caller_status))
        for rel in rels
    ]
