"""Exported agent tool registry and validated tool schemas."""

from trusttrace.agent.tools.case_note_tools import CreateCaseNoteArgs, create_case_note
from trusttrace.agent.tools.invoice_tools import (
    CalculateInvoiceVarianceArgs,
    FetchInvoiceArgs,
    calculate_invoice_variance,
    fetch_invoice,
)
from trusttrace.agent.tools.policy_tools import SearchPolicyArgs, search_policy
from trusttrace.agent.tools.purchase_order_tools import (
    FetchPurchaseOrderArgs,
    fetch_purchase_order,
)
from trusttrace.agent.tools.registry import RegisteredTool, ToolInvocationResult, ToolRegistry
from trusttrace.agent.tools.vendor_tools import FetchVendorArgs, fetch_vendor

__all__ = [
    "CalculateInvoiceVarianceArgs",
    "CreateCaseNoteArgs",
    "FetchInvoiceArgs",
    "FetchPurchaseOrderArgs",
    "FetchVendorArgs",
    "RegisteredTool",
    "SearchPolicyArgs",
    "ToolInvocationResult",
    "ToolRegistry",
    "calculate_invoice_variance",
    "create_case_note",
    "fetch_invoice",
    "fetch_purchase_order",
    "fetch_vendor",
    "search_policy",
]
