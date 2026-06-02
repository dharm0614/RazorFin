"""Shared citation instructions for RazorFin chat prompts."""

CITATION_INSTRUCTIONS = """
When citing a source from the filing passages below, use this exact format:
[[CITE:filing_id:section_name]]

Examples:
[[CITE:01ef440a-7d7d-4496-9d25-c076169027ff:risk_factors]]
[[CITE:abc12345-6789-4abc-9abc-123456789abc:management_discussion]]

Use the filing_id and section_name shown in each passage header. For transcript passages without a filing_id, use the transcript_id from the header with the section name.

Do not use [CITE:chunk_id] or bare CITE: labels. Do not include an investment disclaimer in your response — the app displays it separately.
"""
