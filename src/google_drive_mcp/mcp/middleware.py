"""MCP middleware: run the authorization chain before any tool body."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

from google_drive_mcp.access_control.chain import evaluate_chain
from google_drive_mcp.access_control.decisions import AuthorizationDecision
from google_drive_mcp.domain.errors import DomainError, ErrorCategory, ErrorEnvelope
from google_drive_mcp.domain.retrieval_scope import apply_allowed_folder
from google_drive_mcp.infra.billing.gateway import BillingGateway, InactiveBilling
from google_drive_mcp.infra.config import Settings
from google_drive_mcp.infra.google_auth.refresh_token import mint_readonly_credentials
from google_drive_mcp.infra.google_drive.memo import MemoDrive
from google_drive_mcp.infra.logging import log_chain_event
from google_drive_mcp.infra.release_ledger import ReleaseLedger
from google_drive_mcp.infra.mcp_auth.tokens import verify_authorization_header
from google_drive_mcp.infra.telemetry.recorder import ConnectRecorder
from google_drive_mcp.mcp.limits import ToolCallLimit

_authorization: ContextVar[str | None] = ContextVar("mcp_authorization", default=None)
_request_id: ContextVar[str] = ContextVar("mcp_request_id", default="")
_request_drive: ContextVar[Any] = ContextVar("mcp_request_drive", default=None)


def set_authorization(value: str | None) -> None:
    _authorization.set(value)


def get_authorization() -> str | None:
    return _authorization.get()


def current_request_id() -> str:
    rid = _request_id.get()
    if rid:
        return rid
    rid = str(uuid4())
    _request_id.set(rid)
    return rid


def new_request_id() -> str:
    rid = str(uuid4())
    _request_id.set(rid)
    return rid


def reset_request_drive() -> None:
    """Clear request-scoped Drive binding at the start of each HTTP request."""
    _request_drive.set(None)


class Runtime:
    """Composition-time dependencies. Production leaves `drive` unset so each
    request mints credentials and builds a GoogleDriveClient in this request's
    context. Tests inject a FakeDrive.
    """

    def __init__(
        self,
        settings: Settings,
        drive: Any | None = None,
        telemetry: ConnectRecorder | None = None,
        billing: BillingGateway | None = None,
        email_link: Any | None = None,
        ledger: ReleaseLedger | None = None,
    ) -> None:
        self.settings = settings
        self.drive = drive
        self.telemetry = telemetry or ConnectRecorder()
        self.billing = billing or InactiveBilling()
        self.ledger = ledger or ReleaseLedger()
        self.tool_calls = ToolCallLimit()
        from google_drive_mcp.infra.billing.email_link import InactiveEmailLink

        self.email_link = email_link or InactiveEmailLink()

    def bind_request_drive(self) -> Any:
        """Mint request-scoped credentials and bind the Drive port used for I/O."""
        creds = mint_readonly_credentials(self.settings)
        if self.drive is not None:
            client = self.drive
        else:
            from google_drive_mcp.infra.google_drive.client import GoogleDriveClient

            client = GoogleDriveClient(creds)
        # A new memo for every call: a repeated metadata get within the call is
        # answered from memory, and nothing outlives the request.
        drive = MemoDrive(client)
        _request_drive.set(drive)
        return drive

    def mint_and_bind(self) -> object:
        """Called only after MCP authentication passes."""
        from google_drive_mcp.infra.google_auth.refresh_token import current_credentials

        self.bind_request_drive()
        return current_credentials()

    def active_drive(self) -> Any:
        return _request_drive.get() or self.drive


def authorize(
    runtime: Runtime,
    arguments: dict[str, Any],
    authorization: str | None = None,
    request_id: str | None = None,
) -> AuthorizationDecision:
    rid = request_id or new_request_id()
    auth = authorization if authorization is not None else get_authorization()

    def get_metadata(file_id: str) -> Any:
        drive = runtime.active_drive()
        if drive is None:
            raise DomainError.of(ErrorCategory.DRIVE_API_ERROR)
        return drive.get_metadata(file_id)

    def list_subfolders(parent_ids: list[str]) -> list[Any]:
        drive = runtime.active_drive()
        if drive is None:
            raise DomainError.of(ErrorCategory.DRIVE_API_ERROR)
        return drive.list_subfolders(parent_ids)

    def mint() -> object:
        return runtime.mint_and_bind()

    allowed = runtime.settings.drive_allowed_folder_id.strip()
    if allowed:
        apply_allowed_folder(arguments, allowed)

    decision = evaluate_chain(
        authorization=auth,
        verify_caller=lambda header: verify_authorization_header(header, runtime.settings),
        principal_id=runtime.settings.mcp_principal_id,
        folder_id=arguments.get("folder_id"),
        file_ids=arguments.get("file_ids"),
        file_id=arguments.get("file_id"),
        allowed_folder_id=allowed or None,
        get_metadata=get_metadata,
        list_subfolders=list_subfolders,
        mint_credentials=mint,
    )
    if not decision.allowed:
        log_chain_event(
            request_id=rid,
            principal_id=runtime.settings.mcp_principal_id,
            step_failed=decision.step_failed.value if decision.step_failed else None,
            category=decision.outcome.value,
        )
    return decision


def run_with_chain(
    runtime: Runtime,
    arguments: dict[str, Any],
    body: Callable[[], dict[str, Any]],
    *,
    authorization: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    rid = request_id or new_request_id()
    try:
        decision = authorize(runtime, arguments, authorization=authorization, request_id=rid)
    except DomainError as exc:
        err = exc.error
        if err.request_id is None:
            err = ErrorEnvelope(
                category=err.category, message=err.message, request_id=rid
            )
        log_chain_event(
            request_id=rid,
            principal_id=runtime.settings.mcp_principal_id,
            step_failed="google_authorization",
            category=err.category.value,
        )
        return err.to_dict()
    if not decision.allowed:
        return decision.to_envelope(rid).to_dict()
    try:
        return body()
    except DomainError as exc:
        err = exc.error
        if err.request_id is None:
            err = ErrorEnvelope(
                category=err.category, message=err.message, request_id=rid
            )
        log_chain_event(
            request_id=rid,
            principal_id=runtime.settings.mcp_principal_id,
            step_failed=None,
            category=err.category.value,
        )
        return err.to_dict()
