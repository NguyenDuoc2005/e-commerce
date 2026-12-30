"""Explicit local integration with real Eureka, Gateway and Python on isolated ports.

Run with the venv Python after building discovery-server and api-gateway bootJar.
Uses generated credentials and an explicitly supplied test DB, no existing stack or LLM.
"""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx

SERVICE = Path(__file__).resolve().parents[1]
BACKEND = SERVICE.parent
JAVA = Path(os.environ["JAVA_HOME"]) / "bin" / "java.exe"


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def wait_for(client, url, predicate, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = client.get(url)
            if predicate(response):
                return response
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    raise AssertionError("Readiness condition timed out")


def token(key, *, role="USERS", kind="ACCESS", expired=False, owner="buyer-a"):
    def encode(data):
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=")
    claims = {"role": role, "tokenType": kind,
              "exp": int(time.time()) + (-60 if expired else 300)}
    if owner is not None:
        claims["userId"] = owner
    message = encode({"alg": "HS256", "typ": "JWT"}) + b"." + encode(claims)
    signature = base64.urlsafe_b64encode(hmac.new(key.encode(), message, hashlib.sha256).digest()).rstrip(b"=")
    return (message + b"." + signature).decode()


def main(*, limits=False):
    processes = []
    handles = []
    discovery_port, gateway_port, chatbot_port = port(), port(), port()
    key = "u01-isolated-signing-key-" + os.urandom(24).hex()
    gateway_token = "u01-isolated-gateway-" + os.urandom(24).hex()
    environment = {name: os.environ[name] for name in ("SystemRoot", "WINDIR", "TEMP", "TMP", "PATH", "USERPROFILE")
                   if name in os.environ}
    with tempfile.TemporaryDirectory(prefix="chatbot-u01-integration-") as temporary:
        folder = Path(temporary)
        stop_file = folder / "stop.signal"

        def start(name, command, extra, cwd=BACKEND):
            output = (folder / (name + ".txt")).open("wb")
            handles.append(output)
            process = subprocess.Popen(command, cwd=cwd, env={**environment, **extra},
                                       stdout=output, stderr=output, creationflags=subprocess.CREATE_NO_WINDOW)
            processes.append(process)
            return process

        try:
            with httpx.Client(timeout=3, trust_env=False, headers={"Accept": "application/json"}) as client:
                discovery_url = f"http://127.0.0.1:{discovery_port}/eureka"
                start("discovery", [str(JAVA), "-Xmx192m", "-jar", str(BACKEND / "discovery-server/build/libs/discovery-server-0.0.1-SNAPSHOT.jar")], {
                    "SERVER_PORT": str(discovery_port), "SERVER_ADDRESS": "127.0.0.1",
                    "EUREKA_SERVER_ENABLE_SELF_PRESERVATION": "false",
                    "EUREKA_SERVER_RESPONSE_CACHE_UPDATE_INTERVAL_MS": "1000",
                    "EUREKA_SERVER_USE_READ_ONLY_RESPONSE_CACHE": "false",
                })
                wait_for(client, f"http://127.0.0.1:{discovery_port}/actuator/health", lambda r: r.status_code == 200)
                python_process = start("python", [sys.executable, "-B", "-m", "chatbot_service", "--stop-file", str(stop_file)], {
                    "SECURITY_GATEWAY_TOKEN": gateway_token,
                    "CHATBOT_PORT": str(chatbot_port), "EUREKA_DEFAULT_ZONE": discovery_url,
                    **{key: value for key, value in os.environ.items() if key.startswith("CHATBOT_DB_")},
                }, SERVICE)
                health = f"http://127.0.0.1:{chatbot_port}/health/ready"
                wait_for(client, health, lambda r: r.status_code == 200)
                registration = client.get(discovery_url + "/apps/CHATBOT-SERVICE", headers={"Accept": "application/json"})
                require(registration.status_code == 200, "Eureka registration missing")
                instance = registration.json()["application"]["instance"][0]
                require(instance["status"] == "UP", "Eureka instance not UP")
                instance_id = instance["instanceId"]
                print("PASS real Eureka registration and readiness")

                start("gateway", [str(JAVA), "-Xmx256m", "-jar", str(BACKEND / "api-gateway/build/libs/api-gateway-0.0.1-SNAPSHOT.jar")], {
                    "SERVER_PORT": str(gateway_port), "SERVER_ADDRESS": "127.0.0.1",
                    "JWT_SECRET": key, "SECURITY_GATEWAY_TOKEN": gateway_token,
                    "SECURITY_INTERNAL_SERVICE_TOKEN": "u01-isolated-internal-token",
                    "CHATBOT_ENABLED": "true", "EUREKA_DEFAULT_ZONE": discovery_url,
                    "EUREKA_CLIENT_REGISTRY_FETCH_INTERVAL_SECONDS": "1",
                    "SPRING_CLOUD_LOADBALANCER_CACHE_ENABLED": "false",
                })
                wait_for(client, f"http://127.0.0.1:{gateway_port}/actuator/health", lambda r: r.status_code == 200)
                url = f"http://127.0.0.1:{gateway_port}/api/v1/buyer/chatbot/conversations"
                direct = f"http://127.0.0.1:{chatbot_port}/api/v1/buyer/chatbot/conversations"
                bearer = token(key)
                for label, candidate, expected in [
                    ("missing JWT", None, 401), ("invalid JWT", "invalid", 401),
                    ("expired JWT", token(key, expired=True), 401),
                    ("refresh JWT", token(key, kind="REFRESH"), 401),
                    ("wrong role", token(key, role="SELLER"), 403),
                ]:
                    headers = {} if candidate is None else {"Authorization": "Bearer " + candidate}
                    require(client.get(url, headers=headers).status_code == expected, label)
                    print("PASS gateway " + label)
                response = wait_for(client, url, lambda r: r.status_code == 401, timeout=10)
                response = client.get(url, headers={"Authorization": "Bearer " + bearer,
                    "X-Gateway-Token": "forged", "X-User-Id": "buyer-b"})
                require(response.status_code == 200, "Authenticated gateway path failed")
                require(response.json() == {"data": {"items": [], "nextCursor": None}}, "Unexpected history body")
                require("X-Chatbot-Fixture" not in response.headers, "U01 fixture must be removed")
                print("PASS buyer via real Gateway -> Eureka -> Python, forged headers replaced")
                require(client.get(url, headers={"Authorization": "Bearer " + token(key, owner=None),
                    "X-User-Id": "forged"}).status_code == 401, "Missing identity must fail downstream")
                print("PASS token without identity cannot use a forged owner header")
                require(client.get(direct, headers={"X-User-Id": "buyer-a"}).status_code == 401,
                        "Direct spoofed identity accepted")
                require(client.get(direct, headers={"X-Gateway-Token": "wrong", "X-User-Id": "buyer-a"}).status_code == 401,
                        "Wrong gateway token accepted")
                print("PASS direct missing/wrong gateway token")
                headers = {"Authorization": "Bearer " + bearer}
                created = client.post(url, headers=headers, json={})
                require(created.status_code == 201, "Gateway conversation create failed")
                identifier = created.json()["data"]["id"]
                messages_url = url + "/" + identifier + "/messages"
                from uuid import uuid4
                append_key = str(uuid4())
                append_text = "Đôi đó màu trắng cỡ 41 không? SĐT mình là 0901234567."
                appended = client.post(messages_url,
                    headers={**headers, "Idempotency-Key": append_key}, json={"text": append_text})
                require(appended.status_code == 200, "Gateway filtered message write failed")
                stored = client.get(messages_url, headers=headers)
                require(stored.status_code == 200 and "0901234567" not in stored.text,
                        "Raw sensitive data escaped through gateway history")
                require(stored.json()["data"]["items"][0]["text"] ==
                    "Đôi đó màu trắng cỡ 41 không? SĐT mình là [SĐT].", "Redaction changed meaning")
                other = {"Authorization": "Bearer " + token(key, owner="buyer-b")}
                require(client.get(messages_url, headers=other).status_code == 404, "Cross-owner read succeeded")
                require(client.post(messages_url, headers={**other, "Idempotency-Key": str(uuid4())},
                    json={"text": "Cỡ 42"}).status_code == 404, "Cross-owner write succeeded")
                require(client.delete(url + "/" + identifier, headers=other).status_code == 404,
                        "Cross-owner delete succeeded")
                if limits:
                    require(appended.json()["data"]["remainingToday"] == 19, "First quota response incorrect")
                    for remaining in range(18, -1, -1):
                        accepted = client.post(messages_url,
                            headers={**headers, "Idempotency-Key": str(uuid4())}, json={"text": "Cỡ 42"})
                        require(accepted.status_code == 200 and accepted.json()["data"]["remainingToday"] == remaining,
                                "U03 quota did not preserve accepted count through gateway")
                    denied = client.post(messages_url,
                        headers={**headers, "Idempotency-Key": str(uuid4())}, json={"text": "Cỡ 42"})
                    require(denied.status_code == 429 and int(denied.headers["Retry-After"]) > 0,
                            "U03 21st message did not return 429/Retry-After")
                    replay = client.post(messages_url,
                        headers={**headers, "Idempotency-Key": append_key}, json={"text": append_text})
                    require(replay.json() == appended.json(), "U03 quota replay changed committed result")
                    metric = client.get(f"http://127.0.0.1:{chatbot_port}/metrics")
                    require(metric.status_code == 200 and "chatbot_accepted_total 20" in metric.text,
                            "U03 metrics unavailable or count incorrect")
                    require("buyer-a" not in metric.text and append_key not in metric.text,
                            "U03 metrics exposed an identity")
                    print("PASS U03 real Gateway quota 20/21, Retry-After, replay and private metrics")
                require(client.delete(url + "/" + identifier, headers=headers).status_code == 204,
                        "Gateway history delete failed")
                require(client.get(messages_url, headers=headers).status_code == 404,
                        "Deleted history remained readable")
                if limits:
                    after_delete = client.post(url, headers=headers, json={}).json()["data"]["id"]
                    denied = client.post(url + "/" + after_delete + "/messages",
                        headers={**headers, "Idempotency-Key": str(uuid4())}, json={"text": "Cỡ 42"})
                    require(denied.status_code == 429, "Deleting a conversation reset the U03 quota")
                    client.delete(url + "/" + after_delete, headers=headers)
                print("PASS U02 real Gateway -> Python -> MySQL create, redaction, owner checks and delete")
                # Wait for the actual periodic heartbeat, not a manual renew invocation.
                renewed = wait_for(client, discovery_url + "/apps/CHATBOT-SERVICE/" + instance_id,
                    lambda r: r.status_code == 200 and r.json()["instance"]["leaseInfo"]["lastRenewalTimestamp"]
                    > instance["leaseInfo"]["lastRenewalTimestamp"], timeout=40)
                print("PASS periodic heartbeat received by real Eureka")
                stop_file.touch()
                require(python_process.wait(timeout=15) == 0, "Python did not exit gracefully")
                wait_for(client, discovery_url + "/apps/CHATBOT-SERVICE/" + instance_id,
                         lambda r: r.status_code == 404, timeout=10)
                print("PASS graceful shutdown deregistered only the owned Eureka instance")
                runner_env = {**environment, "SECURITY_GATEWAY_TOKEN": gateway_token,
                    **{key: value for key, value in os.environ.items() if key.startswith("CHATBOT_DB_")}}
                runner_log = folder / "runner-result.txt"
                with runner_log.open("w", encoding="utf-8") as output:
                    result = subprocess.run([
                        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(SERVICE / "tests/runner_u01.ps1"), "-EurekaUrl", discovery_url,
                        "-Port", str(port()), "-RuntimeDirectory", str(folder / "runner"),
                    ], env=runner_env, cwd=SERVICE, stdout=output, stderr=output, timeout=55,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                runner_output = runner_log.read_text(encoding="utf-8", errors="replace")
                if result.returncode:
                    # Only generated test data exists in these child processes.
                    print(runner_output)
                require(result.returncode == 0, "PowerShell lifecycle test failed")
                require("PASS runner" in runner_output, "PowerShell test result missing")
                print("PASS PowerShell runner start/stop, PID identity check and unrelated process isolation")
        finally:
            stop_file.touch(exist_ok=True)
            # Windows venv launchers own a base-interpreter child. Let the stop
            # watcher shut both down before terminating the launcher, otherwise
            # the worker can retain the log handle after this test fails.
            if 'python_process' in locals() and python_process.poll() is None:
                try:
                    python_process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    pass
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            for handle in handles:
                handle.close()
    print("U01 isolated integration PASS; all test processes stopped")


if __name__ == "__main__":
    main()
