"""
Custom exceptions for the suggestions app.
"""

class BrowserlessRequestFailed(Exception):
    """Raised when Browserless service fails to respond correctly"""
    pass

class LLMRequestFailed(Exception):
    """Raised when LLM service fails to respond correctly"""
    pass

class LLMInvalidResponseFormat(Exception):
    """Raised when LLM response is not in the expected format"""
    pass

class RSSDiscoveryError(Exception):
    """Raised when RSS discovery fails due to a general error"""
    pass

class FeedParsingError(Exception):
    """Raised when feed parsing fails"""
    pass

class FeedValidationError(Exception):
    """Raised when feed validation fails"""
    pass

class CannotDetermineURLTagError(Exception):
    """Raised when the system cannot determine the URL tag in RSS feed entries"""
    pass
    
class MissingConfigurationError(Exception):
    """Raised when a required configuration setting is missing"""
    pass