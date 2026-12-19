"""rag/document_loader.py - Load and chunk the synthetic policy documents.

Each policy file follows a fixed header convention:
    # <Document Name>
    Document-ID: FT-POL-XXXX
    Version: x.y
    Notice: FICTIONAL TRAINING DOCUMENT...
    ## <Section number and title>
    <text>

Chunking rule: one '## ' section = one chunk. Sections are short and
self-contained, so a chunk is a citable unit of policy.

How it connects: called by rag/retriever.py at indexing time.
"""

import re
from pathlib import Path

# Where the fictional .md policy files live.
POLICIES_DIR = Path(__file__).resolve().parent / "policies"


def load_policy_documents(policies_dir: str = None) -> list[dict]:
    """Read every .md policy file into a dict of metadata + raw text.

    Input:  policies_dir - optional override (tests can use a temp dir).
    Output: [{"document_name", "document_id", "version", "text"}, ...]
    Raises: ValueError if a file is missing its required header fields.
    """
    folder = Path(policies_dir) if policies_dir else POLICIES_DIR
    documents = []
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        name = re.search(r"^# (.+)$", text, re.MULTILINE)
        doc_id = re.search(r"^Document-ID:\s*(\S+)", text, re.MULTILINE)
        version = re.search(r"^Version:\s*(\S+)", text, re.MULTILINE)
        effective = re.search(r"^Effective-Date:\s*(\d{4}-\d{2}-\d{2})", text, re.MULTILINE)
        if not (name and doc_id and version and effective):
            raise ValueError(f"{path.name} is missing a required header "
                             f"('# Title', 'Document-ID:', 'Version:' or 'Effective-Date:').")
        documents.append({
            "document_name": name.group(1).strip(),
            "document_id": doc_id.group(1).strip(),
            "version": version.group(1).strip(),
            "effective_date": effective.group(1).strip(),
            "text": text,
        })
    return documents


def chunk_document(document: dict) -> list[dict]:
    """Split one policy document into section-level chunks with citations.

    Input:  a dict from load_policy_documents().
    Output: [{"chunk_id", "document_name", "document_id", "version",
              "effective_date", "section", "text"}, ...]
    chunk_id example: "FT-POL-DISP-v2.3-sec03" - stable, version-stamped,
    so a citation always points at an exact piece of an exact version.
    """
    # re.split keeps the '## ' headers as separators between section bodies.
    parts = re.split(r"^##\s+", document["text"], flags=re.MULTILINE)
    chunks = []
    for index, section_text in enumerate(parts[1:]):  # parts[0] = file header
        first_line = section_text.strip().splitlines()[0]
        chunks.append({
            "chunk_id": f"{document['document_id']}-v{document['version']}-sec{index + 1:02d}",
            "document_name": document["document_name"],
            "document_id": document["document_id"],
            "version": document["version"],
            "effective_date": document["effective_date"],
            "section": first_line.strip(),
            "text": section_text.strip(),
        })
    return chunks


def load_all_chunks(policies_dir: str = None) -> list[dict]:
    """Load every policy document and return all chunks flattened.

    This is the single call the indexer uses: files -> documents -> chunks.
    """
    return [chunk for doc in load_policy_documents(policies_dir)
            for chunk in chunk_document(doc)]
