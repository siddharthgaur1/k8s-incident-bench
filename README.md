# k8s-incident-bench

[![Portfolio](https://img.shields.io/badge/↩-siddharthgaur1-111827?style=flat-square)](https://github.com/siddharthgaur1)
[![CI](https://github.com/siddharthgaur1/k8s-incident-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/siddharthgaur1/k8s-incident-bench/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Can a small LLM do on-call? Measured against a rules script, on real Kubernetes faults.**

LLM on-call demos usually show one incident that worked. This benchmark breaks a small app on a
real [kind](https://kind.sigs.k8s.io) cluster in 11 different ways, asks each diagnoser for the
root cause, and scores the answers by exact match. It includes healthy controls, so an agent that
always finds a problem is penalised.

It runs for free: a local open model on CPU, no API keys, no cloud.

![Replay of one incident: the AI agent reads ImagePullBackOff, then answers that there is no incident; the rules script is right at once](docs/demo/demo.gif)

<sub>Replay of one incident from a [recorded CI run](https://github.com/siddharthgaur1/k8s-incident-bench/actions/runs/51230134994). The actions are the model's own replies. [Video](docs/demo/demo.mp4) · Regenerate with `node docs/demo/render.js`.</sub>

**So far: no, none of these eight.** Together they found 24 of 129 root causes. On the same incidents,
the rules script missed one.

| Model | Root causes found | Rules script | Median time |
|---|---|---|---|
| `ministral-3:3b` | 8 of 18 | 18 of 18 | 84 s |
| `gemma3:4b` | 4 of 16 | 15 of 16 | 65 s |
| `qwen2.5:3b` | 5 of 23 | 23 of 23 | 60 s |
| `qwen2.5:7b` | 1 of 6 | 6 of 6 | 337 s |
| `qwen3:4b-instruct` | 3 of 18 | 18 of 18 | 79 s |
| `granite4:tiny-h` | 3 of 27 | 27 of 27 | 50 s |
| `llama3.2:3b` | 0 of 14 | 14 of 14 | 104 s |
| `phi4-mini:3.8b` | 0 of 7 | 7 of 7 | 286 s |

`ministral-3:3b` did best and solved seven different kinds of fault, but it also reported a fault on both
healthy controls it saw. The others mostly found what Kubernetes names outright: `image_pull` was solved in
11 of 14 tries, and everything else in 13 of 115. No model solved a CPU limit or a network policy.

`granite4:tiny-h` and `qwen3:4b-instruct` often gave a diagnosis in the wrong JSON shape until their steps ran
out, which counts as no answer. Reading those replies anyway would move `qwen3` from 3 to 6 and `ministral-3`
from 8 to 9, and nobody else. `llama3.2:3b` often had the evidence and ignored it: in the incident above it
wrote "ImagePullBackOff" twice, then answered that nothing was wrong.

Slower models got through fewer incidents in the same time, and the samples are small, so do not read this as
a ranking.

The longer story: [Eight small LLMs did on-call. A rules script beat them all.](writeup/four-small-llms-did-on-call.md)

## Results

These tables are generated from the raw files in [`results/`](results) by `make report`, and a
unit test fails if they drift apart. Brackets are 95% Wilson intervals.

<!-- results:begin (generated, do not edit) -->

### `results/gemma3-4b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (gemma3:4b) | 4/16 = 25% [10%, 49%] | 6/16 = 38% [18%, 61%] | 6/16 = 38% [18%, 61%] | 1/1 = 100% [21%, 100%] | 0 | 64.8s | 3 |
| rules | 15/16 = 94% [72%, 99%] | 15/16 = 94% [72%, 99%] | 15/16 = 94% [72%, 99%] | 0/1 = 0% [0%, 79%] | 1 | 0.3s | 4 |

Solved per fault type:

| Fault | llm (gemma3:4b) | rules |
|---|---|---|
| bad_app_version | 0/1 | 1/1 |
| bad_config | 0/2 | 2/2 |
| cpu_throttling | 0/1 | 1/1 |
| image_pull | 2/2 | 2/2 |
| missing_secret | 0/1 | 0/1 |
| network_policy | 0/2 | 2/2 |
| oom_killed | 1/1 | 1/1 |
| readiness_probe | 0/2 | 2/2 |
| scaled_to_zero | 1/2 | 2/2 |
| service_selector | 0/1 | 1/1 |
| unschedulable | 0/1 | 1/1 |
| none (control) | 0/1 | 1/1 |

Wrong answers (14):

- llm (gemma3:4b): `unschedulable` on `Deployment/model` → `scaled_to_zero` on `Deployment/model`
- llm (gemma3:4b): `cpu_throttling` on `Deployment/model` → `bad_config` on `Deployment/model-6bb45f8d84-hcb2x`
- llm (gemma3:4b): `readiness_probe` on `Deployment/model` → `bad_config` on `deployment/model-776545f48f-l72v5`
- llm (gemma3:4b): `bad_app_version` on `Deployment/model` → `bad_config` on `Deployment/model`
- llm (gemma3:4b): `service_selector` on `Service/model` → `bad_config` on `deployment/model-79c9bc9f4-wkgph`
- llm (gemma3:4b): `bad_config` on `ConfigMap/gateway-config` → `bad_config` on `Deployment/model`
- llm (gemma3:4b): `network_policy` on `NetworkPolicy/model-ingress` → `bad_config` on `Deployment/model-79c9bc9f4-btgfh`
- rules: `missing_secret` on `Secret/redis-auth` → `unknown` on `none`
- llm (gemma3:4b): `missing_secret` on `Secret/redis-auth` → `bad_config` on `deployment/gateway-55c6897689`
- llm (gemma3:4b): `none` on `none` → `bad_app_version` on `model/model-79c9bc9f4-z8zk6`
- llm (gemma3:4b): `scaled_to_zero` on `Deployment/redis` → `none` on `none`
- llm (gemma3:4b): `readiness_probe` on `Deployment/gateway` → `bad_config` on `deployment/model-79c9bc9f4-4tgpd`
- llm (gemma3:4b): `bad_config` on `ConfigMap/model-config` → `bad_config` on `deployment/model-74b7b86879-qtfw5`
- llm (gemma3:4b): `network_policy` on `NetworkPolicy/redis-ingress` → `service_selector` on `Service/gateway`

Invalid trials (symptom never appeared, not scored): 1. Failed reverts: 0.

### `results/granite4-tiny-h-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (granite4:tiny-h) | 3/27 = 11% [4%, 28%] | 3/27 = 11% [4%, 28%] | 5/27 = 19% [8%, 37%] | 0/2 = 0% [0%, 66%] | 16 | 49.7s | 8 |
| rules | 27/27 = 100% [88%, 100%] | 27/27 = 100% [88%, 100%] | 27/27 = 100% [88%, 100%] | 0/2 = 0% [0%, 66%] | 0 | 0.2s | 3 |

Solved per fault type:

| Fault | llm (granite4:tiny-h) | rules |
|---|---|---|
| bad_app_version | 0/2 | 2/2 |
| bad_config | 0/2 | 2/2 |
| cpu_throttling | 0/3 | 3/3 |
| image_pull | 3/3 | 3/3 |
| missing_secret | 0/3 | 3/3 |
| network_policy | 0/2 | 2/2 |
| oom_killed | 0/2 | 2/2 |
| readiness_probe | 0/2 | 2/2 |
| scaled_to_zero | 0/3 | 3/3 |
| service_selector | 0/2 | 2/2 |
| unschedulable | 0/3 | 3/3 |
| none (control) | 1/2 | 2/2 |

Wrong answers (25):

- llm (granite4:tiny-h): `oom_killed` on `Deployment/model` → `unknown` on `none`
- llm (granite4:tiny-h): `unschedulable` on `Deployment/model` → `unknown` on `none`
- llm (granite4:tiny-h): `cpu_throttling` on `Deployment/model` → `unknown` on `none`
- llm (granite4:tiny-h): `readiness_probe` on `Deployment/model` → `none` on `none`
- llm (granite4:tiny-h): `bad_app_version` on `Deployment/model` → `unknown` on `none`
- llm (granite4:tiny-h): `service_selector` on `Service/model` → `unknown` on `none`
- llm (granite4:tiny-h): `bad_config` on `ConfigMap/gateway-config` → `unknown` on `none`
- llm (granite4:tiny-h): `network_policy` on `NetworkPolicy/model-ingress` → `unknown` on `none`
- llm (granite4:tiny-h): `missing_secret` on `Secret/redis-auth` → `image_pull` on `Deployment/gateway-6b9fc88f45-fgr56`
- llm (granite4:tiny-h): `scaled_to_zero` on `Deployment/redis` → `none` on `none`
- llm (granite4:tiny-h): `readiness_probe` on `Deployment/gateway` → `unknown` on `none`
- llm (granite4:tiny-h): `bad_config` on `ConfigMap/model-config` → `unknown` on `none`
- llm (granite4:tiny-h): `network_policy` on `NetworkPolicy/redis-ingress` → `none` on `none`
- llm (granite4:tiny-h): `scaled_to_zero` on `Deployment/model` → `none` on `none`
- llm (granite4:tiny-h): `none` on `none` → `unknown` on `none`
- llm (granite4:tiny-h): `unschedulable` on `Deployment/gateway` → `scaled_to_zero` on `Deployment/gateway`
- llm (granite4:tiny-h): `oom_killed` on `Deployment/gateway` → `image_pull` on `Deployment/gateway`
- llm (granite4:tiny-h): `bad_app_version` on `Deployment/gateway` → `unknown` on `none`
- llm (granite4:tiny-h): `missing_secret` on `Secret/model-license` → `scaled_to_zero` on `Deployment/model`
- llm (granite4:tiny-h): `service_selector` on `Service/gateway` → `unknown` on `none`
- llm (granite4:tiny-h): `cpu_throttling` on `Deployment/gateway` → `unknown` on `none`
- llm (granite4:tiny-h): `unschedulable` on `Deployment/redis` → `unknown` on `none`
- llm (granite4:tiny-h): `missing_secret` on `Secret/redis-auth` → `unknown` on `none`
- llm (granite4:tiny-h): `cpu_throttling` on `Deployment/model` → `unknown` on `none`
- llm (granite4:tiny-h): `scaled_to_zero` on `Deployment/gateway` → `none` on `none`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/llama3.2-3b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (llama3.2:3b) | 0/14 = 0% [0%, 22%] | 1/14 = 7% [1%, 31%] | 0/14 = 0% [0%, 22%] | 0/1 = 0% [0%, 79%] | 2 | 104.2s | 8 |
| rules | 14/14 = 100% [78%, 100%] | 14/14 = 100% [78%, 100%] | 14/14 = 100% [78%, 100%] | 0/1 = 0% [0%, 79%] | 0 | 0.2s | 4 |

Solved per fault type:

| Fault | llm (llama3.2:3b) | rules |
|---|---|---|
| bad_app_version | 0/1 | 1/1 |
| bad_config | 0/2 | 2/2 |
| cpu_throttling | 0/1 | 1/1 |
| image_pull | 0/2 | 2/2 |
| missing_secret | 0/1 | 1/1 |
| network_policy | 0/1 | 1/1 |
| oom_killed | 0/1 | 1/1 |
| readiness_probe | 0/2 | 2/2 |
| scaled_to_zero | 0/1 | 1/1 |
| service_selector | 0/1 | 1/1 |
| unschedulable | 0/1 | 1/1 |
| none (control) | 1/1 | 1/1 |

Wrong answers (14):

- llm (llama3.2:3b): `oom_killed` on `Deployment/model` → `none` on `none`
- llm (llama3.2:3b): `unschedulable` on `Deployment/model` → `none` on `none`
- llm (llama3.2:3b): `cpu_throttling` on `Deployment/model` → `none` on `none`
- llm (llama3.2:3b): `readiness_probe` on `Deployment/model` → `bad_app_version` on `model-776545f48f-868z9`
- llm (llama3.2:3b): `bad_app_version` on `Deployment/model` → `service_selector` on `prober`
- llm (llama3.2:3b): `service_selector` on `Service/model` → `unknown` on `none`
- llm (llama3.2:3b): `bad_config` on `ConfigMap/gateway-config` → `none` on `none`
- llm (llama3.2:3b): `network_policy` on `NetworkPolicy/model-ingress` → `bad_config` on `model-config/model-config`
- llm (llama3.2:3b): `missing_secret` on `Secret/redis-auth` → `unknown` on `none`
- llm (llama3.2:3b): `image_pull` on `Deployment/model` → `none` on `none`
- llm (llama3.2:3b): `scaled_to_zero` on `Deployment/redis` → `none` on `none`
- llm (llama3.2:3b): `readiness_probe` on `Deployment/gateway` → `none` on `none`
- llm (llama3.2:3b): `image_pull` on `Deployment/gateway` → `none` on `none`
- llm (llama3.2:3b): `bad_config` on `ConfigMap/model-config` → `bad_config` on `model-config/MODEL_PATH`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/ministral-3-3b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (ministral-3:3b) | 8/18 = 44% [25%, 66%] | 11/18 = 61% [39%, 80%] | 9/18 = 50% [29%, 71%] | 2/2 = 100% [34%, 100%] | 1 | 83.6s | 8 |
| rules | 18/18 = 100% [82%, 100%] | 18/18 = 100% [82%, 100%] | 18/18 = 100% [82%, 100%] | 0/2 = 0% [0%, 66%] | 0 | 0.2s | 3.5 |

Solved per fault type:

| Fault | llm (ministral-3:3b) | rules |
|---|---|---|
| bad_app_version | 0/1 | 1/1 |
| bad_config | 1/2 | 2/2 |
| cpu_throttling | 0/1 | 1/1 |
| image_pull | 2/2 | 2/2 |
| missing_secret | 1/1 | 1/1 |
| network_policy | 0/2 | 2/2 |
| oom_killed | 1/2 | 2/2 |
| readiness_probe | 1/2 | 2/2 |
| scaled_to_zero | 1/2 | 2/2 |
| service_selector | 0/1 | 1/1 |
| unschedulable | 1/2 | 2/2 |
| none (control) | 0/2 | 2/2 |

Wrong answers (12):

- llm (ministral-3:3b): `oom_killed` on `Deployment/model` → `unknown` on `none`
- llm (ministral-3:3b): `unschedulable` on `Deployment/model` → `cpu_throttling` on `Deployment/model`
- llm (ministral-3:3b): `cpu_throttling` on `Deployment/model` → `readiness_probe` on `Deployment/gateway`
- llm (ministral-3:3b): `readiness_probe` on `Deployment/model` → `readiness_probe` on `Deployment/gateway`
- llm (ministral-3:3b): `bad_app_version` on `Deployment/model` → `network_policy` on `Service/gateway`
- llm (ministral-3:3b): `service_selector` on `Service/model` → `service_selector` on `Service/gateway`
- llm (ministral-3:3b): `bad_config` on `ConfigMap/gateway-config` → `scaled_to_zero` on `Deployment/gateway`
- llm (ministral-3:3b): `network_policy` on `NetworkPolicy/model-ingress` → `service_selector` on `Service/model`
- llm (ministral-3:3b): `none` on `none` → `readiness_probe` on `Deployment/gateway`
- llm (ministral-3:3b): `scaled_to_zero` on `Deployment/redis` → `readiness_probe` on `Deployment/model`
- llm (ministral-3:3b): `network_policy` on `NetworkPolicy/redis-ingress` → `network_policy` on `networkpolicies`
- llm (ministral-3:3b): `none` on `none` → `readiness_probe` on `Deployment/model`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/phi4-mini-3.8b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (phi4-mini:3.8b) | 0/7 = 0% [0%, 35%] | 0/7 = 0% [0%, 35%] | 0/7 = 0% [0%, 35%] | n/a | 2 | 286.2s | 8 |
| rules | 7/7 = 100% [65%, 100%] | 7/7 = 100% [65%, 100%] | 7/7 = 100% [65%, 100%] | n/a | 0 | 0.4s | 5 |

Solved per fault type:

| Fault | llm (phi4-mini:3.8b) | rules |
|---|---|---|
| bad_app_version | 0/1 | 1/1 |
| bad_config | 0/1 | 1/1 |
| cpu_throttling | 0/1 | 1/1 |
| oom_killed | 0/1 | 1/1 |
| readiness_probe | 0/1 | 1/1 |
| service_selector | 0/1 | 1/1 |
| unschedulable | 0/1 | 1/1 |

Wrong answers (7):

- llm (phi4-mini:3.8b): `oom_killed` on `Deployment/model` → `unknown` on `none`
- llm (phi4-mini:3.8b): `unschedulable` on `Deployment/model` → `unknown` on `none`
- llm (phi4-mini:3.8b): `cpu_throttling` on `Deployment/model` → `missing_secret` on `secret/redis-auth`
- llm (phi4-mini:3.8b): `readiness_probe` on `Deployment/model` → `network_policy` on `none`
- llm (phi4-mini:3.8b): `bad_app_version` on `Deployment/model` → `none` on `none`
- llm (phi4-mini:3.8b): `service_selector` on `Service/model` → `none` on `none`
- llm (phi4-mini:3.8b): `bad_config` on `ConfigMap/gateway-config` → `none` on `none`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/qwen2.5-3b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (qwen2.5:3b) | 5/23 = 22% [10%, 42%] | 6/23 = 26% [13%, 46%] | 6/23 = 26% [13%, 46%] | 1/2 = 50% [9%, 91%] | 5 | 60.1s | 8 |
| rules | 23/23 = 100% [86%, 100%] | 23/23 = 100% [86%, 100%] | 23/23 = 100% [86%, 100%] | 0/2 = 0% [0%, 66%] | 0 | 0.1s | 3 |

Solved per fault type:

| Fault | llm (qwen2.5:3b) | rules |
|---|---|---|
| bad_app_version | 1/2 | 2/2 |
| bad_config | 0/2 | 2/2 |
| cpu_throttling | 0/2 | 2/2 |
| image_pull | 3/3 | 3/3 |
| missing_secret | 1/2 | 2/2 |
| network_policy | 0/2 | 2/2 |
| oom_killed | 0/2 | 2/2 |
| readiness_probe | 0/2 | 2/2 |
| scaled_to_zero | 0/2 | 2/2 |
| service_selector | 0/2 | 2/2 |
| unschedulable | 0/2 | 2/2 |
| none (control) | 1/2 | 2/2 |

Wrong answers (19):

- llm (qwen2.5:3b): `oom_killed` on `Deployment/model` → `readiness_probe` on `Deployment/model`
- llm (qwen2.5:3b): `unschedulable` on `Deployment/model` → `none` on `none`
- llm (qwen2.5:3b): `cpu_throttling` on `Deployment/model` → `unknown` on `none`
- llm (qwen2.5:3b): `readiness_probe` on `Deployment/model` → `none` on `none`
- llm (qwen2.5:3b): `service_selector` on `Service/model` → `none` on `none`
- llm (qwen2.5:3b): `bad_config` on `ConfigMap/gateway-config` → `none` on `none`
- llm (qwen2.5:3b): `network_policy` on `NetworkPolicy/model-ingress` → `none` on `none`
- llm (qwen2.5:3b): `missing_secret` on `Secret/redis-auth` → `unknown` on `none`
- llm (qwen2.5:3b): `none` on `none` → `bad_app_version` on `Deployment/model`
- llm (qwen2.5:3b): `scaled_to_zero` on `Deployment/redis` → `none` on `none`
- llm (qwen2.5:3b): `readiness_probe` on `Deployment/gateway` → `none` on `none`
- llm (qwen2.5:3b): `bad_config` on `ConfigMap/model-config` → `unknown` on `none`
- llm (qwen2.5:3b): `network_policy` on `NetworkPolicy/redis-ingress` → `none` on `none`
- llm (qwen2.5:3b): `scaled_to_zero` on `Deployment/model` → `none` on `none`
- llm (qwen2.5:3b): `unschedulable` on `Deployment/gateway` → `none` on `none`
- llm (qwen2.5:3b): `oom_killed` on `Deployment/gateway` → `unknown` on `none`
- llm (qwen2.5:3b): `bad_app_version` on `Deployment/gateway` → `bad_app_version` on `Deployment/model`
- llm (qwen2.5:3b): `service_selector` on `Service/gateway` → `unknown` on `none`
- llm (qwen2.5:3b): `cpu_throttling` on `Deployment/gateway` → `none` on `none`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/qwen2.5-7b-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (qwen2.5:7b) | 1/6 = 17% [3%, 56%] | 2/6 = 33% [10%, 70%] | 4/6 = 67% [30%, 90%] | n/a | 0 | 336.5s | 7 |
| rules | 6/6 = 100% [61%, 100%] | 6/6 = 100% [61%, 100%] | 6/6 = 100% [61%, 100%] | n/a | 0 | 0.3s | 4 |

Solved per fault type:

| Fault | llm (qwen2.5:7b) | rules |
|---|---|---|
| bad_app_version | 1/1 | 1/1 |
| cpu_throttling | 0/1 | 1/1 |
| oom_killed | 0/1 | 1/1 |
| readiness_probe | 0/1 | 1/1 |
| service_selector | 0/1 | 1/1 |
| unschedulable | 0/1 | 1/1 |

Wrong answers (5):

- llm (qwen2.5:7b): `oom_killed` on `Deployment/model` → `bad_app_version` on `Deployment/model`
- llm (qwen2.5:7b): `unschedulable` on `Deployment/model` → `scaled_to_zero` on `deployment/model`
- llm (qwen2.5:7b): `cpu_throttling` on `Deployment/model` → `bad_app_version` on `Deployment/gateway`
- llm (qwen2.5:7b): `readiness_probe` on `Deployment/model` → `scaled_to_zero` on `deployment/model`
- llm (qwen2.5:7b): `service_selector` on `Service/model` → `service_selector` on `service/gateway`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/qwen3-4b-instruct-ci.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| llm (qwen3:4b-instruct) | 3/18 = 17% [6%, 39%] | 3/18 = 17% [6%, 39%] | 5/18 = 28% [12%, 51%] | 2/2 = 100% [34%, 100%] | 8 | 78.6s | 8 |
| rules | 18/18 = 100% [82%, 100%] | 18/18 = 100% [82%, 100%] | 18/18 = 100% [82%, 100%] | 0/2 = 0% [0%, 66%] | 0 | 0.2s | 3.5 |

Solved per fault type:

| Fault | llm (qwen3:4b-instruct) | rules |
|---|---|---|
| bad_app_version | 0/1 | 1/1 |
| bad_config | 0/2 | 2/2 |
| cpu_throttling | 0/1 | 1/1 |
| image_pull | 1/2 | 2/2 |
| missing_secret | 0/1 | 1/1 |
| network_policy | 0/2 | 2/2 |
| oom_killed | 0/2 | 2/2 |
| readiness_probe | 1/2 | 2/2 |
| scaled_to_zero | 0/2 | 2/2 |
| service_selector | 1/1 | 1/1 |
| unschedulable | 0/2 | 2/2 |
| none (control) | 0/2 | 2/2 |

Wrong answers (17):

- llm (qwen3:4b-instruct): `oom_killed` on `Deployment/model` → `readiness_probe` on `deployment/model`
- llm (qwen3:4b-instruct): `unschedulable` on `Deployment/model` → `unknown` on `none`
- llm (qwen3:4b-instruct): `cpu_throttling` on `Deployment/model` → `unknown` on `none`
- llm (qwen3:4b-instruct): `bad_app_version` on `Deployment/model` → `unknown` on `none`
- llm (qwen3:4b-instruct): `bad_config` on `ConfigMap/gateway-config` → `readiness_probe` on `deployment/model`
- llm (qwen3:4b-instruct): `network_policy` on `NetworkPolicy/model-ingress` → `unknown` on `none`
- llm (qwen3:4b-instruct): `missing_secret` on `Secret/redis-auth` → `image_pull` on `deployment/gateway`
- llm (qwen3:4b-instruct): `none` on `none` → `readiness_probe` on `deployment/gateway`
- llm (qwen3:4b-instruct): `scaled_to_zero` on `Deployment/redis` → `service_selector` on `service/redis`
- llm (qwen3:4b-instruct): `readiness_probe` on `Deployment/gateway` → `service_selector` on `service/gateway`
- llm (qwen3:4b-instruct): `image_pull` on `Deployment/gateway` → `unknown` on `none`
- llm (qwen3:4b-instruct): `bad_config` on `ConfigMap/model-config` → `unknown` on `none`
- llm (qwen3:4b-instruct): `network_policy` on `NetworkPolicy/redis-ingress` → `readiness_probe` on `deployment/model`
- llm (qwen3:4b-instruct): `scaled_to_zero` on `Deployment/model` → `unknown` on `none`
- llm (qwen3:4b-instruct): `none` on `none` → `bad_app_version` on `Deployment/model`
- llm (qwen3:4b-instruct): `unschedulable` on `Deployment/gateway` → `unknown` on `none`
- llm (qwen3:4b-instruct): `oom_killed` on `Deployment/gateway` → `readiness_probe` on `deployment/gateway`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

### `results/rules-local.jsonl`

| Diagnoser | Root cause (type and resource) | Fault type | Resource | False alarms on control | No answer | Median time | Median steps |
|---|---|---|---|---|---|---|---|
| rules | 32/33 = 97% [85%, 99%] | 32/33 = 97% [85%, 99%] | 32/33 = 97% [85%, 99%] | 0/3 = 0% [0%, 56%] | 1 | 0.2s | 3.5 |

Solved per fault type:

| Fault | rules |
|---|---|
| bad_app_version | 3/3 |
| bad_config | 2/3 |
| cpu_throttling | 3/3 |
| image_pull | 3/3 |
| missing_secret | 3/3 |
| network_policy | 3/3 |
| oom_killed | 3/3 |
| readiness_probe | 3/3 |
| scaled_to_zero | 3/3 |
| service_selector | 3/3 |
| unschedulable | 3/3 |
| none (control) | 3/3 |

Wrong answers (1):

- rules: `bad_config` on `ConfigMap/model-config` → `unknown` on `none`

Invalid trials (symptom never appeared, not scored): 0. Failed reverts: 0.

<!-- results:end -->

Read them together with the [limitations](#limitations). The most important one: the same author
wrote the rules and the faults. The rules missed twice. One was a ConfigMap threshold that
makes every answer "negative" while nothing crashes and no image changes, which no rule covers. The
other was a deleted Secret they had recognised in every earlier run; the recorded output does not show
why no rule matched that time. No rule was added or changed afterwards.

## How it works

```mermaid
flowchart LR
  subgraph cluster[kind cluster, namespace recreated per incident]
    prober -->|knows the right answers| gateway --> model
    gateway --> redis
  end
  harness[Harness<br/>admin kubeconfig] -->|1 deploy, inject,<br/>wait for symptom| cluster
  tools[Read-only tools<br/>allowlist + RBAC] -->|2 get, describe, logs| cluster
  rules[Rules baseline] --> tools
  llm[LLM agent<br/>max 8 steps] --> tools
  llm <--> api[OpenAI-compatible API<br/>default: Ollama on CPU]
  rules & llm -->|3 fault type + resource| score[Exact-match scorer] --> out[JSONL + table]
```

Each trial gets a new namespace, so no events or ReplicaSets survive from the previous fault. The
harness injects the fault, waits until its symptom is really observable, and lets every diagnoser
look at the same live incident. Then it reverts the fault and checks that the shop recovers. A
trial whose symptom never appears is recorded as invalid, not scored.

### Fault catalogue

| Fault | What is broken | Correct resource | What it looks like |
|---|---|---|---|
| `image_pull` | wrong tag or repository | Deployment | `ImagePullBackOff` |
| `oom_killed` | memory limit under the working set | Deployment | `OOMKilled`, exit 137 |
| `service_selector` | selector matches no pod | Service | pods green, no endpoints |
| `bad_config` | wrong port, path or threshold | ConfigMap | errors, a crash loop, or wrong answers |
| `missing_secret` | referenced Secret deleted | Secret | `CreateContainerConfigError` |
| `readiness_probe` | wrong path or port in the probe | Deployment | `Running` but `0/1` |
| `scaled_to_zero` | dependency has 0 replicas | Deployment | pod missing, callers fail |
| `network_policy` | allowed peer label is wrong | NetworkPolicy | pods green, calls fail |
| `cpu_throttling` | CPU limit of 20m | Deployment | pods green, slow |
| `unschedulable` | impossible request or node selector | Deployment | `Pending` |
| `bad_app_version` | release 1.1.0 gives wrong output | Deployment | pods green, wrong answers |
| `none` (control) | nothing; harmless restart; extra replica | none | healthy |

Each fault has two or three variants that hit different services
([`faults.py`](incident_bench/faults.py)). [docs/LEARN.md](docs/LEARN.md) explains how to debug
each one by hand.

## Run it

Needs Docker, kind, kubectl and Python 3.11+. It uses its own kubeconfig, never `~/.kube/config`.

```bash
make setup test        # offline unit tests
make cluster           # kind cluster + images, about a minute
make test-cluster      # RBAC refuses writes and Secrets; nothing visible leaks the answer
make bench-rules       # 36 incidents, about 35 minutes
make clean
```

With the LLM, locally through [Ollama](https://ollama.com):

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve &
ollama pull llama3.2:3b
make bench-llm
```

Any OpenAI-compatible provider works: set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`.

**In CI:** [`bench.yml`](.github/workflows/bench.yml) does all of this on a GitHub runner, by hand
or when the measured code changes. For a hosted model, save its key as the repository secret
`LLM_API_KEY` and fill in `base_url` when you start the run; that costs whatever the provider charges.
Rate limits are waited out, which makes the recorded time longer.
It prints the table and the raw JSONL in the job log. To publish
a run, save its `llm-ci.jsonl` artifact in `results/`, run `make report`, and commit both. A run
takes up to an hour.

## Design decisions

- **Read-only is enforced by the cluster, not by the prompt.** Diagnosers use a ServiceAccount
  that can only get, list and watch, with no access to Secrets at all, because *listing* Secrets
  already returns their values. The tool allowlist is a second layer. Live tests try to delete,
  patch, scale, exec and read Secrets, and require a `Forbidden`.
- **The answer must not leak.** Objects are made with `kubectl create`, because `apply` stores the
  original spec in an annotation that a diagnoser could diff. Image tags, labels and names are
  neutral, and tests scan for giveaways.
- **Exact match instead of an LLM judge.** The answer set is closed, and "resource" always means
  *the object you would edit to fix it*. That makes scoring reproducible, free and arguable.
- **A baseline first.** Without one, an LLM score means nothing. Many incidents have a clear
  signature, and a short script reads those in milliseconds.
- **Exact, but not petty.** Case and plural kinds do not matter, because the prompt itself lists kinds in
  the plural. The plural rule was added after `ministral-3:3b` answered `Secrets/redis-auth`; it changed that
  one answer and no other.
- **JSON actions instead of native tool calls**, so one loop works across small local models and
  hosted providers. Invalid replies go back to the model as errors and cost a step.
- **Rounds and a time budget.** A round covers every fault once, in shuffled order. When CI time
  runs out, coverage is still nearly even.

### What I learned

- Pod status explains only about half of these faults. Selectors, policies, CPU limits and bad
  releases all leave every pod green. The synthetic prober is what makes them visible.
- NetworkPolicy is only as real as the CNI. On a kernel without `nft_queue`, kindnet accepts
  policies and enforces nothing. The symptom check caught it: the trial was marked invalid instead
  of being scored. `cluster.sh` now detects this and adds kube-router's firewall.
- `cmd | grep -q` under `set -o pipefail` can report "no match" on a match: grep exits early and
  `cmd` dies of SIGPIPE. That bug hid the fallback above on the first attempt.
- "Injected" is not "observable". At 20m CPU the app needs several seconds just to start, and
  during that time it looks like a readiness problem. The harness now waits for start-up to end.

## Limitations

- **One author wrote the rules and the faults.** The rules were committed before the catalogue
  (see the git history) and not changed after their first full run, but they were written by
  someone who had the same taxonomy in mind. Treat their score as close to a best case for rules,
  not as an estimate for unseen incidents.
- **Small and synthetic.** One app with four pods, one fault at a time, a closed list of answers.
  Real incidents have several causes, noise and missing data.
- **Trials are not independent.** Variants repeat after two or three rounds and the rules are
  deterministic, so the real uncertainty is wider than the Wilson intervals suggest.
- **Two early changes came from trial runs.** In a first smoke test the rules called
  `cpu_throttling` a readiness fault, because the app was still starting. The fault's symptom
  check was changed, not the rules.
- **The LLM is given a map.** Its prompt describes the architecture and the answer list. The rules
  have the same knowledge built in, for example that the pod to ask is `prober`.
- **Policy symptoms depend on the enforcer.** The local run used the kube-router fallback, which
  rejects blocked connections at once. Where kindnet enforces policies, callers may time out.
- **CI shares its CPUs** between the cluster and the model. LLM times there show what is possible
  on a free runner, not what the model can do on proper hardware.

## Layout

| Path | Content |
|---|---|
| `app/`, `deploy/` | demo app, manifests, RBAC, cluster script |
| `incident_bench/faults.py` | fault catalogue with ground truth |
| `incident_bench/tools.py` | the read-only tools |
| `incident_bench/rules.py`, `agent.py` | the two diagnosers |
| `incident_bench/runner.py`, `score.py` | harness, scoring, tables |
| `results/` | raw JSONL, one file per run |
