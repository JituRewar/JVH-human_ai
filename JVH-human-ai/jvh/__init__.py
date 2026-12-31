"""JVH Human AI — Unified conversational intelligence pipeline."""

from .contracts import ConversationRequest, ConversationResponse, EvidenceProvenance, RoutingSummary

__all__ = [
    "ConversationalPipeline",
    "ConversationRequest",
    "ConversationResponse",
    "EvidenceProvenance",
    "RoutingSummary",
]


def __getattr__(name: str):
    if name == "ConversationalPipeline":
        from .pipeline import ConversationalPipeline

        return ConversationalPipeline
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

