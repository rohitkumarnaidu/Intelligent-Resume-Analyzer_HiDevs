"""Custom exceptions for the Intelligent Resume Analyzer."""


class ResumeAnalyzerError(Exception):
    """Base exception for resume analyzer errors."""


class FileLoadError(ResumeAnalyzerError):
    """Raised when a resume file cannot be found or read."""


class ParseError(ResumeAnalyzerError):
    """Raised when resume content is empty or cannot be parsed."""
