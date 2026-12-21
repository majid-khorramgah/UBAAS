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
