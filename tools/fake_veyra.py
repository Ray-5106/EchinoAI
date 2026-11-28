"""Stand-in for the VEYRA wearable: speaks the same MQTT protocol as the real firmware.

Use it to test the live path without the hardware, or as a demo backup.
    python tools/fake_veyra.py --host <Pi IP> --scenario anaphylaxis --speed 5

It waits on echinoai/v1/assign for the newest patient started on the Pi, then publishes one vitals message per
profile interval to echinoai/v1/<code>/vitals (and SOS/fall to .../alert), exactly like the firmware.
Readings come from echostage.monitor.simulate and are tagged src="fake-veyra" so they are never mistaken for real ones.
"""
import argparse
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from echostage.monitor import simulate   # noqa: E402

import paho.mqtt.client as mqtt          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--scenario", default="anaphylaxis", choices=["stable", "anaphylaxis", "fever", "fall"])
    ap.add_argument("--speed", type=float, default=5.0, help="readings per second (the real wearable: 1 per profile interval)")
    ap.add_argument("--n", type=int, default=120)
    a = ap.parse_args()

    got = threading.Event()
    state = {}

    def on_message(c, u, msg):
        try:
            p = json.loads(msg.payload.decode())
            state.update(code=p["p"], profile=p)
            got.set()
        except (ValueError, KeyError):
            pass

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake-veyra")
    c.on_message = on_message
    c.connect(a.host, a.port, keepalive=30)
    c.subscribe("echinoai/v1/assign", qos=1)
    c.loop_start()
    print(f"Fake VEYRA on {a.host}:{a.port}, waiting for a patient (press Start VEYRA monitoring in EchinoAI)...")
    got.wait()
    code = state["code"]
    print(f"Paired with {code} · profile {state['profile'].get('prof')} · scenario {a.scenario}")
    for r in simulate(a.scenario, n=a.n):
        r = dict(r, src="fake-veyra")
        r.pop("t", None)
        c.publish(f"echinoai/v1/{code}/vitals", json.dumps(r, separators=(",", ":")), qos=0)
        if r.get("sos") or r.get("fall"):
            c.publish(f"echinoai/v1/{code}/alert", json.dumps({"fall": r.get("fall"), "sos": r.get("sos"), "src": "fake-veyra"}), qos=1)
        time.sleep(1.0 / a.speed)
    print("Done.")
    c.loop_stop()


if __name__ == "__main__":
    main()
