
# Findings — Part 4 debug lab

Debugging session recorded in `part4-session.log`.

---

## Defect 1 — Invalid migration Job restart policy

**Symptom:**

Initial `./scenario.sh up` failed with:

```text
Job.batch "migrate" is invalid:
spec.template.spec.restartPolicy: Required value:
valid values: "OnFailure", "Never"


Cause:

The migration Job used:

restartPolicy: Always


Kubernetes Jobs only support Never or OnFailure.

Fix:

Changed it to:

restartPolicy: Never


How I found it:

I ran ./scenario.sh up, read the Kubernetes validation error, and inspected broken-chart/templates/migrate-job.yaml. After the change Helm installed successfully and the verifier later reported:

PASS migrate Job completed

Defect 2 — Non-numeric image user conflicted with runAsNonRoot

Symptom:

Several workloads entered:

CreateContainerConfigError


kubectl describe pod showed:

Error: container has runAsNonRoot and image has non-numeric user (nonroot),
cannot verify user is non-root


Cause:

The image declares:

User=nonroot


while the chart set:

runAsNonRoot: true


without a numeric runAsUser.

Fix:

Removed the problematic runAsNonRoot: true setting from the affected lab workload container security contexts while retaining:

readOnlyRootFilesystem: true
allowPrivilegeEscalation: false
capabilities:
  drop: ["ALL"]


How I found it:

Multiple pods had the same CreateContainerConfigError. kubectl describe showed the exact kubelet error.

I inspected the image and later extracted /etc/passwd, confirming:

nonroot:x:65532:65532:nonroot:/home/nonroot:/sbin/nologin


After the chart change, replacement pods progressed beyond CreateContainerConfigError.

Defect 3 — Worker had no writable cache directory

Symptom:

Worker entered CrashLoopBackOff.

Logs showed:

FATAL: worker could not initialise its cache:
mkdir /var/cache/app: read-only file system


When I tested CACHE_DIR=/tmp, logs showed:

open /tmp/heartbeat: read-only file system


Cause:

The worker requires writable cache storage but the container uses:

readOnlyRootFilesystem: true


Fix:

Set:

CACHE_DIR: "/tmp"


and mounted an emptyDir volume at /tmp.

How I found it:

I used:

kubectl logs <worker-pod> -n debug-lab --previous


The application explicitly reported that it needed a writable cache directory.

After adding writable ephemeral storage, worker stopped CrashLooping.

The verifier later showed:

PASS deployment worker: 1/1 ready
PASS no pods in CrashLoopBackOff

Defect 4 — Application port did not match Kubernetes configuration

Symptom:

Worker was Running but not Ready.

kubectl describe pod showed:

Readiness probe failed:
Get "http://10.244.0.21:8080/healthz":
connect: connection refused


Worker logs showed:

listening on :8081
(image default is 8081; set PORT to override)


Backend showed the same image default.

Cause:

The supplied image listens on port 8081 by default, while the chart Services and probes expected 8080.

Fix:

Added:

PORT: "8080"


to the lab application environment values.

How I found it:

I compared the readiness probe failure with application logs. The probe used 8080 while the application was listening on 8081.

After setting PORT=8080, worker reached:

1/1 Running


and backend/metrics also became Ready.

Defect 5 — Metrics CPU request prevented scheduling

Symptom:

Metrics remained:

Pending


kubectl describe pod showed:

0/1 nodes are available: 1 Insufficient cpu.


The metrics resources were:

requests:
  cpu: "2"
limits:
  cpu: "4"


Cause:

A 2 CPU request could not be scheduled on the single-node kind lab.

Fix:

Changed metrics resources to:

requests:
  cpu: "50m"
  memory: "64Mi"
limits:
  cpu: "200m"
  memory: "128Mi"


How I found it:

Metrics was the only workload still Pending. Scheduler Events reported Insufficient cpu.

After reducing the request, metrics scheduled successfully and the verifier reported:

PASS deployment metrics: 1/1 ready

Defect 6 — Gateway dependency DNS and reporter RBAC

Symptom:

Backend became healthy but gateway readiness returned HTTP 503.

Gateway configuration contained:

BACKEND_URL: "http://backend.default.svc:8080"


The lab runs in namespace debug-lab.

The verifier also showed:

FAIL ServiceAccount debug-lab/reporter cannot list pods


The reporter RoleBinding targeted:

name: default


Cause:

Gateway pointed to the backend Service in the wrong namespace.

Reporter pod-read permissions were granted to the default ServiceAccount instead of the reporter ServiceAccount.

Fix:

Changed gateway to:

BACKEND_URL: "http://backend:8080"


Changed the RoleBinding subject to:

name: reporter


How I found it:

The verifier showed backend itself was healthy while gateway still could not report backend as healthy. Inspecting values.yaml exposed the incorrect backend.default.svc hostname.

After correction:

PASS deployment gateway: 1/1 ready
PASS gateway /status reports backend=ok


For reporter, I inspected rbac.yaml. The Role had get and list permissions for pods, but the RoleBinding targeted the wrong ServiceAccount.

After changing it:

kubectl auth can-i list pods \
  --as=system:serviceaccount:debug-lab:reporter \
  -n debug-lab


returned:

yes


and the verifier reported:

PASS ServiceAccount debug-lab/reporter can list pods

Remaining issue / what I would try next

I reset and reinstalled the lab from a clean namespace:

./scenario.sh reset
./scenario.sh up
sleep 15
./scenario.sh verify


The clean verification result was:

PASS migrate Job completed
PASS deployment backend: 1/1 ready
PASS deployment gateway: 1/1 ready
PASS deployment worker: 1/1 ready
FAIL deployment reporter: 0/1 ready
PASS deployment metrics: 1/1 ready
PASS no pods in CrashLoopBackOff
PASS ServiceAccount debug-lab/reporter can list pods
PASS backend answers on http://backend:8080/healthz
PASS gateway /status reports backend=ok
FAIL reporter /report does not return a pod count

2 check(s) failing, 9 passing.


Reporter RBAC is working, but reporter logs still show:

pod list failed: parse pod list: unexpected end of JSON input


I independently confirmed that the ServiceAccount is allowed to list pods:

kubectl auth can-i list pods \
  --as=system:serviceaccount:debug-lab:reporter \
  -n debug-lab

yes


I also confirmed that the Kubernetes API returns a valid pod list:

kubectl get --raw '/api/v1/namespaces/debug-lab/pods'


which returned JSON beginning with:

{"kind":"PodList","apiVersion":"v1", ...}


The reporter pod has:

serviceAccountName: reporter
a projected ServiceAccount token
the token mounted at /var/run/secrets/kubernetes.io/serviceaccount
NAMESPACE=debug-lab
PORT=8080

Given more time, my next step would be to reproduce the reporter binary's exact authenticated Kubernetes API HTTP request from an ephemeral debug container using the reporter ServiceAccount token and CA certificate, and compare the raw response/body with what the reporter attempts to decode.

I deliberately did not modify cluster-state/, change the supplied image, weaken reporter RBAC, or disable workloads just to hide the remaining symptom.