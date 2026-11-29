#!/usr/bin/env python3
"""The contact address the builders send to OpenAlex, Crossref, Unpaywall and the rest.

OpenAlex and Crossref put a caller that names a contact (a `mailto` parameter, or
`mailto:` in the User-Agent) in their "polite pool", which is faster and more
reliable than the anonymous one. Every builder used to hard-code the maintainer's
address for that. It is read from the environment now, so the address lives on the
machine that runs the builder and not in the repository:

    export DENOVO_CONTACT=you@example.org      # in your shell profile

In CI the refresh workflows pass the repository secret of the same name
(`gh secret set DENOVO_CONTACT`), which GitHub also masks in the logs.

Nothing here raises when it is unset. The builders then identify themselves by
name and repository alone and drop the `mailto` parameter: slower on a busy day,
never broken. Unlike openalex_key.py it does not read `.env`: a contact is
configuration you set for yourself, and one place to set it is enough.
"""

from __future__ import annotations

import os

REPO_URL = "https://github.com/BioGeek/awesome_de_novo_peptide_sequencing"
CONTACT = os.environ.get("DENOVO_CONTACT", "").strip()


def user_agent(product: str = "awesome-de-novo-peptide-sequencing/0.1") -> str:
    """`product (repository; mailto:contact)`, or without the mailto when unset."""
    return f"{product} ({REPO_URL}" + (f"; mailto:{CONTACT}" if CONTACT else "") + ")"


def mailto_params() -> dict[str, str]:
    """`{"mailto": contact}` for OpenAlex's query string, or `{}` when unset."""
    return {"mailto": CONTACT} if CONTACT else {}
