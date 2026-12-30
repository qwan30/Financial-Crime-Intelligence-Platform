from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import SecretStr

from fincrime.agent.deepseek import (
    GuardedDeepSeekProvider,
)
from fincrime.agent.settings import (
    BudgetController,
    DeepSeekSettings,
)
from fincrime.agent.tools import (
    InMemoryGraphRepository,
    TraceEdge,
    TraceNode,
)
from fincrime.agent.workflow import (
    HypothesisStatus,
    InvestigationHypothesis,
    InvestigatorWorkflow,
    is_claim_numerically_grounded,
)
from fincrime.cases.models import CaseSnapshot
from fincrime.cases.service import CaseService
from fincrime.evidence.models import (
    EvidenceCategory,
    EvidenceItem,
    EvidencePolarity,
    compute_sha256_hex,
)
from fincrime.evidence.store import EvidenceStore


def create_sample_evidence(
    evidence_id: str, polarity: EvidencePolarity = EvidencePolarity.SUPPORTING
) -> EvidenceItem:
    raw: dict[str, Any] = {
        "evidence_id": evidence_id,
        "category": EvidenceCategory.OBSERVED,
        "source_reference": f"source:{evidence_id}",
        "polarity": polarity,
        "snapshot_time": datetime(2026, 3, 1, 10, 0, 0, tzinfo=UTC),
        "generation_method_version": "v1.0",
        "confidence": 0.9,
        "payload_summary": f"Observed activity for {evidence_id}",
    }
    h = compute_sha256_hex(raw)
    return EvidenceItem(**raw, integrity_hash=h)


def create_sample_case(
    case_id: str,
    evidence_ids: tuple[str, ...] = (),
    trace_edge_ids: tuple[str, ...] = (),
) -> CaseSnapshot:
    raw: dict[str, Any] = {
        "case_id": case_id,
        "seed_entity": "account:seed:001",
        "evidence_ids": evidence_ids,
        "trace_edge_ids": trace_edge_ids,
        "created_at": datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC),
    }
    h = compute_sha256_hex(raw)
    return CaseSnapshot(**raw, snapshot_hash=h)


_DEFAULT_API_KEY = SecretStr("sk-valid-key")


def setup_test_environment(
    evidence_ids: tuple[str, ...] = ("ev:001", "ev:002"),
    trace_edge_ids: tuple[str, ...] = ("edge:001",),
    api_key: SecretStr | None = _DEFAULT_API_KEY,
    mock_handler: Callable[[httpx.Request], httpx.Response] | None = None,
    monthly_cap_vnd: int = 200000,
    max_calls_per_case: int = 6,
) -> tuple[
    InvestigatorWorkflow, CaseService, EvidenceStore, InMemoryGraphRepository, BudgetController
]:
    evidence_store = EvidenceStore()
    for eid in evidence_ids:
        evidence_store.put(create_sample_evidence(eid))

    case_service = CaseService(evidence_store=evidence_store)
    case = create_sample_case(
        "case-test-01", evidence_ids=evidence_ids, trace_edge_ids=trace_edge_ids
    )
    case_service.create(case)

    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="account:seed:001", entity_type="account", is_seed=True))
    graph_repo.add_node(TraceNode(node_id="account:dest:002", entity_type="account"))
    if "edge:001" in trace_edge_ids:
        graph_repo.add_edge(
            TraceEdge(
                edge_id="edge:001",
                source="account:seed:001",
                target="account:dest:002",
                flow_amount=50000.0,
                relationship_type="TRANSFER",
                identity_confidence=0.99,
            )
        )

    settings = DeepSeekSettings(
        api_key=api_key,
        monthly_cap_vnd=monthly_cap_vnd,
        max_calls_per_case=max_calls_per_case,
    )
    controller = BudgetController(settings=settings)

    client = httpx.Client(transport=httpx.MockTransport(mock_handler)) if mock_handler else None

    provider = GuardedDeepSeekProvider(
        settings=settings,
        budget_controller=controller,
        client=client,
    )

    workflow = InvestigatorWorkflow(
        case_service=case_service,
        evidence_store=evidence_store,
        graph_repo=graph_repo,
        provider=provider,
        settings=settings,
    )

    return workflow, case_service, evidence_store, graph_repo, controller


def test_transition_matrix_row1_zero_evidence() -> None:
    evidence_store = EvidenceStore()
    case_service = CaseService(evidence_store=evidence_store)
    case = create_sample_case("case-empty-evidence", evidence_ids=(), trace_edge_ids=())
    case_service.create(case)

    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="account:seed:001", entity_type="account", is_seed=True))

    settings = DeepSeekSettings(api_key=SecretStr("sk-key"))
    controller = BudgetController(settings=settings)
    provider = GuardedDeepSeekProvider(settings=settings, budget_controller=controller)

    workflow = InvestigatorWorkflow(
        case_service=case_service,
        evidence_store=evidence_store,
        graph_repo=graph_repo,
        provider=provider,
        settings=settings,
    )

    hypothesis = workflow.run("case-empty-evidence")
    assert isinstance(hypothesis, InvestigationHypothesis)
    assert hypothesis.status == HypothesisStatus.INSUFFICIENT_EVIDENCE
    assert hypothesis.summary == "Case snapshot contains no evidence items"
    assert hypothesis.claims == ()
    assert hypothesis.model_version is None


def test_transition_matrix_row2_llm_off_mode() -> None:
    workflow, _, _, _, _ = setup_test_environment(api_key=None)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.AI_UNAVAILABLE
    assert hypothesis.summary == "AI provider disabled (LLM_OFF mode)"
    assert hypothesis.claims == ()
    assert hypothesis.model_version is None


def test_transition_matrix_row3_budget_cap_exceeded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={})

    workflow, _, _, _, controller = setup_test_environment(
        max_calls_per_case=1,
        mock_handler=handler,
    )

    controller.reserve("case-test-01", "Previous reservation")

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.AI_UNAVAILABLE
    assert hypothesis.summary == "AI investigation budget limit reached"
    assert hypothesis.claims == ()


def test_transition_matrix_row4_provider_transport_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("Network timed out", request=request)

    workflow, _, _, _, _ = setup_test_environment(mock_handler=handler)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.AI_UNAVAILABLE
    assert hypothesis.summary == "AI provider request failed or timed out"
    assert hypothesis.claims == ()


def test_transition_matrix_row5_malformed_json_or_invalid_schema() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": "This is raw unformatted text without JSON"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            },
        )

    workflow, _, _, _, _ = setup_test_environment(mock_handler=handler)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.AI_INVALID_OUTPUT
    assert hypothesis.summary == "AI provider returned invalid structured output"
    assert hypothesis.claims == ()


def test_transition_matrix_row6_unauthorized_citation() -> None:
    raw_ai_output = {
        "summary": "Suspected layering across unknown accounts.",
        "claims": [
            {
                "claim_text": "High risk transaction detected in external network.",
                "cited_evidence_ids": ["ev:UNAUTHORIZED:999"],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_ai_output)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    workflow, _, _, _, _ = setup_test_environment(mock_handler=handler)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.AI_INVALID_OUTPUT
    assert hypothesis.summary == "AI hypothesis cited unauthorized or empty evidence"
    assert hypothesis.claims == ()


def test_transition_matrix_row7_all_claims_valid_success() -> None:
    raw_ai_output = {
        "summary": "Coordinated fund movement matching classic structuring and layering pattern.",
        "claims": [
            {
                "claim_text": "Rapid fund pass-through from seed entity to intermediary destination.",
                "cited_evidence_ids": ["ev:001", "ev:002"],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_ai_output)}}],
                "usage": {"prompt_tokens": 150, "completion_tokens": 90},
            },
        )

    workflow, _, _, _, _ = setup_test_environment(mock_handler=handler)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.HYPOTHESIS_GENERATED
    assert (
        hypothesis.summary
        == "Coordinated fund movement matching classic structuring and layering pattern."
    )
    assert len(hypothesis.claims) == 1
    assert (
        hypothesis.claims[0].claim_text
        == "Rapid fund pass-through from seed entity to intermediary destination."
    )
    assert hypothesis.claims[0].cited_evidence_ids == ("ev:001", "ev:002")
    assert hypothesis.model_version == "deepseek-v4-flash"
    assert hypothesis.case_id == "case-test-01"
    assert hypothesis.generated_at.tzinfo is not None


def test_workflow_persistence_invariants() -> None:
    raw_ai_output = {
        "summary": "Hypothesis generated.",
        "claims": [
            {
                "claim_text": "Valid claim text.",
                "cited_evidence_ids": ["ev:001"],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_ai_output)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    workflow, case_service, evidence_store, _, _ = setup_test_environment(mock_handler=handler)
    initial_store_items = len(evidence_store._items)

    hypothesis = workflow.run("case-test-01")
    assert hypothesis.status == HypothesisStatus.HYPOTHESIS_GENERATED
    assert len(evidence_store._items) == initial_store_items

    case = case_service.get("case-test-01")
    assert case.evidence_ids == ("ev:001", "ev:002")


def test_workflow_pinned_evidence_and_trace_prompt_and_citations() -> None:
    recorded_prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        prompt = body["messages"][0]["content"]
        recorded_prompts.append(prompt)
        raw_output = {
            "summary": "Hypothesis citing pinned transaction.",
            "claims": [
                {
                    "claim_text": "Pinned transaction is focal.",
                    "cited_evidence_ids": ["ev:001"],
                }
            ],
        }
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_output)}}],
                "usage": {"prompt_tokens": 150, "completion_tokens": 50},
            },
        )

    workflow, case_service, _evidence_store, _, _ = setup_test_environment(
        evidence_ids=("ev:001", "ev:002"),
        mock_handler=handler,
    )
    case = case_service.get("case-test-01")
    hypo = workflow.run(
        "case-test-01",
        case_snapshot=case,
        pinned_evidence_ids=("ev:001",),
    )
    assert hypo.status == HypothesisStatus.HYPOTHESIS_GENERATED
    assert len(recorded_prompts) == 1
    prompt_text = recorded_prompts[0]
    assert "Pinned transaction evidence IDs: ev:001" in prompt_text
    assert "Pinning is analyst attention, not proof of suspiciousness." in prompt_text
    assert "Do not assign risk scores, classifications, or dispositions." in prompt_text
    assert "Fund Trace Topology (nodes=2, edges=1, hops=1, truncated=False):" in prompt_text
    assert "- edge:001: account:seed:001 -> account:dest:002" in prompt_text


def _make_summary_evidence(evidence_id: str, summary: str) -> EvidenceItem:
    raw: dict[str, Any] = {
        "evidence_id": evidence_id,
        "category": EvidenceCategory.OBSERVED,
        "source_reference": f"source:{evidence_id}",
        "polarity": EvidencePolarity.SUPPORTING,
        "snapshot_time": datetime(2026, 3, 1, 10, 0, 0, tzinfo=UTC),
        "generation_method_version": "v1.0",
        "confidence": 0.95,
        "payload_summary": summary,
    }
    return EvidenceItem(**raw, integrity_hash=compute_sha256_hex(raw))


def test_numeric_grounding_helper_unit_cases() -> None:
    ev_100 = _make_summary_evidence("ev:100", "Observed transfer of 100 VND from mule to hub")
    assert not is_claim_numerically_grounded(
        "Entity moved 1,000,000,000 VND through shell account",
        [ev_100],
    )
    assert not is_claim_numerically_grounded(
        "Entity moved 1 tỷ VND through shell account",
        [ev_100],
    )

    ev_140m = _make_summary_evidence(
        "ev:140m",
        "Chuyển 140000000 VND từ hub đến shell lúc 2026-09-08T09:12:00+07:00 (TXN-2026-8804)",
    )
    assert is_claim_numerically_grounded(
        "Transfer of 140,000,000 VND recorded in 2026 on reference ev-1001 and tx-2000 for acc_9999",
        [ev_140m],
    )
    assert is_claim_numerically_grounded(
        "Khoản chuyển 140 triệu VND (140M) được ghi nhận tới tài khoản đích",
        [ev_140m],
    )
    assert is_claim_numerically_grounded(
        "Rounded figure of 141M VND within 1% shorthand tolerance",
        [ev_140m],
    )
    assert not is_claim_numerically_grounded(
        "Khoản chuyển 1.4 tỷ VND tới tài khoản đích",
        [ev_140m],
    )

    ev_qualitative = _make_summary_evidence("ev:qual", "High velocity transfers across mule ring")
    assert is_claim_numerically_grounded(
        "Rapid structuring beneath 10k threshold across ev-1001 in 2025",
        [ev_qualitative],
    )

    ev_pct_only = _make_summary_evidence("ev:pct", "Volume spike of 300% over 30-day baseline")
    assert is_claim_numerically_grounded(
        "Activity exceeded 10k baseline in 2026",
        [ev_pct_only],
    )

    assert is_claim_numerically_grounded(
        "Giao dịch chuyển 140.000.000 VND qua kênh chuyển nhanh",
        [ev_140m],
    )

    ev_part_a = _make_summary_evidence("ev:a", "Inbound wire of 10,000 USD")
    ev_part_b = _make_summary_evidence("ev:b", "Inbound wire of 15,000 USD")
    assert is_claim_numerically_grounded(
        "Combined inbound wires totaled 25,000 USD",
        [ev_part_a, ev_part_b],
    )


def test_workflow_rejects_ungrounded_numeric_claim_claim_012() -> None:
    ev_small = _make_summary_evidence("ev:small", "Single micro-transfer of 100 VND observed")
    ev_mit = _make_summary_evidence("ev:mit", "Verified retail utility account")
    evidence_store = EvidenceStore()
    evidence_store.put(ev_small)
    evidence_store.put(ev_mit)

    case_service = CaseService(evidence_store=evidence_store)
    case = create_sample_case(
        "case-claim-012",
        evidence_ids=("ev:mit", "ev:small"),
        trace_edge_ids=(),
    )
    case_service.create(case)

    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="account:seed:001", entity_type="account", is_seed=True))

    raw_ai_output = {
        "summary": "Massive illicit transfer identified.",
        "claims": [
            {
                "claim_text": "Suspect laundered 1,000,000,000 VND via shell entity.",
                "cited_evidence_ids": ["ev:small"],
            }
        ],
    }

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_ai_output)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 60},
            },
        )

    settings = DeepSeekSettings(api_key=_DEFAULT_API_KEY)
    provider = GuardedDeepSeekProvider(
        settings=settings,
        budget_controller=BudgetController(settings=settings),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    workflow = InvestigatorWorkflow(
        case_service=case_service,
        evidence_store=evidence_store,
        graph_repo=graph_repo,
        provider=provider,
        settings=settings,
    )

    hypo = workflow.run("case-claim-012")
    assert hypo.status == HypothesisStatus.AI_INVALID_OUTPUT
    assert hypo.summary == "AI hypothesis claim contains ungrounded numeric figure"
    assert hypo.claims == ()


def test_workflow_accepts_numerically_grounded_claim() -> None:
    ev_grounded = _make_summary_evidence(
        "ev:grounded",
        "Wire transfer of $25,000.00 routed through intermediary account",
    )
    evidence_store = EvidenceStore()
    evidence_store.put(ev_grounded)

    case_service = CaseService(evidence_store=evidence_store)
    case = create_sample_case(
        "case-grounded-01",
        evidence_ids=("ev:grounded",),
        trace_edge_ids=(),
    )
    case_service.create(case)

    graph_repo = InMemoryGraphRepository()
    graph_repo.add_node(TraceNode(node_id="account:seed:001", entity_type="account", is_seed=True))

    raw_ai_output = {
        "summary": "Outbound wire transfer matches cited amount.",
        "claims": [
            {
                "claim_text": "Outbound transfer of 25k USD executed in 2026 via tx-2000.",
                "cited_evidence_ids": ["ev:grounded"],
            }
        ],
    }

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "choices": [{"message": {"content": json.dumps(raw_ai_output)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 60},
            },
        )

    settings = DeepSeekSettings(api_key=_DEFAULT_API_KEY)
    provider = GuardedDeepSeekProvider(
        settings=settings,
        budget_controller=BudgetController(settings=settings),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    workflow = InvestigatorWorkflow(
        case_service=case_service,
        evidence_store=evidence_store,
        graph_repo=graph_repo,
        provider=provider,
        settings=settings,
    )

    hypo = workflow.run("case-grounded-01")
    assert hypo.status == HypothesisStatus.HYPOTHESIS_GENERATED
    assert len(hypo.claims) == 1
    raw_ai_output["summary"] = "Transferred 500,000 USD"
    assert workflow.run("case-grounded-01").status == HypothesisStatus.AI_INVALID_OUTPUT


def test_currency_claims_need_amounts_in_cited_evidence() -> None:
    evidence = _make_summary_evidence("ev:notice", "KYC missing, high velocity")
    assert not is_claim_numerically_grounded("Transferred 7,000,000 VND", [evidence])
    assert not is_claim_numerically_grounded("Transferred 42 USD", [evidence])
    assert not is_claim_numerically_grounded(
        "Transferred 7,000,000 USD", [_make_summary_evidence("ev:vnd", "Transfer 7,000,000 VND")]
    )

    vnd = _make_summary_evidence("ev:transfer", "Transfer 7,000,000 VND")
    for claim in (
        "Transferred 7,000,000 CAD",
        "Transferred 42 CAD",
        "Transferred 7000000 cad",
        "Transferred 7000000 brl",
        "Transferred 7000000 nOk",
        "CAD7000000",
        "Transferred 7000000CAD",
    ):
        assert not is_claim_numerically_grounded(claim, [vnd])
    assert is_claim_numerically_grounded("CAD 42", [_make_summary_evidence("ev:cad", "42 CAD")])
