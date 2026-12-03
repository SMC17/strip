"""Runnable end-to-end demonstrations for Strip-UAS-v0 (see README.md)."""
import os

# The demos parallelise over episodes; keep BLAS / torch single-threaded per worker (oversubscription
# made an earlier study hang for an hour).
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
