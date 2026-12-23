import os
import unittest
from unittest.mock import patch, MagicMock
from control import RunManager, Cloud, ControlError, ready, enabled
from main import build_snapshot, app
from test_lb import fixture


class FakeInfra:
    def __init__(self):
        self.owner = "A"
        self.a = "ACTIVE"
        self.calls = []
        self.fail_transfer = False

    def vm(self, target):
        return {"status": self.a if target == "A" else "ACTIVE", "task": None}

    def action_a(self, action):
        self.calls.append(action)
        if action == "os-stop":
            self.a = "SHUTOFF"
            self.owner = "A" if self.fail_transfer else "B"
        elif action == "os-start":
            self.a = "ACTIVE"

    def check(self, target):
        return int(self.owner == target)

    def check_permissions(self):
        pass

    def stop_b_with_rollback(self):
        self.calls.append("B keepalived stop + timer")
        self.owner = "A"

    def start_b(self):
        self.calls.append("B keepalived start")

    def snapshot(self):
        return build_snapshot(fixture(a_up=int(self.a == "ACTIVE"), a_tcp=int(self.a == "ACTIVE"),
                                      a_vip=int(self.owner=="A"), b_vip=int(self.owner=="B")))


def instant_wait(fn, *args):
    if not fn():
        raise ControlError("test timeout")


class TestControl(unittest.TestCase):
    def setup_manager(self):
        f=FakeInfra()
        return f,RunManager(f.snapshot, lambda:f, lambda:f)

    def test_full_flow(self):
        f,m=self.setup_manager()
        with patch("control.wait_until",instant_wait):
            m.inject()
            self.assertEqual(f.calls, ["os-stop","os-start"])
            self.assertEqual(f.owner,"B")
            self.assertEqual(m.run["phase"],"wait")
            m.failback()
        self.assertEqual(f.owner,"A")
        self.assertEqual(m.run["phase"],"done")
        self.assertEqual(f.calls[-2:],["B keepalived stop + timer","B keepalived start"])

    def test_no_stop_if_b_already_active(self):
        f,m=self.setup_manager(); f.owner="B"
        with self.assertRaises(ControlError):
            m.inject()
        self.assertEqual(f.calls,[])

    def test_failover_timeout_starts_a(self):
        f,m=self.setup_manager(); f.fail_transfer=True
        with patch("control.wait_until",instant_wait):
            m.inject()
        self.assertEqual(f.calls,["os-stop","os-start"])
        self.assertEqual(f.a,"ACTIVE")
        self.assertEqual(m.run["phase"],"error")

    def test_failback_rollback(self):
        f,m=self.setup_manager();f.owner="B"
        def no_transfer():
            f.calls.append("B keepalived stop + timer")
        f.stop_b_with_rollback=no_transfer
        with patch("control.wait_until",instant_wait):
            with self.assertRaises(ControlError):
                m.failback()
        self.assertEqual(f.calls[-1],"B keepalived start")

    def test_default_control_disabled(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertFalse(enabled())

    def test_auth_api_denies_without_key(self):
        from fastapi.testclient import TestClient
        with patch.dict(os.environ,{},clear=True):
            client=TestClient(app)
            req={"scenarioId":"s4","faultId":"lb-down"}
            self.assertEqual(client.post("/api/lb/inject",json=req).status_code,403)
            self.assertEqual(client.post("/api/lb/failback",json=req).status_code,403)

    def test_cloud_rejects_wrong_target_before_mutation(self):
        env={"NHN_USER_ACCESS_KEY":"fake","NHN_SECRET_ACCESS_KEY":"fake","NHN_INSTANCE_APPKEY":"fake",
             "NHN_REGION":"KR1","NHN_LB_A_ID":"aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa",
             "NHN_LB_B_ID":"bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"}
        with patch.dict(os.environ,env,clear=True):
            cloud=Cloud()
        cloud.base="https://example.invalid/v2/test"
        with patch.object(cloud,"auth"),patch("control.request_json",return_value=(200,{},{"server":{"id":cloud.ids["A"],"name":"wrong","addresses":{},"status":"ACTIVE"}})) as request:
            with self.assertRaises(ControlError):
                cloud.action_a("os-stop")
            self.assertEqual(request.call_count,1)
            self.assertIsNone(request.call_args.kwargs.get("body"))

if __name__=="__main__":
    unittest.main()
