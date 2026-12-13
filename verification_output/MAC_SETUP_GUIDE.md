# macOS Setup Guide

## Verified state

- macOS 26.7.1; Command Line Tools installed at `/Library/Developer/CommandLineTools`.
- Git working; branch `main`; commit `240b7b18e3f8b0e8056a53b9c677e95fa249d7a2`.
- Python 3.13.17; project interpreter `.venv/bin/python`.
- `pip check`: PASS; required imports PASS.
- Exact pins verified, including pandas 2.3.3, NumPy 2.4.1, PyArrow 25.0.1, LightGBM 4.7.0, SciPy 1.18.0 and scikit-learn 1.9.0.
- Jupyter kernel registered as `freightiq-venv` / `FreightIQ Python 3.13 (.venv)`.
- VS Code workspace setting points to `${workspaceFolder}/.venv/bin/python`.
- The ignored `.env` now targets the isolated database on port `55433`.

The downloaded Python installer SHA-256 was verified as:

```text
3053592af66128269efab37fe7851a4894920b27c442aeec99ce4d34d17c07e3
```

## Future setup

```sh
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m ipykernel install --user --name freightiq-venv --display-name 'FreightIQ Python 3.13 (.venv)'
```

Do not change dependency pins. Verify native imports with:

```sh
python -c "import lightgbm, matplotlib, pandas, sklearn; print(lightgbm.__version__, matplotlib.__version__, pandas.__version__, sklearn.__version__)"
```

Do not alter the unrelated port-5432 service or port-5433 volume.
