"""Run Phase 12 software acceptance in a fresh report directory.

Fail closed on missing suites, incomplete JUnit, skips, errors or native
diagnostics. This is engineering evidence, not scientific validation.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    "test_behaviour_validation", "test_behaviour_revision_service",
    "test_segment_association", "test_segment_association_service",
    "test_operational_definitions", "test_operational_event_service",
    "test_multi_subject_events", "test_multi_subject_event_service",
    "test_behaviour_temporal", "test_behaviour_temporal_integration",
    "test_behaviour_domain", "test_behaviour_domain_service",
    "test_ethogram", "test_ethogram_service",
    "test_annotation_service", "test_annotation_repositories",
    "test_subject_lifecycle", "test_database_integrity", "test_database_schema",
    "test_behaviour_annotation_integration",
)
# Phase 12.7 combined collection (410) plus eight Phase 12.8 workflows.
MIN_COLLECTION = 418
WORKFLOWS = frozenset("test_behaviour_annotation_integration::" + name for name in (
    "test_sequential_concurrent_point_and_repeated_behaviour",
    "test_social_group_membership_revision_and_read_models",
    "test_exclusive_group_conflict_recovery_and_gate",
    "test_catalogue_evolution_preserves_history",
    "test_segment_boundaries_and_group_queries",
    "test_scope_and_failed_writes_preserve_event_and_members",
    "test_legacy_adoption_and_current_approval_not_historical",
    "test_outer_transaction_rollback_removes_event_members_and_history",
))
MAX_XML_BYTES = 16 * 1024 * 1024
NATIVE_DIAGNOSTICS = ("windows fatal exception", "fatal python error", "segmentation fault",
                      "access violation", "aborted (core dumped)")


def audit_junit(path, *, modules=MODULES, workflows=WORKFLOWS, minimum=MIN_COLLECTION):
    """Check one locally generated pytest JUnit report; no model skip exemptions."""
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_XML_BYTES + 1)
    if len(raw) > MAX_XML_BYTES:
        raise ValueError("JUnit XML exceeds byte budget")
    try:
        xml = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("JUnit evidence must be UTF-8") from exc
    if "\x00" in xml or "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unsupported JUnit declaration")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("Malformed JUnit XML") from exc
    if root.tag == "testsuites" and len(root) == 1:
        root = root[0]
    if root.tag != "testsuite" or root.findall("testsuite"):
        raise ValueError("Expected one flat pytest suite")
    cases = root.findall("testcase")
    if len(cases) != len(list(root.iter("testcase"))):
        raise ValueError("Nested testcase")
    counts = dict(tests=len(cases), passed=0, failures=0, errors=0, skipped=0)
    outcomes = {}
    seen_modules = set()
    for case in cases:
        module = case.get("classname", "").rsplit(".",1)[-1]
        name = case.get("name", "")
        if not module or not name:
            raise ValueError("Missing testcase identity")
        node = module + "::" + name
        if node in outcomes:
            raise ValueError("Duplicate testcase identity")
        seen_modules.add(module)
        marks = [c.tag for c in case if c.tag in ("failure","error","skipped")]
        if len(marks) > 1:
            raise ValueError("Ambiguous testcase outcome")
        outcome = {"failure":"failures","error":"errors","skipped":"skipped"}.get(marks[0],"passed") if marks else "passed"
        counts[outcome] += 1
        outcomes[node] = outcome
    for key in ("tests","failures","errors","skipped"):
        if root.get(key) != str(counts[key]):
            raise ValueError("JUnit counter mismatch: " + key)
    missing_modules = sorted(set(modules)-seen_modules)
    unexpected_modules = sorted(seen_modules-set(modules))
    missing_workflows = sorted(set(workflows)-outcomes.keys())
    unsuccessful = sorted(k for k,v in outcomes.items() if v != "passed")
    accepted = (counts["tests"] >= minimum and not missing_modules and not unexpected_modules
                and not missing_workflows and not unsuccessful)
    return dict(counts=counts, minimum_collection=minimum, missing_modules=missing_modules,
                unexpected_modules=unexpected_modules, missing_workflows=missing_workflows,
                unsuccessful=unsuccessful, junit_sha256=sha256(raw).hexdigest(),
                passed=accepted)


def run_acceptance(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    files = [f"tests/{m}.py" for m in MODULES]
    missing = [f for f in files if not (ROOT/f).is_file()]
    report = dict(schema="ubaas-behaviour-acceptance-v1", software_acceptance="not_passed",
                  research_validation="not_assessed", missing_files=missing,
                  required_modules=list(MODULES), required_workflows=sorted(WORKFLOWS))
    if not missing:
        junit = output/"junit.xml"
        command = [sys.executable,"-m","pytest",*files,"-q","-rs","--junitxml",str(junit)]
        try:
            result = subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            log = result.stdout.decode("utf-8",errors="replace")
            (output/"pytest.log").write_text(log,encoding="utf-8")
            print(log,end="")
            native = any(token in log.lower() for token in NATIVE_DIAGNOSTICS)
            report.update(returncode=result.returncode,native_diagnostic=native)
            try:
                audit = audit_junit(junit)
                report["junit"] = audit
                if result.returncode == 0 and not native and audit["passed"]:
                    report["software_acceptance"] = "passed"
            except (OSError,ValueError) as exc:
                report["junit_error"] = str(exc)
        except OSError as exc:
            report["runner_error"] = str(exc)
    (output/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="New report directory (never overwritten)")
    args = parser.parse_args(argv)
    try:
        report = run_acceptance(args.output)
    except (OSError, ValueError) as exc:
        print(f"Cannot create acceptance report: {exc}",file=sys.stderr)
        return 2
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if report["software_acceptance"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
