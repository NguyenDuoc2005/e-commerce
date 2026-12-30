"""Windows local runtime. Persist credentials only as per-user DPAPI ciphertext."""

import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
import urllib.request

from core import BACKEND, local_directory, run
from sql import SeedError, literal

PORTS = {"discovery":8761,"auth":8081,"user":8082,"catalog":8083,"promotion":8085,
         "order":8086,"cart":8087,"notification":8088,"seller":8089,"payout":8091,"gateway":8080}


def protect(data, decrypt=False):
    if os.name != "nt":
        raise SeedError("The local runtime credential store requires Windows DPAPI")
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    incoming, outgoing = Blob(len(data), source), Blob()
    library = ctypes.WinDLL("crypt32", use_last_error=True)
    function = library.CryptUnprotectData if decrypt else library.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise SeedError("Cannot access the Windows user credential store")
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        free(outgoing.data)


def runtime_credentials():
    identity = hashlib.sha256(str(BACKEND.resolve()).lower().encode()).hexdigest()[:12]
    path = local_directory() / ("runtime-" + identity + ".dpapi")
    if path.exists():
        return json.loads(protect(path.read_bytes(), decrypt=True))
    value = {"gateway_token": secrets.token_hex(32), "db_user": "chatbot_demo_" + identity[:8],
             "db_password": secrets.token_hex(32)}
    path.write_bytes(protect(json.dumps(value).encode()))
    return value


def wait_json(url, predicate, timeout=240):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as response:
                value = json.load(response)
            if predicate(value):
                return value
        except Exception:
            pass
        time.sleep(1)
    raise SeedError("Readiness timed out for " + url.split("?")[0])


def start_stack(database, skip_build=False):
    credentials = runtime_credentials()
    # Only the chatbot runtime account, scoped to its own database. No CDC/global grants.
    user = literal(credentials["db_user"]) + "@'%'"
    database.execute("CREATE USER IF NOT EXISTS " + user + " IDENTIFIED BY " + literal(credentials["db_password"]) + ";\n"
                     "GRANT SELECT,INSERT,UPDATE,DELETE ON ecommerce_chatbot.* TO " + user + ";\n")
    env = {**os.environ,
        "SECURITY_GATEWAY_TOKEN": credentials["gateway_token"],
        "CHATBOT_DB_HOST": "127.0.0.1", "CHATBOT_DB_PORT": str(database.port),
        "CHATBOT_DB_NAME": "ecommerce_chatbot", "CHATBOT_DB_USER": credentials["db_user"],
        "CHATBOT_DB_PASSWORD": credentials["db_password"],
        "DEMO_MYSQL_PASSWORD": database.root_password(),
    }
    env.pop("CHATBOT_U01_FIXTURE_ENABLED", None)
    # Pass no credential as a command-line argument or generated command file.
    script = ("$ErrorActionPreference='Stop'\n"
              "& '" + str(BACKEND / "tools/local/stop-all.ps1").replace("'", "''") + "'\n"
              "$arguments=@{DbHost='127.0.0.1';DbPort=" + str(database.port)
              + ";DbUser='root';DbPassword=$env:DEMO_MYSQL_PASSWORD;WithNotification=$true;WithChatbot=$true;WaitForHealth=$true}\n")
    if skip_build:
        script += "$arguments.SkipBuild=$true\n"
    script += "& '" + str(BACKEND / "tools/local/run-all.ps1").replace("'", "''") + "' @arguments\n"
    # PowerShell -Command - requires a blank line to execute a multiline block.
    script = "& { try {\n" + script + "} catch { Write-Error 'Demo stack startup failed'; exit 1 } }\n\n"
    # Long-lived Python children inherit output handles. A file avoids keeping a
    # subprocess PIPE open for the lifetime of the service after PowerShell exits.
    with (local_directory() / "stack-startup.log").open("w", encoding="utf-8") as output:
        run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "-"],
            data=script, env=env, timeout=1800, stdout=output, stderr=output)
    print("Stack startup requested; credentials passed only through environment")
    for name, port in PORTS.items():
        wait_json(f"http://127.0.0.1:{port}/actuator/health", lambda value: value.get("status") == "UP")
        print(name + " UP")
    wait_json("http://127.0.0.1:8092/health/ready", lambda value: value.get("status") == "UP")
    names = {"AUTH-SERVICE","USER-SERVICE","CATALOG-SERVICE","PROMOTION-SERVICE","ORDER-SERVICE",
             "CART-SERVICE","NOTIFICATION-SERVICE","SELLER-SERVICE","PAYOUT-SERVICE","API-GATEWAY","CHATBOT-SERVICE"}
    def registered(value):
        applications = value.get("applications", {}).get("application", [])
        if isinstance(applications, dict):
            applications = [applications]
        return names.issubset({a["name"] for a in applications if any(i.get("status") == "UP" for i in a.get("instance", []))})
    wait_json("http://127.0.0.1:8761/eureka/apps", registered)
    # Discovery caches refresh every 30s, actual gateway calls are retried by sync_search.
    print("chatbot UP; all 12 services registered")


def start_service(database, module):
    """Resume a domain service stopped by the local demo E2E orchestrator."""
    if module not in ('cart-service', 'seller-service'):
        raise SeedError('Only cart-service and seller-service are used for E2E restart')
    credentials = runtime_credentials()
    env = {**os.environ, 'SECURITY_GATEWAY_TOKEN': credentials['gateway_token'],
           'DEMO_MYSQL_PASSWORD': database.root_password()}
    launcher = str(BACKEND / 'tools/local/run-all.ps1').replace("'", "''")
    script = ("& { try { $ErrorActionPreference='Stop'\n& '" + launcher
              + "' -OnlyService '" + module + "' -DbHost 127.0.0.1 -DbPort " + str(database.port)
              + " -DbUser root -DbPassword $env:DEMO_MYSQL_PASSWORD -SkipBuild -WaitForHealth\n"
              "} catch { Write-Error 'E2E service startup failed'; exit 1 } }\n\n")
    with (local_directory() / ('e2e-' + module + '.log')).open('w', encoding='utf-8') as output:
        run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-Command','-'],
            data=script, env=env, stdout=output, stderr=output, timeout=300)


def ensure_frontend():
    try:
        with urllib.request.urlopen("http://127.0.0.1:6688/", timeout=3) as response:
            if response.status == 200:
                return
    except Exception:
        pass
    npm = shutil.which("npm.cmd") or str(Path("C:/nvm4w/nodejs/npm.cmd"))
    if not Path(npm).exists():
        raise SeedError("npm.cmd is required to start the frontend")
    frontend = BACKEND.parent / "FE"
    if not (frontend / "node_modules/vite").exists():
        run([npm, "--prefix", str(frontend), "ci"], env=os.environ.copy(), timeout=300)
    directory = local_directory()
    env = {**os.environ, "PATH": str(Path(npm).parent) + os.pathsep + os.environ.get("PATH", "")}
    with (directory / "frontend.out.log").open("ab") as output:
        subprocess.Popen(["cmd.exe", "/c", '"' + npm + '" run dev -- --host 127.0.0.1'], cwd=frontend,
                         env=env, stdout=output, stderr=output, creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            if urllib.request.urlopen("http://127.0.0.1:6688/", timeout=3).status == 200:
                return
        except Exception:
            time.sleep(1)
    raise SeedError("Frontend did not become ready on port 6688")
