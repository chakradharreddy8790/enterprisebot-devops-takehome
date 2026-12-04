# Enterprise Bot DevOps / Platform Engineer Take-Home

This repository implements Parts 1–3, 5, and 6 of the take-home assignment. Part 4 must be completed from the original handout on a real kind cluster because its `scenario.sh`, `cluster-state/`, image details, command output, and terminal recording must be genuine.

## Repository layout

```text
.
├── setup.sh
├── README.md
├── ANSWERS.md
├── service/
│   ├── app.py
│   ├── Dockerfile
│   ├── .dockerignore
│   └── tests/
├── chart/
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
└── lab/
    ├── scenario.sh             # copy unchanged from the handout
    ├── cluster-state/          # copy unchanged from the handout
    ├── broken-chart/           # fix only after observing the real cluster
    ├── FINDINGS.md
    └── part4-session.log       # create by recording the real debug session
```

## Prerequisites

- Docker with a running Linux-container daemon
- kind
- kubectl
- Helm 3
- Bash
- Ports 80 and 443 available on localhost

No cloud account is required.

## Run

From the repository root:

```bash
chmod +x setup.sh
./setup.sh
```

The script:

1. creates or reuses a kind cluster named `demo`;
2. installs a pinned ingress-nginx manifest;
3. builds `enterprisebot-service:1.0.0` and loads it into kind;
4. installs/upgrades Helm release `demo` in namespace `demo`; and
5. waits for the controller and service Deployment to become ready.

It is designed to be idempotent:

```bash
./setup.sh
./setup.sh
```

## Verify

```bash
helm lint ./chart
helm template demo ./chart
helm template demo ./chart \
  --set replicaCount=3 \
  --set config.appName=test-app \
  --set config.version=2.0.0 \
  --set ingress.host=test.local

kubectl get pods,svc,ingress,configmap -n demo
kubectl rollout status deployment/demo-enterprisebot-service -n demo
curl --resolve demo.local:80:127.0.0.1 http://demo.local/
curl --resolve demo.local:80:127.0.0.1 http://demo.local/healthz
```

Expected root response shape:

```json
{"app":"EnterpriseBot","version":"1.0.0","pod":"<pod-hostname>"}
```

The application reads `APP_NAME` and `VERSION` from environment variables when run directly. In Kubernetes, the same ConfigMap is also mounted as projected files; the service reads those files per request so a ConfigMap patch can propagate without rebuilding the image. Verify after kubelet refreshes the projected volume:

```bash
kubectl patch configmap demo-enterprisebot-service -n demo \
  --type merge -p '{"data":{"APP_NAME":"patched-name","VERSION":"2.0.0"}}'

kubectl exec -n demo deploy/demo-enterprisebot-service -- \
  cat /etc/app-config/APP_NAME
curl --resolve demo.local:80:127.0.0.1 http://demo.local/
```

## Service tests

The service is dependency-free. Run its unit tests with:

```bash
cd service
python3 -m unittest discover -s tests -v
```

The Docker builder stage runs the same tests before compiling the application.

## Container design

- Both stages pin `python:3.12.8-slim-bookworm`; `latest` is not used.
- The builder runs tests and produces bytecode for the runtime stage.
- The final image runs as numeric UID/GID `10001`, not root.
- The Kubernetes container drops all Linux capabilities, blocks privilege escalation, uses the runtime-default seccomp profile, and has a read-only root filesystem.
- The application uses only the Python standard library, reducing dependency and image complexity.

## Resource sizing

Defaults are:

```yaml
requests:
  cpu: 50m
  memory: 64Mi
limits:
  cpu: 250m
  memory: 128Mi
```

This is a small, dependency-free HTTP service with two replicas and no in-process cache. The request reserves modest schedulable capacity while the limit allows short bursts and prevents one instance from monopolizing a kind node. These are starting values; in production I would tune them from CPU throttling, working-set memory, request rate, p95/p99 latency, and restart/OOM data gathered under load.

## Part 4: required evidence workflow

Do not invent Part 4 output. Copy the original `lab/` folder into this repository without modifying `scenario.sh` or `cluster-state/`. Then start a real recording before investigating:

```bash
cd lab
script -q part4-session.log
./scenario.sh up
kubectl get pods -A
kubectl get events -n debug-lab --sort-by=.lastTimestamp
# Continue diagnosis, changing only broken-chart/.
./scenario.sh verify
exit
```

For every one of the six defects, complete `lab/FINDINGS.md` with the exact command and output, symptom, cause, fix, diagnostic path, and successful verification. Review the recording only for accidental secrets or private local paths; do not rewrite it as fabricated evidence.

## Deliberately skipped and risks

- **Part 4 fixes and evidence:** blocked until the original lab handout and a working Docker/kind environment are available. Submitting without them loses the most important debugging section.
- **TLS/certificate automation:** local `demo.local` uses HTTP. Production traffic would need TLS, rotation, and policy.
- **Autoscaling and disruption controls:** no HPA, PodDisruptionBudget, or topology spread; fixed replicas may underperform during spikes or maintenance.
- **NetworkPolicy:** namespace traffic is not restricted by workload identity.
- **Supply-chain controls:** the base image tag is pinned, but a production build should also pin its digest, generate an SBOM, sign provenance, and scan continuously.
- **Persistent observability:** only standard request/container logs are present; no metrics, traces, dashboards, alerts, or SLOs are included.

## Production improvements

I would add immutable registry digests, CI tests and Helm validation, Trivy/SBOM/signing gates, GitOps promotion, TLS with cert-manager, NetworkPolicies, autoscaling, disruption budgets, topology spread, structured telemetry, alerting/SLOs, rollback testing, and separate environment values with controlled secret management.

## How I used AI

Microsoft Copilot was used to interpret the assignment, draft and review the Python service, Dockerfile, Helm templates, idempotent setup logic, Gateway API migration plan, tests, and documentation. I retained a dependency-free service and added projected ConfigMap files so runtime configuration can update without rebuilding the image. Copilot could not run Docker, kind, kubectl, or Helm in the available environment and did not generate Part 4 evidence. Part 4 must be investigated and recorded on the candidate's real cluster, and every file and command must be understood and defended during the live walkthrough.

## Current validation status

Validated in the available Linux workspace:

- Python unit tests
- Python bytecode compilation
- YAML syntax for non-template files
- Bash syntax for `setup.sh`
- required value references and expected repository paths

Not yet validated here:

- Docker image build/runtime
- `helm lint` and rendered Kubernetes schemas
- kind cluster creation and second-run idempotency
- ingress request flow
- the six-defect lab and `./scenario.sh verify`
