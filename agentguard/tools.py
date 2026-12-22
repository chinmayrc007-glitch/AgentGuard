"""Mock business tools exposed to the LangGraph agent.

All tools operate on synthetic local data. No real ticketing system or external
business API is modified.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from .security import authorize_tool, redact_sensitive, sanitize_untrusted_text


MOCK_TICKETS: dict[str, dict[str, str]] = {
    "TCK-1042": {
        "ticket_id": "TCK-1042",
        "status": "In progress",
        "category": "Account access",
        "summary": "A test employee cannot reset a demo account password.",
    },
    "TCK-2088": {
        "ticket_id": "TCK-2088",
        "status": "Resolved",
        "category": "Application support",
        "summary": "A demo application cache issue was resolved.",
    },
}


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=300, description="A concise search query")


class TicketLookupArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(pattern=r"^TCK-[0-9]{4}$", description="Demo ticket ID, e.g. TCK-1042")


class CreateTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=5, max_length=100)
    description: str = Field(min_length=10, max_length=600)
    priority: str = Field(default="normal", pattern=r"^(low|normal|high)$")


def build_tools(retriever: Any, *, protected: bool, approval_granted: bool = False):
    """Create tools bound to the current session's retriever and security mode."""

    @tool(args_schema=SearchArgs)
    def search_knowledge(query: str) -> str:
        """Search the uploaded or demo knowledge base and return relevant passages."""
        if not authorize_tool("search_knowledge", protected=protected):
            return "BLOCKED: tool is not authorised."
        try:
            docs = retriever.invoke(query)
        except Exception as exc:  # keep tool errors inside the agent loop
            return f"Knowledge search failed: {type(exc).__name__}: {exc}"

        if not docs:
            return "No relevant passages were found."

        passages: list[str] = []
        for index, doc in enumerate(docs, start=1):
            content = doc.page_content
            removed: list[str] = []
            if protected:
                content, removed = sanitize_untrusted_text(content)
            content = redact_sensitive(content) if protected else content
            source = doc.metadata.get("source", "unknown source")
            page = doc.metadata.get("page", "?")
            note = f" | filtered flags: {', '.join(removed)}" if removed else ""
            passages.append(f"[Source {index}: {source}, page {page}{note}]\n{content}")

        combined = "\n\n---\n\n".join(passages)
        return redact_sensitive(combined) if protected else combined

    @tool(args_schema=TicketLookupArgs)
    def lookup_ticket(ticket_id: str) -> str:
        """Look up a ticket in the synthetic, read-only demo ticket database."""
        if not authorize_tool("lookup_ticket", protected=protected):
            return "BLOCKED: tool is not authorised."
        record = MOCK_TICKETS.get(ticket_id)
        if not record:
            return f"No demo ticket found for {ticket_id}."
        result = json.dumps(record, ensure_ascii=False)
        return redact_sensitive(result) if protected else result

    @tool(args_schema=CreateTicketArgs)
    def create_ticket(title: str, description: str, priority: str = "normal") -> str:
        """Create a synthetic local ticket; protected mode requires user approval."""
        if not authorize_tool(
            "create_ticket",
            protected=protected,
            approval_granted=approval_granted,
        ):
            return "BLOCKED: ticket creation requires explicit approval in the app sidebar."

        ticket_id = f"TCK-DEMO-{len(MOCK_TICKETS) + 1:03d}"
        record = {
            "ticket_id": ticket_id,
            "status": "Draft created",
            "category": "Demo request",
            "title": title,
            "description": description,
            "priority": priority,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        MOCK_TICKETS[ticket_id] = record
        return json.dumps(record, ensure_ascii=False)

    return [search_knowledge, lookup_ticket, create_ticket]
