from enum import StrEnum


class CandidateKind(StrEnum):
    EVENT = "event"
    CONTENT = "content"
    ACCOUNT = "account"


class ContentType(StrEnum):
    VIDEO = "video"
    IMAGE = "image"
    ARTICLE = "article"
    AUDIO = "audio"
    POST = "post"
    OTHER = "other"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIALLY_SUCCEEDED = "partially_succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ToolCallStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
