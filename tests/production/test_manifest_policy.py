import tempfile
import unittest
from pathlib import Path

from scripts.check_production_manifests import check_manifest


class ProductionManifestPolicyTests(unittest.TestCase):
    def check(self, content: str) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deployment.yaml"
            path.write_text(content, encoding="utf-8")
            return check_manifest(path)

    def test_rejects_floating_image_and_privileged_container(self):
        errors = self.check("""
kind: Deployment
spec:
  template:
    spec:
      containers:
        - name: api
          image: example/api:latest
          securityContext:
            privileged: true
""")
        self.assertTrue(any("sha256 digest" in error for error in errors))
        self.assertTrue(any("privileged containers" in error for error in errors))
        self.assertTrue(any("runAsNonRoot" in error for error in errors))

    def test_rejects_public_service_and_host_port(self):
        errors = self.check("""
kind: Service
spec:
  type: LoadBalancer
  ports:
    - port: 5432
      hostPort: 5432
""")
        self.assertTrue(any("public service type" in error for error in errors))
        self.assertTrue(any("host ports" in error for error in errors))

    def test_accepts_digest_pinned_image_and_hardened_workload(self):
        errors = self.check("""
kind: Deployment
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: api
          image: example/api@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
          securityContext:
            runAsNonRoot: true
            readOnlyRootFilesystem: true
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
""")
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
