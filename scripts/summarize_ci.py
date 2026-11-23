"""Read generated reports; never infer passing tests or coverage from source files."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def summarize():
    groups = {
        "django": "build/ci/reports/django/*.xml",
        "javascript": "build/ci/reports/js-unit.xml",
        "spring": "spring/*/target/surefire-reports/TEST-*.xml",
        "scripts": "build/ci/reports/scripts/*.xml",
        "deployment": "build/ci/reports/deploy/*.xml",
        "integration": "build/ci/reports/integration.xml",
    }
    results = {}
    for name, pattern in groups.items():
        files = sorted(ROOT.glob(pattern))
        if not files:
            raise RuntimeError(f"Missing reports for {name}")
        cases = [case for file in files for case in ET.parse(file).getroot().iter("testcase")]
        results[name] = {"tests": len(cases),
                         "failed": sum(case.find("failure") is not None or case.find("error") is not None for case in cases),
                         "skipped": sum(case.find("skipped") is not None for case in cases)}
    py = ET.parse(ROOT / "build/ci/coverage/python.xml").getroot()
    js = json.loads((ROOT / "build/ci/coverage/js/coverage-summary.json").read_text(encoding="utf-8"))["total"]
    java = {}
    for file in sorted(ROOT.glob("spring/*/target/site/jacoco/jacoco.xml")):
        counter = next(item for item in ET.parse(file).getroot().findall("counter") if item.get("type") == "LINE")
        covered, missed = int(counter.get("covered")), int(counter.get("missed"))
        java[file.parts[-5]] = {"coveredLines": covered, "totalLines": covered + missed,
                                "linePercent": round(100 * covered / (covered + missed), 2)}
    result = {"tests": results, "total": sum(item["tests"] for item in results.values()),
              "coverage": {"pythonLinePercent": round(float(py.get("line-rate")) * 100, 2),
                           "javascript": js, "java": java},
              "scope": "local automated execution; browser coverage is not instrumented; Android/remote CI excluded"}
    (ROOT / "build/ci/summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    summarize()
