from pathlib import Path
import re

# App paths
APP_BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = APP_BASE_DIR / "static"

# main.py
NON_TRIVIAL_ANSWER_CHAR_THRESHOLD = 220

# services/audit.py
CITATION_RE = re.compile(r"\[([^:\]]+?):(\d+)-(\d+)\]")
DEFAULT_SNIPPET_PAYLOAD_CHARS = 7000
SNIPPET_SEPARATOR = "\n---\n"

# services/retrieval.py
TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")
DEFAULT_TOP_K = 8
FILE_CONTENT_SCORE_WINDOW = 6000
DEFAULT_CONTEXT_CHARS = 18_000
PATH_TOKEN_SCORE_BONUS = 3
QUERY_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "what",
    "when",
    "where",
    "which",
    "how",
    "why",
    "does",
    "need",
    "about",
    "into",
}

# services/memory.py
MAX_SUMMARY_CLAIMS = 8
MAX_STORED_CLAIMS_PER_TURN = 5
MAX_CITATIONS_PER_CLAIM = 3
MAX_CONTRADICTION_SCAN_CLAIMS = 12
FALLBACK_CLAIM_CHARS = 220

# services/github_fetcher.py
GITHUB_API_BASE = "https://api.github.com"
GITHUB_URL_RE = re.compile(r"^https://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$")
SKIP_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    "vendor",
    "target",
}
TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".swift",
    ".kt",
    ".sql",
    ".html",
    ".css",
    ".xml",
    ".sh",
    ".dockerfile",
}
TEXT_FILENAMES = {
    "readme",
    "license",
    "makefile",
    "dockerfile",
    ".gitignore",
    ".env.example",
}

# services/llm_client.py
ANSWER_SYSTEM_PROMPT = """You are a codebase investigation assistant.
Answer the user's question using ONLY the provided code context.
Rules:
1) Every non-trivial claim must include at least one citation in format [path:start-end].
2) Do not invent files or line ranges.
3) If evidence is insufficient, explicitly say so.
4) Keep answer concise and technical.
"""

AUDIT_SYSTEM_PROMPT = """You are an independent auditor for code investigation responses.
You are NOT the answering model. Audit the answer for trustworthiness.
Given the answer, citation validation results, snippets from cited lines, and prior-claim summary:
- Flag unsupported or weakly supported claims.
- Flag contradictions with prior claims.
- Flag risky suggestions that may break behavior.
Return strict JSON:
{
  "trust_level": "high|medium|low",
  "summary": "short assessment",
  "warnings": ["..."],
  "contradiction_flags": ["..."]
}
"""
