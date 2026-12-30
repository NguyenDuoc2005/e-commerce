"""Run under the chatbot interpreter before loading any conversation fixtures."""

import json
from pathlib import Path
import sys

backend = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(backend / "chatbot-service"))
from chatbot_service.privacy import redact

records = json.loads((backend / "tools/demo_seed/datasets/chatbot/history.json").read_text(encoding="utf-8"))
for record in records:
    if record["table"] == "message":
        value = record["values"]["filtered_text"]
        if redact(value) != value:
            raise SystemExit("Chatbot seed contains unfiltered content")
print("Chatbot seed privacy validation PASS")
