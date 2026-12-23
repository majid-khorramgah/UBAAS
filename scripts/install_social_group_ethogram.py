"""Preview or explicitly install the Phase 12.5 protocol in a project."""
import argparse
import json
from dataclasses import asdict

from src.annotation import social_group_definitions


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", type=int, required=True, help="Existing project database ID")
    parser.add_argument("--apply", action="store_true", help="Persist both missing definitions; default: preview only")
    args = parser.parse_args(argv)
    if args.project_id <= 0:
        parser.error("--project-id must be positive")

    from src.database.connection import SessionLocal
    from src.database.models import Project
    from src.services.ethogram_service import EthogramService

    try:
        with SessionLocal() as session, session.begin():
            if session.get(Project, args.project_id) is None:
                raise ValueError("Project not found")
            service = EthogramService(session)
            specs = social_group_definitions()
            if args.apply:
                service.install_social_group(args.project_id)
            rows = {row.code.upper(): row for row in service.list(args.project_id)}
            report = []
            for spec in specs:
                row = rows.get(spec.code)
                state = ("missing" if row is None else
                         "enabled" if row.operational_profile == spec.operational_profile and row.is_active else
                         "archived" if row.operational_profile == spec.operational_profile else
                         "requires_explicit_adoption")
                report.append({"proposed": asdict(spec), "state": state,
                               "category_id": row.id if row is not None else None,
                               "current_version": row.definition_version if row is not None else None})
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")

    print(json.dumps({"project_id": args.project_id, "applied": args.apply, "categories": report}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
