# Phase 9.2 — OSNet ExportedProgram adapter

Only trusted `.pt2` artifacts are accepted. No pretrained weights are bundled. Export an already loaded, trained OSNet embedding network in evaluation mode, with RGB ImageNet preprocessing and a single float tensor output of shape (1,512) (or configured dimension).

```python
import torch
import hashlib
from pathlib import Path
# network is a trusted, already loaded OSNet embedding model.
network = network.to('cpu').eval()
example = torch.zeros(1, 3, 256, 128, dtype=torch.float32)
program = torch.export.export(network, (example,))
path = Path('models/reid/osnet.pt2')
path.parent.mkdir(parents=True, exist_ok=True)
torch.export.save(program, path)
print(hashlib.sha256(path.read_bytes()).hexdigest())
```

Record the digest in a trusted manifest. Load with `OSNetConfig(path, expected_digest, 'osnet-x1-0-v1', device='cpu')` and `OSNetExtractor(config)`. The adapter verifies the bytes before loading with `torch.export.load`, calls `program.module()` and performs inference without calling `.eval()` on the exported graph. Export in eval mode before serialization. No automatic relocation of device-specific graphs is attempted: export for the target device and use matching configuration. CUDA is optional and has not been tested on hardware. Use matching PyTorch export/runtime versions; cross-version compatibility is not guaranteed. Only trusted artifacts may be loaded; SHA-256 is not an authenticity or safety guarantee. Legacy TorchScript files must be re-exported from the original model, not renamed.

The fixed input is (1,3,256,128), float32 NCHW; output is validated and normalized by the existing contract. Model fingerprint and architecture identity distinguish the new export from the legacy format. No identity links or database writes. Real pretrained OSNet and full project validation remain pending.

## Phase 9.2 Part 2 — Pretrained OSNet export

The native OSNet x1.0 feature network is now supplied through the attributed
MIT-licensed source in `src/reid/_vendor/`. The converter does not download
weights or depend on Torchreid. It loads a local checkpoint with an explicit
SHA-256 and `torch.load(weights_only=True)`. All 565 feature tensors must
match the network exactly; only the optional training classifier weight and
bias are excluded. A classification head is unnecessary for Re-ID embeddings.
Malformed, missing, unexpected or non-finite tensors are rejected.

### Obtain and verify weights

Use the upstream [OSNet Model Zoo](https://kaiyangzhou.github.io/deep-person-reid/MODEL_ZOO.html),
select OSNet x1.0, MSMT17 (combineall), and manually obtain the
[checkpoint](https://drive.google.com/file/d/1IosIFlLiulGIjwW3H8uMRmx3MzPwf86x/view?usp=sharing).
Review the upstream research-use and dataset terms before using weights.
No weights or exported binary are distributed with UBAAS.
The SHA-256 below was calculated locally from that downloaded checkpoint
(17,273,805 bytes); it is not an independently signed upstream checksum.
Do not proceed with mismatching or untrusted bytes.

In PowerShell, create the destination directory and save the downloaded file
as `models/reid/osnet_x1_0_msmt17.pth`.

```powershell
New-Item -ItemType Directory -Force models/reid | Out-Null
$source = (Resolve-Path "models/reid/osnet_x1_0_msmt17.pth").Path
$sourceHash = "48df972f72887b95cf3b43b3a07c3a7d2398381aea0f9cae64a7ef11d512b727"
Get-FileHash "$source" -Algorithm SHA256
```

### Legacy checkpoint compatibility with PyTorch 2.16

The official checkpoint uses the pre-ZIP PyTorch serialization format.
PyTorch 2.16 rejects that format with `weights_only=True`. Do not set
`weights_only=False` to bypass it. For this known checkpoint only, use a
separate one-time CPU environment with PyTorch 2.6.0 (the safe tensor-only
loader used in the initial verification). The application stays on its
existing PyTorch version. The repacker verifies the source digest, never
executes unrestricted pickle, writes ZIP-format tensor weights, reloads them
and compares every tensor exactly, and records the source digest and repack
runtime. No UBAAS dependencies are installed into the repack environment.

```powershell
python -m venv .venv-osnet-legacy
.\.venv-osnet-legacy\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
$repackJson = .\.venv-osnet-legacy\Scripts\python.exe -m scripts.repack_osnet_checkpoint --checkpoint "$source" --checkpoint-sha256 "$sourceHash" --output models/reid/osnet_x1_0_msmt17_modern.pth
if ($LASTEXITCODE -ne 0) { throw "OSNet repack failed" }
$repack = $repackJson | ConvertFrom-Json
$env:UBAAS_OSNET_WEIGHTS = (Resolve-Path "models/reid/osnet_x1_0_msmt17_modern.pth").Path
$env:UBAAS_OSNET_WEIGHTS_SHA256 = $repack.checkpoint_sha256
python -c "import torch; print(torch.__version__)"
python -m scripts.export_osnet --checkpoint "$env:UBAAS_OSNET_WEIGHTS" --checkpoint-sha256 "$env:UBAAS_OSNET_WEIGHTS_SHA256" --output models/reid/osnet_x1_0_msmt17.pt2 --version osnet-x1-0-msmt17 --device cpu
```

Use a Python version supported by both PyTorch releases; Python 3.11 or 3.12
is appropriate. If the main environment uses a newer Python not supported by
2.6, create the auxiliary environment with `py -3.12 -m venv` instead.
The repack SHA is specific to the new ZIP serialization; record the returned
digest, not the original legacy digest. The final export manifest also
includes the original source digest and repack runtime. Already ZIP-format
trusted checkpoints can be exported directly with their verified digest.

The converter writes both an ExportedProgram and a JSON manifest. It uses
`torch.export.export(..., strict=False)` for compatibility with the Qt/PyTorch
environment; this setting is independent of the mandatory strict checkpoint
validation. Three deterministic probes must match between eager and reloaded
exported inference (absolute tolerance 1e-5, relative tolerance 1e-4).
The production extractor then verifies a normalized 512-dimensional embedding
through its BGR crop and preprocessing pipeline. Failed exports are cleaned up;
existing output or manifest files are never overwritten. Use a fresh output
name for repeat conversions. The manifest records source, checkpoint and
export digests, device, PyTorch version and verification results. Keep the
manifest and artifact together; use matching export and runtime versions.

```powershell
python -m pytest tests/test_reid_interface.py tests/test_reid_osnet.py tests/test_reid_osnet_export.py -q
python -m pytest tests/ -q
```

The pretrained test uses the two environment variables above.
Without a checkpoint it is deliberately skipped; architecture and failure
tests still run with a generated fixture. No network access is required by
the tests. These checks establish conversion parity and the embedding contract,
not Re-ID accuracy on urban videos, deployment readiness or GPU performance.
No database migration or requirements change is needed.
