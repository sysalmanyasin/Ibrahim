class ProviderError(Exception):
    """Any failure talking to an AI provider. The message is a type name or a
    short code only, never text that could contain a key or the user's words."""
