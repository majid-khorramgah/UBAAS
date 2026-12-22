"""Validate a surveyed ground-plane calibration JSON offline; never writes the DB."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from src.trajectory.calibration import calibration_from_dict, fit_calibration


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration",required=True,type=Path)
    args=parser.parse_args()
    try:
        # Keep offline validation bounded as well as schema validation.
        with args.calibration.open("rb") as f:
            raw=f.read(1_000_001)
        if len(raw)>1_000_000:
            raise ValueError("Calibration JSON exceeds one megabyte.")
        result=fit_calibration(calibration_from_dict(json.loads(raw)))
        print(json.dumps({"schema":"ubaas-ground-plane-fit-v1",
            "calibration_sha256":result.spec.fingerprint,**asdict(result),
            "check_rmse_m":result.check_rmse_m},allow_nan=False,indent=2))
    except (OSError,ValueError,TypeError) as exc:
        parser.exit(2,f"Calibration rejected: {exc}\n")


if __name__=="__main__":
    main()
