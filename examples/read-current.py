"""Read only the approved current session. Never print or persist the bearer token."""
import getpass
import json
import urllib.request

port = int(input("API port shown in plugin settings: "))
if not 1 <= port <= 65535:
    raise ValueError("Invalid port")
token = getpass.getpass("Approved extension bearer token: ")
request = urllib.request.Request(
    f"http://127.0.0.1:{port}/v1/session",
    headers={"Authorization": "Bearer " + token},
)
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with client.open(request, timeout=5) as response:
    print(json.dumps(json.load(response), ensure_ascii=False, indent=2))
