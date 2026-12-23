"""Read-only check: validates cloud identity and SSH services; no stop/start."""
from main import controller, collect_snapshot
from control import ready, ControlError

if __name__ == "__main__":
    try:
        snapshot = collect_snapshot()
        owner = next((owner for owner in ("A","B") if ready(snapshot, owner)), None)
        if owner is None:
            raise ControlError("VIP/서비스/Exporter 상태 미확인 · 양쪽 LB 정상 여부 확인")
        cloud, ssh = controller.preflight(owner)
        print("NHN Compute API 인증/VM ID 및 IP 검증: OK")
        print("A:", cloud.vm("A")["status"], "B:", cloud.vm("B")["status"])
        print("SSH, Nginx/Keepalived active/enabled, B sudo 권한: OK")
        print("현재 VIP 보유:", owner)
        print("읽기 전용 점검 완료 (VM 상태 변경 없음)")
    except ControlError as e:
        raise SystemExit("점검 실패: " + str(e)) from None
    except Exception:
        raise SystemExit("점검 실패: Prometheus SSH 터널/VPN 확인") from None
