import json
import sys

for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "tools/list":
        result = {
            "tools": [
                {
                    "name": "echo",
                    "description": "echo",
                    "input_schema": {
                        "type": "object",
                        "properties": {"text": {"type": "string"}},
                        "required": ["text"],
                    },
                }
            ]
        }
    else:
        text = request["params"]["arguments"]["text"]
        result = {"content": [{"type": "text", "text": text}]}
    print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
