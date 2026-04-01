"""Custom exception hierarchy for Sentinelle."""


class SentinelleError(Exception):
    """Base exception for all Sentinelle errors."""


class AgentError(SentinelleError):
    """An agent encountered an error during execution."""

    def __init__(
        self,
        agent_name: str,
        message: str,
        cause: Exception | None = None,
    ):
        self.agent_name = agent_name
        self.cause = cause
        super().__init__(f"[{agent_name}] {message}")


class ScrapingError(AgentError):
    """Error during web scraping."""

    def __init__(
        self,
        site: str,
        url: str,
        message: str,
        cause: Exception | None = None,
    ):
        self.site = site
        self.url = url
        super().__init__("Collecteur", f"{site} ({url}): {message}", cause)


class ParsingError(AgentError):
    """Error parsing scraped content."""


class NERError(AgentError):
    """Error during NER extraction."""


class ReconciliationError(AgentError):
    """Error during archive reconciliation."""


class ConfigError(SentinelleError):
    """Invalid or missing configuration."""


class LLMError(SentinelleError):
    """LLM inference error."""
