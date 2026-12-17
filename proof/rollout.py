"""Run EF2SO rollout checks in a disposable registry and Podman pod, never in OpenShift."""

import argparse
import json
import os
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import HTTPError

from delivery.audit import Inspector
from delivery.cluster import RolloutFailure
from delivery.publish import reconcile
from delivery.tools import Registry, digest, run
from tests.registry_acceptance import PodCluster, REGISTRY, local_http
from tests.test_delivery import MemoryIssues


class Ef2soPod(PodCluster):
    def __init__(self, registry):
        super().__init__(registry)
        self.responses = {}

    def wait_ready(self, value):
        # PodCluster.running checks the requested manifest against the running config ID.
        assert self.running() == {value}
        path = "/" if value == self.bad_probe else "/ready"
        for _ in range(30):
            try:
                with local_http("http://" + self.address + path, timeout=2) as reply:
                    if reply.status == 200:
                        self.responses[value] = reply.status
                        return
            except HTTPError as exc:
                if path == "/" and exc.code == 400 and json.load(exc) == {"Error": "No IDN passed"}:
                    self.responses[value] = exc.code
                    raise RolloutFailure("Injected GET / instead of /ready returned 400") from exc
                raise
            except OSError:
                time.sleep(1)
        raise TimeoutError(f"EF2SO never answered {path}")

    def stop(self):
        if self.pod and getattr(self, "container", None):
            run("podman", "rm", "-f", "-v", self.container)
            self.container = None
        super().stop()

    def image_id(self):
        image = run("podman", "inspect", self.container, "--format", "{{.Image}}")
        return "sha256:" + image.removeprefix("sha256:")


def exercise(args, registry, pod):
    os.environ["GITHUB_REPOSITORY"] = "mbuechner/ef2so"
    os.environ["SIGNER_WORKFLOW"] = (
        "mbuechner/digestwerk/.github/workflows/delivery.yml@56b281c21174a277294ab227e365f2c596605792"
    )
    upstream = Registry("ghcr.io/mbuechner/ef2so/ef2so")
    healthy, blocked, bad = map(digest, (args.healthy, args.blocked, args.failed_probe))
    assert len({healthy, blocked, bad}) == 3
    args.output.mkdir(parents=True, exist_ok=True)
    audit = Inspector(upstream, args.output, "pkg:maven/tools.jackson.core/jackson-core@", [], print)
    incidents = MemoryIssues()
    incidents.marker = "<!-- delivery/ef2so/active -->"

    def approve(value):
        assert value != blocked
        audit.verify(value)
        print(f"Verified signature and CycloneDX for {value}")
        run("regctl", "image", "copy", upstream.ref(value), registry.image + ":stage")
        assert registry.lookup("stage") == value

    def deliver(value):
        problems = reconcile(value, registry, pod, audit, approve, lambda: True)
        incidents.sync(problems, "http://localhost/ef2so")
        return problems

    problems = deliver(healthy)
    assert not problems, problems
    image_id = pod.image_id()
    assert image_id == registry.config_digest(healthy)
    rolling = []
    scans = []
    for _ in range(2):
        audit.results.clear()
        assert deliver(blocked) and audit.results[blocked]
        report = json.loads((args.output / (blocked[7:] + ".trivy.json")).read_bytes())
        scans.append(report["CreatedAt"])
        rolling.append(registry.lookup("rolling"))
        assert rolling[-1] == healthy and pod.running() == {healthy}
    assert scans[0] != scans[1] and incidents.writes == ["POST"]
    issue_count = incidents.writes.count("POST")
    print(f"Two blocked scans, one incident, rolling stayed on {healthy}")

    pod.bad_probe = bad
    problems = deliver(bad)
    assert problems and "returned 400" in problems[0], problems
    assert registry.lookup("withdrawn-" + bad[7:]) == bad
    assert registry.lookup("rolling") == healthy == pod.healthy
    pod.wait_ready(healthy)
    assert pod.image_id() == image_id
    assert deliver(bad) and pod.attempts == [healthy, bad, healthy]
    result = {"healthy": healthy, "blocked": blocked, "scans": scans, "rollingDuringBlock": rolling,
              "incidentsDuringBlock": issue_count, "attempts": pod.attempts,
              "withdrawn": bad, "restored": registry.lookup("rolling"), "imageID": pod.image_id(),
              "ready": pod.responses[healthy], "failedProbe": pod.responses[bad], "pod": pod.pod}
    print(json.dumps(result, indent=2))
    (args.output / "acceptance.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("healthy", help="Previously verified EF2SO manifest digest to restore")
    parser.add_argument("blocked", help="Digest with a repeatable Trivy blocker")
    parser.add_argument("failed_probe", help="Different verified digest to probe at GET /")
    parser.add_argument("--output", type=Path, default=Path("target/acceptance"))
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with tempfile.TemporaryDirectory() as work, ExitStack() as cleanup:
        cid = run("podman", "run", "-d", "-p", "127.0.0.1::5000", REGISTRY)
        cleanup.callback(run, "podman", "rm", "-f", "-v", cid)
        host = run("podman", "port", cid, "5000/tcp").splitlines()[0]
        assert host.startswith("127.0.0.1:")
        temp = Path(work)
        os.environ["REGCTL_CONFIG"] = str(temp / "regctl.json")
        run("regctl", "registry", "set", host, "--tls", "disabled")
        registry = Registry(host + "/acceptance/ef2so")
        pod = Ef2soPod(registry)
        cleanup.callback(pod.stop)
        exercise(args, registry, pod)


if __name__ == "__main__":
    main()
