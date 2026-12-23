import unittest
from main import build_snapshot, SERVICE_INSTANCE


def row(v, **labels):
    return {"metric": labels, "value": [100, str(v)]}


def fixture(a_up=1, b_up=1, a_vip=1, b_vip=0, a_tcp=1, b_tcp=1, vip_probe=1, service=1):
    d = {
        "up": [row(a_up, lb="server-lb"), row(b_up, lb="server-lb-b")],
        "vip": [row(a_vip, lb="server-lb"), row(b_vip, lb="server-lb-b")],
        "probe": [
            row(a_tcp, job="aim-lb-edge", instance="10.10.1.52:443"),
            row(b_tcp, job="aim-lb-edge", instance="10.10.1.105:443"),
            row(vip_probe, job="aim-lb-edge", instance="10.10.1.200:443"),
            row(service, job="aim-lb-cnc-service", instance=SERVICE_INSTANCE),
        ],
        "duration": [row(.022, instance=SERVICE_INSTANCE)],
        "success_rate": [row(99.5, instance=SERVICE_INSTANCE)],
    }
    return d


class TestLB(unittest.TestCase):
    def test_a_active(self):
        s = build_snapshot(fixture())
        self.assertEqual(s["nodes"]["lb"]["label"], "Active")
        self.assertEqual(s["nodes"]["lb-b"]["state"], "standby")
        self.assertEqual(s["edges"]["user>lb"], "active")
        self.assertEqual(s["metrics"]["latency"], 22)
        self.assertNotIn("rps", s["metrics"])

    def test_b_active_after_a_recovery(self):
        s = build_snapshot(fixture(a_vip=0, b_vip=1))
        self.assertEqual(s["nodes"]["lb"]["label"], "Standby")
        self.assertEqual(s["edges"]["lb-b>envoy"], "active")

    def test_a_down_and_stale_vip(self):
        s = build_snapshot(fixture(a_up=0, a_tcp=0, a_vip=1, b_vip=1))
        self.assertEqual(s["nodes"]["lb"]["state"], "fault")
        self.assertIsNone(s["observed"]["lb"]["vip"])
        self.assertEqual(s["edges"]["user>lb-b"], "active")

    def test_exporter_down_but_tcp_works(self):
        s = build_snapshot(fixture(a_up=0))
        self.assertEqual(s["nodes"]["lb"]["state"], "unknown")

    def test_double_vip(self):
        s = build_snapshot(fixture(a_vip=1, b_vip=1))
        self.assertEqual(s["nodes"]["lb"]["state"], "fault")
        self.assertEqual(s["edges"]["user>lb-b"], "fault")

    def test_probe_failure(self):
        s = build_snapshot(fixture(service=0))
        self.assertEqual(s["edges"]["lb>envoy"], "fault")
        self.assertNotIn("envoy", s["nodes"])

    def test_missing_data(self):
        s = build_snapshot({k: [] for k in fixture()})
        self.assertEqual(s["nodes"]["lb"]["state"], "unknown")
        self.assertEqual(s["edges"]["lb>envoy"], "unknown")
        self.assertEqual(s["metrics"], {})

    def test_no_vip(self):
        s = build_snapshot(fixture(a_vip=0,b_vip=0))
        self.assertIn("없음",s["banner"])


if __name__ == "__main__":
    unittest.main()
