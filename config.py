"""Load only supported configuration from a local .env; environment wins."""
import os
import certifi
from pathlib import Path

def load_config(path=None):
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    path=path or Path(__file__).with_name('.env')
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            line=line.strip()
            if not line or line.startswith('#') or '=' not in line: continue
            key,value=line.split('=',1); key=key.strip()
            if key in ('OPENAI_API_KEY','OPENAI_MODEL') and key not in os.environ:
                os.environ[key]=value.strip().strip('"').strip("'")
