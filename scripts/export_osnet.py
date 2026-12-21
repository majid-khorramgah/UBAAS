"""Convert a trusted local OSNet x1.0 checkpoint to .pt2; no downloads."""
import argparse
import json
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--checkpoint-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args(argv)
    from src.reid.osnet_export import OSNetExportConfig, export_osnet
    config = OSNetExportConfig(args.checkpoint, args.checkpoint_sha256, args.output, args.version, args.device)
    report = export_osnet(config)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
