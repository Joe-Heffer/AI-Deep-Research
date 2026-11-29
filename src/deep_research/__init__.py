"""Resumable deep research on local LLMs."""

import warnings

# trafilatura pulls in urllib3's optional SOCKS module, which we do not use.
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
