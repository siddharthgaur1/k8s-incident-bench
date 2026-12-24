"""The closed answer set. Every diagnoser sees exactly this text, and scoring is exact match.

The answer's resource is always "the object you would edit to fix the incident".
"""

import re
from dataclasses import dataclass

NO_FAULT = "none"
UNKNOWN = "unknown"  # what a diagnoser returns when it gives up; always scored as wrong

FAULT_TYPES = {
    "image_pull": "a container image cannot be pulled. Resource: the Deployment",
    "oom_killed": "containers are killed for exceeding the memory limit. Resource: the Deployment",
    "service_selector": "a Service selector matches no pods. Resource: the Service",
    "bad_config": "a value in a ConfigMap is wrong. Resource: the ConfigMap",
    "missing_secret": "a Secret that a pod needs does not exist. Resource: the Secret",
    "readiness_probe": "a readiness probe is misconfigured, so a working app never becomes ready. "
    "Resource: the Deployment",
    "scaled_to_zero": "a needed Deployment has 0 replicas. Resource: that Deployment",
    "network_policy": "a NetworkPolicy blocks legitimate traffic. Resource: the NetworkPolicy",
    "cpu_throttling": "a very low CPU limit makes a service slow. Resource: the Deployment",
    "unschedulable": "a pod cannot be scheduled onto any node. Resource: the Deployment",
    "bad_app_version": "a newly released image version is running but gives wrong results. "
    "Resource: the Deployment",
    NO_FAULT: "there is no incident, everything works. Resource: none",
}


@dataclass(frozen=True)
class Diagnosis:
    fault_type: str
    resource: str = NO_FAULT  # "Kind/name"
    reason: str = ""
    steps: int = 0
    error: str = ""  # why there is no usable answer, if there is none
    transcript: tuple = ()


def same_resource(a, b):
    """Case and a plural kind do not matter: the prompt itself lists kinds such as "services"."""
    def normal(resource):
        kind, slash, name = resource.strip().lower().partition("/")
        return re.sub("ies$", "y", kind).removesuffix("s") + slash + name
    return normal(a) == normal(b)
