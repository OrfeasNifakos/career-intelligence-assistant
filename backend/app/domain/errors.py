class DomainError(Exception):
    """Base class for errors the API translates into client-facing responses."""


class UnsupportedDocument(DomainError):
    """The file type is not supported or the file could not be read."""


class EmptyDocument(DomainError):
    """No usable text was found (for example a scanned, image-only PDF)."""


class DocumentTooLarge(DomainError):
    """The upload exceeds the configured size or length limit."""


class ExtractionFailed(DomainError):
    """The LLM could not produce a structured profile for the document."""


class ChatFailed(DomainError):
    """The LLM could not complete a chat turn."""
