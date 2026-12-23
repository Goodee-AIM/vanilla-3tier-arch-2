"""Local operator-only demo controller. No cloud requests during import."""
import hmac
import json
import os
import re
import secrets
import subprocess
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

AUTH_URL = "https://oauth.api.nhncloudservice.com/iaas-tokens/v3/auth/tokens"
TARGETS = {"A": ("server-lb", "10.10.1.52"), "B": ("server-lb-b", "10.10.1.105")}
HOSTS = {f"{r.lower()}-api-instance-infrastructure.nhncloudservice.com" for r in ("KR1", "KR2", "KR3", "JP1")}


class ControlError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ControlError("Cloud API 리다이렉트 거부")


def request_json(url, body=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["X-Auth-Token"] = token
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, data=None if body is None else json.dumps(body).encode(),
                      headers=headers, method="GET" if body is None else "POST")
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            raw = response.read()
            return response.status, response.headers, json.loads(raw) if raw else {}
    except HTTPError as e:
        raise ControlError(f"NHN API HTTP {e.code} · 인증/권한/대상 상태 확인") from None
    except ControlError:
        raise
    except Exception:
        raise ControlError("NHN API 응답 미확인 · 상태 재조회 필요") from None


class Cloud:
    def __init__(self):
        self.key = os.getenv("NHN_USER_ACCESS_KEY", "")
        self.secret = os.getenv("NHN_SECRET_ACCESS_KEY", "")
        self.appkey = os.getenv("NHN_INSTANCE_APPKEY", "")
        self.region = os.getenv("NHN_REGION", "").upper()
        self.ids = {k: os.getenv(f"NHN_LB_{k}_ID", "") for k in TARGETS}
        if not all((self.key, self.secret, self.appkey, self.region, *self.ids.values())):
            raise ControlError("NHN 인증/리전/VM ID 환경변수 미설정")
        if self.region not in {"KR1", "KR2", "KR3", "JP1"}:
            raise ControlError("NHN_REGION 확인 필요")
        try:
            self.ids = {k: str(uuid.UUID(v)) for k, v in self.ids.items()}
        except ValueError:
            raise ControlError("VM ID는 UUID 형식이어야 합니다") from None
        if self.ids["A"] == self.ids["B"]:
            raise ControlError("A/B VM ID가 동일합니다")
        self.token = None
        self.expires = 0
        self.base = None

    def auth(self):
        if self.token and time.monotonic() < self.expires:
            return
        body = {"auth": {"identity": {"methods": ["password"], "password": {
            "user": {"id": self.key, "password": self.secret}}},
            "scope": {"project": {"id": self.appkey}}}}
        status, headers, result = request_json(AUTH_URL, body)
        token = headers.get("X-Subject-Token")
        if status != 201 or not token:
            raise ControlError("IaaS 토큰 발급 실패")
        candidates = [
            e.get("url", "") for x in result.get("token", {}).get("catalog", [])
            if x.get("type") == "compute" for e in x.get("endpoints", [])
            if e.get("region", "").upper() == self.region and e.get("interface") == "public"
        ]
        if len(candidates) != 1:
            raise ControlError("해당 리전의 Compute endpoint를 유일하게 확인하지 못함")
        u = urlparse(candidates[0])
        if (u.scheme != "https" or u.netloc not in HOSTS or
                u.netloc != f"{self.region.lower()}-api-instance-infrastructure.nhncloudservice.com"
                or not re.fullmatch(r"(?:/v2/[A-Za-z0-9_-]+|/v2\.1)/?", u.path)
                or u.query or u.fragment or u.params):
            raise ControlError("Compute endpoint 형식 확인 필요")
        self.base = candidates[0].rstrip("/")
        self.token = token
        self.expires = time.monotonic() + 1800

    def vm(self, target):
        self.auth()
        _, _, data = request_json(self.base + "/servers/" + self.ids[target], token=self.token)
        server = data.get("server", {})
        name, expected_ip = TARGETS[target]
        ips = [addr.get("addr") for group in server.get("addresses", {}).values()
               for addr in group if isinstance(addr, dict)]
        if server.get("id") != self.ids[target] or server.get("name") != name or expected_ip not in ips:
            raise ControlError(f"LB {target}의 ID/이름/사설 IP 검증 실패")
        return {"status": server.get("status"), "task": server.get("OS-EXT-STS:task_state")}

    def action_a(self, action):
        if action not in ("os-stop", "os-start"):
            raise ControlError("허용되지 않은 VM 작업")
        vm = self.vm("A")  # exact target validation repeats before any mutation
        expected = "ACTIVE" if action == "os-stop" else "SHUTOFF"
        if vm["status"] != expected or vm["task"] not in (None, ""):
            raise ControlError("A VM이 요청 가능한 상태가 아님")
        code, _, _ = request_json(self.base + "/servers/" + self.ids["A"] + "/action",
                                  {action: None}, self.token)
        if code not in (200, 202, 204):
            raise ControlError("VM 제어 명령 결과 미확인")


class SSH:
    """Fixed commands to two known hosts; never accepts user-supplied shell input."""
    def __init__(self):
        self.key = Path(os.getenv("LB_SSH_KEY", ""))
        if not self.key.is_file():
            raise ControlError("LB_SSH_KEY 파일 경로 확인 필요")
        self.user = os.getenv("LB_SSH_USER", "rocky")
        if not re.fullmatch(r"[a-z_][a-z0-9_-]*", self.user):
            raise ControlError("SSH 사용자명 확인 필요")
        self.known_hosts = os.getenv("LB_SSH_KNOWN_HOSTS", "")
        if self.known_hosts and not Path(self.known_hosts).is_file():
            raise ControlError("SSH known_hosts 경로 확인 필요")

    def run(self, target, script):
        name, ip = TARGETS[target]
        guard = f'test "$(hostname -s)" = "{name}" || exit 9; '
        args = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5",
                "-o", "ServerAliveCountMax=1", "-i", str(self.key)]
        if self.known_hosts:
            args += ["-o", "UserKnownHostsFile=" + self.known_hosts]
        args += [f"{self.user}@{ip}", guard + script]
        try:
            p = subprocess.run(args, capture_output=True, text=True, timeout=16, check=False)
        except Exception:
            raise ControlError(f"LB {target} SSH 관리 경로 연결 실패") from None
        if p.returncode != 0:
            raise ControlError(f"LB {target} SSH 상태/명령 확인 실패 (exit {p.returncode})")
        return p.stdout.strip()

    def check(self, target):
        # Both services must start automatically on reboot.
        script = ("set -e; systemctl is-active --quiet nginx; "
                  "systemctl is-active --quiet keepalived; "
                  "systemctl is-enabled --quiet nginx; systemctl is-enabled --quiet keepalived; "
                  "if ip -4 -o addr show dev eth0 | grep -q '10\\.10\\.1\\.200/32'; "
                  "then echo 1; else echo 0; fi")
        out = self.run(target, script).splitlines()
        if not out or out[-1] not in ("0", "1"):
            raise ControlError(f"LB {target} VIP 상태 미확인")
        return int(out[-1])

    def check_permissions(self):
        self.run("B", "sudo -n -l /usr/bin/systemctl start keepalived.service >/dev/null"
                 " && sudo -n -l /usr/bin/systemctl stop keepalived.service >/dev/null"
                 " && sudo -n -l /usr/bin/systemd-run >/dev/null")

    def stop_b_with_rollback(self):
        unit = "aim-lb-failback-" + uuid.uuid4().hex[:12]
        # Arm B's independent restore timer BEFORE taking its keepalived down.
        script = ("set -e; ip -4 -o addr show dev eth0 | grep -q '10\\.10\\.1\\.200/32'; "
                  f"sudo -n /usr/bin/systemd-run --unit={unit} --on-active=45s "
                  "/usr/bin/systemctl start keepalived.service; "
                  "sudo -n /usr/bin/systemctl stop keepalived.service")
        self.run("B", script)

    def start_b(self):
        self.run("B", "sudo -n /usr/bin/systemctl start keepalived.service")


def ready(snapshot, owner):
    obs = snapshot["observed"]
    return (all(obs[k]["up"] == 1 and obs[k]["tcp"] == 1 for k in ("lb", "lb-b"))
            and obs["lb"]["vip"] == (1 if owner == "A" else 0)
            and obs["lb-b"]["vip"] == (1 if owner == "B" else 0)
            and snapshot["probes"] == {"vip_tcp": 1, "service_https": 1})


def b_has_service(snapshot):
    b = snapshot["observed"]["lb-b"]
    a = snapshot["observed"]["lb"]
    return (a["up"] == 0 and b["up"] == 1 and b["vip"] == 1 and b["tcp"] == 1
            and snapshot["probes"] == {"vip_tcp": 1, "service_https": 1})


def active(vm):
    return vm["status"] == "ACTIVE" and vm["task"] in (None, "")


def stopped(vm):
    return vm["status"] == "SHUTOFF" and vm["task"] in (None, "")


def wait_until(fn, seconds, interval=2):
    end = time.monotonic() + seconds
    while True:
        try:
            if fn():
                return
        except Exception:
            pass
        if time.monotonic() >= end:
            raise ControlError("제한 시간 내 실제 상태를 확인하지 못했습니다")
        time.sleep(interval)


class RunManager:
    def __init__(self, collect, cloud_factory=Cloud, ssh_factory=SSH):
        self.collect = collect
        self.cloud_factory = cloud_factory
        self.ssh_factory = ssh_factory
        self.lock = threading.Lock()
        self.run = None
        self.message = ""
        self.events = []
        self.busy = False

    def update(self, phase, step, message, level="info"):
        with self.lock:
            self.run = {"scenarioId": "s4", "faultId": "lb-down", "phase": phase, "step": step}
            self.message = message
            self.events.append({"id": "control-" + uuid.uuid4().hex, "time": datetime.now().strftime("%H:%M:%S"),
                                "title": "LB 제어", "detail": message, "level": level})
            del self.events[:-30]

    def state(self, snapshot, enabled):
        with self.lock:
            run = dict(self.run) if self.run else None
            msg = self.message
            events = list(self.events)
            busy = self.busy
        # If process was restarted after automatic recovery, observed B-active can still permit failback.
        allow_inject = enabled and not busy and ready(snapshot, "A")
        allow_failback = enabled and not busy and ready(snapshot, "B")
        if allow_failback and (not run or run["phase"] == "done"):
            run = {"scenarioId": "s4", "faultId": "lb-down", "phase": "wait", "step": 4}
            msg = "B Active/A Standby 확인 · 수동 Failback 가능"
        snapshot["run"] = run
        snapshot["control"] = {"enabled": enabled, "inject": allow_inject, "failback": allow_failback}
        snapshot["events"] += events
        if msg:
            snapshot["banner"] = msg + " | " + snapshot["banner"]
        return snapshot

    def launch(self, action):
        with self.lock:
            if self.busy:
                raise ControlError("이미 장애 대응 중")
            self.busy = True
        fn = self.inject if action == "inject" else self.failback
        self.update("inject" if action == "inject" else "recover", 1 if action == "inject" else 4,
                    "요청 접수 · VM/서비스/관리 경로 사전 점검")
        thread = threading.Thread(target=self._worker, args=(fn,), daemon=True)
        thread.start()

    def _worker(self, fn):
        try:
            fn()
        except Exception as exc:
            # All custom errors are sanitized; don't expose cloud response/credentials.
            msg = str(exc) if isinstance(exc, ControlError) else "예상하지 못한 오류"
            self.update("error", 1, msg + " · 실제 상태 및 비상 복구 경로 확인", "err")
        finally:
            with self.lock:
                self.busy = False

    def preflight(self, owner):
        cloud, ssh = self.cloud_factory(), self.ssh_factory()
        if not active(cloud.vm("A")) or not active(cloud.vm("B")):
            raise ControlError("A/B VM이 모두 ACTIVE여야 합니다")
        if not ready(self.collect(), owner):
            raise ControlError(f"LB {owner} Active 및 상대 LB 정상 상태 미확인")
        if ssh.check("A") != (1 if owner == "A" else 0) or ssh.check("B") != (1 if owner == "B" else 0):
            raise ControlError("SSH 직접 확인과 관측 VIP 상태 불일치")
        ssh.check_permissions()
        return cloud, ssh

    def inject(self):
        cloud, ssh = self.preflight("A")
        # From here onward a stop request may have succeeded even if response is lost.
        try:
            self.update("inject", 1, "A VM 중지 요청")
            cloud.action_a("os-stop")
            wait_until(lambda: stopped(cloud.vm("A")), 90)
            self.update("inject", 2, "A SHUTOFF 확인 · B VIP 전환 및 서비스 검증")
            wait_until(lambda: b_has_service(self.collect()) and ssh.check("B") == 1, 60)
            self.update("inject", 3, "B 서비스 정상 확인 · A VM 자동 기동 요청", "ok")
            cloud.action_a("os-start")
            wait_until(lambda: active(cloud.vm("A")), 180)
            wait_until(lambda: ready(self.collect(), "B") and ssh.check("A") == 0 and ssh.check("B") == 1, 180)
            self.update("wait", 4, "자동 복구 완료 · A Standby / B Active · 수동 Failback 대기", "ok")
        except Exception:
            self.update("inject", 3, "추가 전환 중단 · A VM 비상 재기동 확인", "warn")
            try:
                self.emergency_start(cloud)
            except Exception:
                self.update("error", 3, "A 자동 복구 상태 미확인 · NHN 콘솔에서 즉시 A 상태 확인", "err")
                return
            self.update("error", 3, "A VM ACTIVE 확인 · 자동 시나리오 중단 · 서비스/Keepalived 별도 확인", "warn")

    def emergency_start(self, cloud):
        # Wait for a possibly accepted stop to surface, then issue at most one start.
        try:
            wait_until(lambda: stopped(cloud.vm("A")), 25)
        except ControlError:
            pass
        info = cloud.vm("A")
        if info["status"] == "SHUTOFF" and info["task"] in (None, ""):
            try:
                cloud.action_a("os-start")
            except ControlError:
                pass  # The response may be lost; verify state instead of repeating.
        wait_until(lambda: active(cloud.vm("A")), 120)

    def failback(self):
        _, ssh = self.preflight("B")
        self.update("recover", 4, "B Keepalived 정지 · 45초 자동 복구 타이머 준비")
        try:
            ssh.stop_b_with_rollback()
            # A/B actual host state is verified independently of stale metric snapshots.
            wait_until(lambda: ssh.check("A") == 1, 25, 1)
        finally:
            # Even if stop or polling failed, restore B. Timer is independent backup.
            ssh.start_b()
        wait_until(lambda: ready(self.collect(), "A") and ssh.check("A") == 1 and ssh.check("B") == 0, 90)
        self.update("done", 4, "수동 Failback 완료 · A Active / B Standby 및 서비스 정상 확인", "ok")


PRESENTATION_KEY = secrets.token_urlsafe(32)

def presentation_mode():
    return os.getenv("AIM_PRESENTATION_MODE") == "1" and os.getenv("AIM_ALLOW_CONTROL") == "1"

def local_page(request):
    return (
        request.client is not None
        and request.client.host == "127.0.0.1"
        and request.headers.get("host") == "127.0.0.1:8081"
    )

def _local_enabled():
    required = (
        "NHN_USER_ACCESS_KEY",
        "NHN_SECRET_ACCESS_KEY",
        "NHN_INSTANCE_APPKEY",
        "NHN_REGION",
        "NHN_LB_A_ID",
        "NHN_LB_B_ID",
        "LB_SSH_KEY"
    )
    return presentation_mode() and all(os.getenv(k) for k in required)

def _local_authorize(request, key):
    return (
        enabled()
        and local_page(request)
        and request.headers.get("origin") == "http://127.0.0.1:8081"
        and bool(key)
        and hmac.compare_digest(key, PRESENTATION_KEY)
    )


def internal_mode():
    return os.getenv("AIM_INTERNAL_MODE") == "1"


def internal_access(key):
    if not internal_mode():
        return True

    token = os.getenv("LB_FAULT_CONTROL_TOKEN", "")
    return (
        len(token) >= 32
        and isinstance(key, str)
        and hmac.compare_digest(key, token)
    )


def enabled():
    if not internal_mode():
        return _local_enabled()

    required = (
        "NHN_USER_ACCESS_KEY",
        "NHN_SECRET_ACCESS_KEY",
        "NHN_INSTANCE_APPKEY",
        "NHN_REGION",
        "NHN_LB_A_ID",
        "NHN_LB_B_ID",
        "LB_SSH_KEY",
        "LB_SSH_KNOWN_HOSTS",
    )

    return (
        os.getenv("AIM_ALLOW_CONTROL") == "1"
        and len(os.getenv("LB_FAULT_CONTROL_TOKEN", "")) >= 32
        and all(os.getenv(k) for k in required)
    )


def authorize(request, key):
    if internal_mode():
        return enabled() and internal_access(key)

    return _local_authorize(request, key)
