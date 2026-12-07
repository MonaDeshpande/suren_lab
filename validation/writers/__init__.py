"""Writer package for validation Word documents."""

from validation.writers.architecture import write_architecture
from validation.writers.fs_ds import write_fs_ds
from validation.writers.iq import write_iq
from validation.writers.oq import write_oq
from validation.writers.pq import write_pq
from validation.writers.risk import write_risk
from validation.writers.sop import write_sop
from validation.writers.urs import write_urs

__all__ = [
    "write_architecture",
    "write_fs_ds",
    "write_urs",
    "write_risk",
    "write_iq",
    "write_oq",
    "write_pq",
    "write_sop",
]
