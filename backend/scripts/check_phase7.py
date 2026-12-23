"""Run the local regression gate and save test/coverage reports (no network)."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
# Missing required dependencies must not masquerade as successful skipped tests.
MODULES = ('jwt', 'bcrypt', 'httpx', 'pytest', 'pytest_cov', 'email_validator',
           'alembic', 'sklearn', 'pytesseract', 'cv2', 'fitz', 'reportlab')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT/'reports'/'phase7')
    parser.add_argument('--allow-skips', action='store_true', help='Exploratory run only; otherwise any skip fails the gate')
    parser.add_argument('--min-coverage', type=float, default=None, help='Optional combined statement/branch coverage threshold (0–100)')
    args = parser.parse_args()
    if args.min_coverage is not None and not 0 <= args.min_coverage <= 100:
        parser.error('Coverage threshold must be between 0 and 100')
    missing = [name for name in MODULES if importlib.util.find_spec(name) is None]
    if missing:
        print('Missing test/runtime modules: '+', '.join(missing), file=sys.stderr)
        print('Install requirements-dev.txt in the backend virtual environment.', file=sys.stderr)
        return 2
    if subprocess.call([sys.executable,'-m','pip','check'], cwd=ROOT):
        print('Dependency conflicts must be resolved before the regression gate.', file=sys.stderr)
        return 2
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    xml, cov = out/'junit.xml', out/'coverage.json'
    # Remove previous reports so a collection failure cannot reuse stale numbers.
    for path in (xml,cov):
        path.unlink(missing_ok=True)
    cmd = [sys.executable,'-m','pytest','-q','-rs','--cov=app','--cov-branch',
           '--cov-report=term-missing',f'--cov-report=json:{cov}',f'--junitxml={xml}']
    if args.min_coverage is not None:
        cmd.append(f'--cov-fail-under={args.min_coverage}')
    status = subprocess.call(cmd,cwd=ROOT)
    if status or not xml.exists() or not cov.exists():
        return status or 1
    suites = ET.parse(xml).getroot()
    if suites.tag == 'testsuite':
        suites = [suites]
    else:
        suites = suites.findall('testsuite')
    skipped = sum(int(s.attrib.get('skipped','0')) for s in suites)
    total = json.loads(cov.read_text(encoding='utf-8'))['totals']
    print(f"Combined coverage: {total['percent_covered']:.2f}%; skipped tests: {skipped}")
    if skipped and not args.allow_skips:
        print('Regression gate failed: investigate the skips listed above.', file=sys.stderr)
        return 1
    print('Regression gate passed.' if not skipped else 'Exploratory run finished with skips.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
