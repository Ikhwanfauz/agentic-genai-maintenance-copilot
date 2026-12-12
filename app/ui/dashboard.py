from typing import Protocol

import streamlit as st
from pydantic import ValidationError

from app.models.enums import AgentRunStatus
from app.schemas.agent_api import (
    AgentInvestigationStartRequest,
    AgentRunResponse,
)
from app.ui.api_client import (
    MaintenanceApiClient,
)
from app.ui.operator_actions import refresh_agent_run

ACTIVE_RUN_STATE_KEY = "maintenance_active_run"

ASSET_OPTIONS: tuple[str | None, ...] = (
    None,
    "P-101",
    "P-102",
    "P-201",
    "M-101",
)


class InvestigationClient(Protocol):
    def start_investigation(
        self,
        request: AgentInvestigationStartRequest,
    ) -> AgentRunResponse: ...


def start_investigation(
    client: InvestigationClient,
    *,
    user_query: str,
    asset_code: str | None,
    max_iterations: int,
) -> AgentRunResponse:
    """Build a typed request and start an investigation."""

    request = AgentInvestigationStartRequest(
        user_query=user_query,
        asset_code=asset_code,
        max_iterations=max_iterations,
    )

    return client.start_investigation(request)


def get_latest_agent_run(
    *,
    api_base_url: str,
    timeout_seconds: float,
    run_id: str,
) -> AgentRunResponse:
    """Retrieve the latest run through the typed API client."""

    with MaintenanceApiClient(
        api_base_url,
        timeout_seconds=timeout_seconds,
    ) as client:
        return refresh_agent_run(
            client,
            run_id,
        )


def store_active_run(
    response: AgentRunResponse,
) -> None:
    """Store JSON-compatible run state across Streamlit reruns."""

    st.session_state[ACTIVE_RUN_STATE_KEY] = response.model_dump(
        mode="json",
    )


def load_active_run() -> AgentRunResponse | None:
    """Restore and revalidate the active run from session state."""

    payload = st.session_state.get(ACTIVE_RUN_STATE_KEY)

    if payload is None:
        return None

    try:
        return AgentRunResponse.model_validate(payload)
    except ValidationError:
        st.session_state.pop(
            ACTIVE_RUN_STATE_KEY,
            None,
        )
        return None


def format_asset_option(
    asset_code: str | None,
) -> str:
    if asset_code is None:
        return "Let the agent identify the asset"

    return asset_code


def render_run_summary(
    run: AgentRunResponse,
) -> None:
    """Render a compact summary of the latest agent run."""

    st.subheader("Current investigation")

    status_label = run.status.value.replace("_", " ").title()

    run_column, thread_column, status_column = st.columns(3)

    run_column.metric(
        "Run ID",
        run.run_id,
    )
    thread_column.metric(
        "Thread ID",
        run.thread_id,
    )
    status_column.metric(
        "Status",
        status_label,
    )

    if run.status == AgentRunStatus.WAITING_FOR_APPROVAL:
        st.warning(
            "This investigation is waiting for a human work-order decision. "
            "Approval controls will be added in the next V6.5 checkpoint."
        )
    elif run.status == AgentRunStatus.FAILED:
        st.error(run.error_message or "The maintenance investigation failed.")
    elif run.status == AgentRunStatus.ABSTAINED:
        st.warning(
            run.final_response or "The agent abstained because the evidence was insufficient."
        )
    elif run.final_response:
        st.success(run.final_response)


def render_dashboard() -> None:
    """Render the maintenance operator dashboard."""

    st.set_page_config(
        page_title="Maintenance Copilot",
        page_icon="🛠️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.title("Agentic GenAI Maintenance Copilot")
    st.caption(
        "Grounded rotating-equipment investigation with explicit "
        "human approval for application-level actions."
    )

    st.info(
        "Safety boundary: this copilot does not control machinery, "
        "modify PLC parameters, bypass interlocks, or record physical "
        "maintenance execution."
    )

    st.session_state.pop(ACTIVE_RUN_STATE_KEY, None)
    st.info("Protected actions require sign-in through the V2 authentication application.")
