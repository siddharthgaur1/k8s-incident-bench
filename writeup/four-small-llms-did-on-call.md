# Eight small LLMs did on-call. A rules script beat them all.

I gave eight small open models the same job: something is broken in a Kubernetes cluster, find the root
cause. I gave the same incidents to a short script of hand-written rules.

| Model | Root causes found | Rules script, same incidents | Median time |
|---|---|---|---|
| `ministral-3:3b` | 8 of 18 | 18 of 18 | 84 s |
| `gemma3:4b` | 4 of 16 | 15 of 16 | 65 s |
| `qwen2.5:3b` | 5 of 23 | 23 of 23 | 60 s |
| `qwen2.5:7b` | 1 of 6 | 6 of 6 | 337 s |
| `qwen3:4b-instruct` | 3 of 18 | 18 of 18 | 79 s |
| `granite4:tiny-h` | 3 of 27 | 27 of 27 | 50 s |
| `llama3.2:3b` | 0 of 14 | 14 of 14 | 104 s |
| `phi4-mini:3.8b` | 0 of 7 | 7 of 7 | 286 s |

Together the models found 24 of 129. The script found 128 of 129, each in under a second. These are
small models on a CPU, so this is not a verdict on LLMs in general. It is a verdict on the kind of model
you can run for free next to your cluster.

## The setup

A small shop runs on a real [kind](https://kind.sigs.k8s.io) cluster: a prober sends requests to a
gateway, which calls a model service and Redis. The benchmark breaks it in one of 11 ways, such as a
wrong image tag, a Service selector that matches nothing, a CPU limit of 20m, or a network policy that
allows the wrong pods. It waits until the symptom is really visible and only then asks for a diagnosis.

Each model gets read-only tools (list, describe, logs) and eight steps. It must name the fault type and
the object you would edit to fix it. Scoring is exact match, with no second LLM as judge. Some rounds are
healthy, so an agent that always finds a problem loses points.

## They failed in different ways

**`ministral-3:3b` came closest, and cried wolf.** It solved seven kinds of fault, including a wrong config
path and a missing Secret. It also saw two healthy clusters and reported a broken readiness probe on both.

**`granite4:tiny-h` and `qwen3:4b-instruct` tripped over the form.** They often wrote a diagnosis without the
field that submits it, were told so, and sent it again until their steps ran out. I checked whether that hid
good answers. For Granite it hid none. For Qwen3, 3 of 18 would become 6.

**`qwen2.5:3b` often saw nothing wrong.** In 11 of its 23 incidents it answered that there was none.

**`llama3.2:3b` read the answer and ignored it.** On a wrong image tag it noted
`ImagePullBackOff`, then submitted that as the fault type. Told to pick from the allowed list, it
answered that there was no incident. In 8 of its 14 incidents it said nothing was wrong.

**`gemma3:4b` had a favourite answer.** It got the faults Kubernetes names outright, like
`ImagePullBackOff` and `OOMKilled`. For 9 of its 16 incidents it said "bad config". On the one healthy
cluster it saw, it blamed the model for "returning negative sentiment scores", which is part of its job.

**`qwen2.5:7b` looked in the right place and drew the wrong conclusion.** It named the right object in 4
of 6 incidents, but the right fault type only twice. An out-of-memory kill became "New image version
crashes".

**`phi4-mini:3.8b` never got there.** It used all eight steps every time and never named the right fault.

## Why the script does so well

Many incidents have a clear signature. The models did read the loudest one: they solved 11 of 14 image
pull failures, but 13 of the 115 other incidents, and never a CPU limit or a network policy.

If a pod says `OOMKilled`, you do not need to reason about it. Other faults need a comparison, such as a
Service selector against pod labels, which is a few lines of code and a surprisingly hard thing for a small
model to keep track of across several steps.

The script also has an unfair advantage: I wrote both the rules and the faults. I committed the rules
before the list of faults and did not tune them after their first full run, but I had the same categories
in mind. Read its score as close to the best case for rules.

It still missed twice. Here it missed a deleted Secret that it had recognised in every earlier run. In a
separate run of 36 incidents it missed a config threshold that makes every answer "negative" while every pod
stays green, which no rule covers. The recorded output does not show why it missed the Secret.

## What I took from it

1. **Write the rules first.** Without a baseline, "found 4 of 16" could sound like a promising start.
2. **Include healthy systems.** A false alarm at 3 a.m. costs something, and a benchmark made only of
   incidents never shows it.
3. **Check that the fault is visible before asking.** On one kernel my network policies were accepted
   and silently not enforced. Without that check I would have scored models on an incident that was not
   happening.
4. **Use an LLM where the rules stop.** The interesting test is not whether a model can read
   `OOMKilled`. It is whether it can find the quiet faults that no rule covers.

## Limits

The samples are small: 6 to 27 incidents per model, because slow models get through fewer in an
hour of free CI. That is enough to separate all eight from the script, not to rank them against each
other. I have not run a large hosted model yet, and I would expect it to do better. The benchmark accepts
any OpenAI-compatible API, so you can try one yourself.

The faults, the scorer and every raw reply are in
[k8s-incident-bench](https://github.com/siddharthgaur1/k8s-incident-bench).
