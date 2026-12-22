# Learning Kubernetes debugging with this catalogue

Break the shop on purpose, find the cause by hand, then check yourself:

```bash
make cluster                                    # once
export KUBECONFIG=$PWD/.state/admin.kubeconfig  # this cluster only, your own config is untouched
.venv/bin/python -m incident_bench inject oom_killed --variant 1
kubectl config set-context --current --namespace shop
# ... investigate ...
.venv/bin/python -m incident_bench revert oom_killed --variant 1
```

`python -m incident_bench list` shows every fault and variant (spoilers: it prints the answers).

## The routine

Work from cheap and broad to narrow. Most incidents fall out in the first three commands.

```bash
kubectl get pods                    # STATUS, READY and RESTARTS already split the problem space
kubectl get deploy,svc,endpoints    # anything at 0 replicas? any Service with no endpoints?
kubectl get events --sort-by=.lastTimestamp | tail -20
kubectl describe pod <pod>          # events at the bottom: scheduler, image pulls, probes
kubectl logs <pod> [--previous]     # --previous is the crashed container, not the new one
kubectl logs deploy/prober --tail 5 # what a user sees right now
```

A useful first question: **is the pod not starting, not ready, or green but wrong?**

| What you see | Stage that failed | Look at |
|---|---|---|
| `Pending` | scheduling | `describe pod`, then node capacity and labels |
| `ImagePullBackOff`, `CreateContainerConfigError` | kubelet preparing the container | `describe pod` |
| `CrashLoopBackOff`, `OOMKilled` | the process itself | `logs --previous`, last state |
| `Running` but `0/1` | readiness | the probe versus the app |
| All green, users unhappy | networking, config or the release | endpoints, policies, logs, rollout history |

## Pods that never start

### `image_pull`: the image cannot be pulled
```bash
kubectl describe pod <pod>    # "Failed to pull image ...": the exact reference and the reason
kubectl get deploy model -o jsonpath='{.spec.template.spec.containers[0].image}'
kubectl rollout history deploy/model
```
`ErrImagePull` is the failure; `ImagePullBackOff` is the kubelet waiting before it retries. Read
the reason: *not found* means a wrong tag, *unauthorized* a missing pull secret, *no such host* a
wrong registry or DNS. **Fix:** correct the tag, or `kubectl rollout undo deploy/model`.

### `missing_secret`: a referenced Secret does not exist
```bash
kubectl get pods              # CreateContainerConfigError: there was never a process, so no logs
kubectl describe pod <pod>    # secret "redis-auth" not found
kubectl get secrets
```
Running pods keep working after a Secret is deleted, because env vars are resolved only when the
container is created. So the outage starts at the next restart, perhaps days later. **Fix:**
recreate the Secret; the kubelet retries on its own.

### `unschedulable`: no node fits
```bash
kubectl describe pod <pod>    # FailedScheduling: "Insufficient cpu" / "didn't match ... selector"
kubectl describe node | grep -A8 "Allocated resources"
kubectl get nodes --show-labels
```
The scheduler compares **requests**, not actual usage, with what is allocatable. An idle node can
still be "full". **Fix:** lower the request, correct the nodeSelector, or add a node.

## Pods that start and die

### `oom_killed`: over the memory limit
```bash
kubectl describe pod <pod>    # Last State: Terminated, Reason: OOMKilled, Exit Code: 137
kubectl logs <pod> --previous # often ends abruptly: SIGKILL cannot be caught or logged
```
137 = 128 + signal 9. Memory cannot be throttled the way CPU can, so the kernel kills. **Fix:**
raise the limit if the use is legitimate (here, loading "weights"); otherwise find the leak.

### `bad_config` variant 1: crash on a wrong value
```bash
kubectl logs <pod> --previous # "cannot load model MODEL_PATH=/models/sentiment-v2.json"
kubectl get configmap model-config -o yaml
```
**Fix:** edit the ConfigMap, then `kubectl rollout restart deploy/model`. Values used as env vars
do not reload by themselves.

## Running but not ready

### `readiness_probe`: the probe is wrong, the app is fine
```bash
kubectl get pods              # 0/1 Running, RESTARTS 0
kubectl describe pod <pod>    # "Readiness probe failed: HTTP probe failed with statuscode: 404"
kubectl logs <pod>            # healthy: "listening on 8080"
kubectl port-forward <pod> 8080 # test the app yourself, bypassing the Service
```
A failing *readiness* probe removes the pod from Service endpoints. A failing *liveness* probe
restarts it. That is why there are no restarts here. **Fix:** the probe's path or port.

## Pods look fine, traffic does not flow

Follow the request one hop at a time: prober → gateway → model, gateway → redis.

### `service_selector`: the Service points at nothing
```bash
kubectl get endpoints         # model   <none>
kubectl get svc -o wide       # SELECTOR column
kubectl get pods --show-labels
```
A Service is only a label query. Kubernetes accepts one that matches nothing without a warning.
The caller sees *connection refused*. **Fix:** make the selector match the pod labels.

### `scaled_to_zero`: the dependency is not running
```bash
kubectl get deploy            # redis   0/0
kubectl describe deploy redis # events: "Scaled down replica set ... from 1 to 0"
```
It is easy to miss, because `kubectl get pods` lists what exists and not what is absent. It also
gives the same empty endpoints as a bad selector. **Fix:** `kubectl scale deploy/redis --replicas=1`.

### `network_policy`: allowed peers do not match the caller
```bash
kubectl get networkpolicy
kubectl describe networkpolicy model-ingress  # "From: PodSelector: app=api"
kubectl get pods --show-labels                # the gateway is app=gateway
```
With a CNI that drops packets the clue is a **timeout**, where a missing endpoint gives an instant
*refused*. But some CNIs reject: with the kube-router fallback of this repo you see *Connection
refused* here too. So a timeout suggests a policy, and a refusal does not rule one out. Once
any policy selects a pod, everything not explicitly allowed is denied. **Fix:** the peer selector.

### `bad_config` variant 0: wrong port in a URL
```bash
kubectl logs deploy/gateway   # "model http://model:8000: ..."
kubectl get svc model         # it serves 8080
kubectl get configmap gateway-config -o yaml
```
Compare the address in the error with the Service that really exists.

## Everything is green, users are not happy

### `cpu_throttling`: slow, not down
```bash
kubectl logs deploy/prober --tail 5   # result=slow latency_ms=...
kubectl get deploy -o custom-columns=NAME:.metadata.name,CPU:..limits.cpu   # 20m
kubectl top pod                       # needs metrics-server, which is not installed here
```
A CPU limit is a quota per 100 ms period: `20m` allows 2 ms of work, then the process is frozen
until the next period. Nothing crashes and no event is emitted. In production, alert on
`container_cpu_cfs_throttled_periods_total`. **Fix:** raise or remove the CPU limit.

### `bad_app_version`: a bad release
```bash
kubectl logs deploy/prober --tail 5   # expected=positive got=negative
kubectl rollout history deploy/model
kubectl get rs -o wide                # old 1.0.0 at 0 replicas, new 1.1.0 at 1
kubectl logs deploy/model --tail 5    # compare inputs with scores
```
Probes check that a process answers, not that its answers are right. This is *the* ML-serving
failure: a bad model passes every infrastructure check. **Fix:** `kubectl rollout undo
deploy/model`. **Prevent:** a known-answer check in the pipeline, or a canary.

### `bad_config` variant 2: wrong threshold
The symptom is the same as a bad release, but no image changed. The model log prints
`score=4 threshold=50.0`, which leads to `kubectl get configmap model-config -o yaml`.

## Not every page is an incident: `none`

The controls include a harmless gateway restart and an extra model replica. Both leave events and
new pods. "Something changed recently" is a lead, not a cause: confirm that users are affected
before you roll anything back.

## Try next

1. Read `deploy/rbac.yaml`, then run
   `kubectl --kubeconfig .state/viewer.kubeconfig auth can-i --list -n shop`.
2. Add a twelfth fault: a failing *liveness* probe. How do its symptoms differ from readiness?
3. Install metrics-server and find the throttled pod with `kubectl top`.
