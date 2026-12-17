#!/usr/bin/env bash
# One-time user-space setup of the Graph TM environment in WSL Ubuntu (no sudo).
# Sources: micro.mamba.pm (micromamba), conda channels nvidia/label/cuda-12.4.1 and conda-forge,
# PyPI (numba), github.com/cair/GraphTsetlinMachine. Needs the Windows NVIDIA driver (WSL GPU).
set -e
mkdir -p ~/.local/bin
curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C ~/.local bin/micromamba
export MAMBA_ROOT_PREFIX=~/mamba
~/.local/bin/micromamba create -y -p ~/gtm-env -c nvidia/label/cuda-12.4.1 -c conda-forge \
  python=3.12 cuda-nvcc cuda-cudart-dev cuda-driver-dev libcurand-dev pycuda \
  "numpy<2" "scipy<1.14" scikit-learn pip git
source "$(dirname "$0")/gtm_env.sh"
pip install "numba<0.61" git+https://github.com/cair/GraphTsetlinMachine.git
pip install "numpy<2"  # numba must not pull NumPy 2
