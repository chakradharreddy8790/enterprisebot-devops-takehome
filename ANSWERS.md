# Gateway API migration

I would treat the migration as a traffic-shift project rather than an in-place replacement:

1. **Inventory and classify** all ~40 Ingress objects: hosts, paths, TLS secrets, annotations, rewrites, redirects, timeouts, body-size limits, authentication, canaries, and controller-specific snippets. Establish current availability, latency, and error-rate baselines.
2. **Choose and validate a Gateway API implementation** that supports the required features. Install its `GatewayClass` and controller beside ingress-nginx, then create shared `Gateway` resources with equivalent listeners, certificates, policy, observability, and capacity. Do not remove the existing controller.
3. **Translate incrementally** to `HTTPRoute` and implementation-specific policy resources. Validate ownership (`status.parents`), backend references, TLS, path matching, header manipulation, timeouts, and cross-namespace grants in a non-production environment and with automated conformance tests.
4. **Run both data planes in parallel.** For each application, test the new Gateway directly using a temporary hostname or explicit Host-header requests. Compare responses, logs, metrics, traces, and synthetic probes.
5. **Shift traffic gradually** using weighted DNS or another controlled traffic mechanism: canary, then 10/25/50/100 percent. Lower DNS TTL beforehand and pause at each stage. Roll back by restoring traffic to ingress-nginx if SLOs regress.
6. **Retire safely** only after all routes have run stably through the Gateway for an agreed observation window. Remove old Ingress objects, then uninstall ingress-nginx after confirming no traffic or dependencies remain.

Likely breakages are annotation-only behavior, regex/rewrite differences, TLS and redirect semantics, source-IP handling, cross-namespace references, unsupported snippets, default-backend behavior, and observability/dashboard changes.
