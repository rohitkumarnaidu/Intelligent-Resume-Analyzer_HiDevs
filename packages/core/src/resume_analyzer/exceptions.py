"""Custom exceptions for the Intelligent Resume Analyzer."""


class ResumeAnalyzerError(Exception):
    """Base exception for resume analyzer errors."""

    code = "resume_analyzer_error"


class FileLoadError(ResumeAnalyzerError):
    """Raised when a resume file cannot be found or read."""

    code = "file_load_error"


class ParseError(ResumeAnalyzerError):
    """Raised when resume content is empty or cannot be parsed."""

    code = "parse_error"
