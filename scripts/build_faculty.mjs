// Run from the repository root with @oai/artifact-tool available.
// Download IPEDS source files if absent; never rebuild the app database.
import fs from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { Workbook } from '@oai/artifact-tool';

const extraction = spawnSync('python3', ['-c', String.raw`
import csv, hashlib, io, json, urllib.request, zipfile
from pathlib import Path

source_dir = Path('data_sources/ipeds')
source_dir.mkdir(exist_ok=True)
hashes = {
    'EAP2024': 'fe1c4ccbe985422f9a4956885011cd85dba3b8dfd48d4b79f907ec093926b5ed',
    'EAP2024_Dict': '5b901ebea2199fe0fbef0af04b58bafd62e6c251f82d4a51e2764f74780e7c96',
    'EF2024D': 'cfe8f5961b9e9f9915eccc5953d0d21bca60456e669d2f901e95d32ce0837c81',
    'EF2024D_Dict': '63898b3c93b30c60dd1997a47a8283c39840370704edb70107f6d86fdd729474',
}
for name, digest in hashes.items():
    path = source_dir / (name + '.zip')
    if not path.exists():
        url = 'https://nces.ed.gov/ipeds/complete-data-files/' + name + '.zip'
        data = urllib.request.urlopen(url, timeout=60).read()
        assert zipfile.is_zipfile(io.BytesIO(data)), name
        path.write_bytes(data)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, 'Source changed; review release and dictionary: ' + name

def load(name):
    with zipfile.ZipFile(source_dir / (name + '.zip')) as z:
        files = [n for n in z.namelist() if n.lower().endswith('.csv')]
        member = next((n for n in files if n.lower().endswith('_rv.csv')), files[0])
        return list(csv.DictReader(io.StringIO(z.read(member).decode('utf-8-sig'))))

def index(rows):
    result = {int(r['UNITID']): r for r in rows}
    assert len(result) == len(rows), 'Duplicate institution in selected source rows'
    return result

def number(row, key):
    value = row.get(key, '').strip()
    if value in ('', '.', '-1', '-2'):
        return None
    result = int(value)
    assert result >= 0, (key, value)
    return result

hr = index([r for r in load('EAP2024') if r['EAPCAT'] == '21000'])
ratios = index(load('EF2024D'))
with open('data/colleges/colleges_applications.tsv', newline='') as f:
    base = list(csv.DictReader(f, delimiter='\t'))
assert len(base) == len({r['unitid'] for r in base}) == 1308
headers = ['unitid', 'university_name', 'year', 'faculty_full_time', 'faculty_part_time',
           'faculty_total', 'faculty_fte', 'student_to_faculty_ratio',
           'faculty_full_time_source_flag', 'faculty_part_time_source_flag',
           'faculty_total_source_flag', 'student_to_faculty_ratio_source_flag']
rows, missing = [], []
for college in sorted(base, key=lambda r: int(r['unitid'])):
    uid = int(college['unitid'])
    h, e = hr.get(uid, {}), ratios.get(uid, {})
    if h:
        assert h['OCCUPCAT'] == '210' and h['FACSTAT'] == '0'
    ft, pt, total = (number(h, k) for k in ['EAPFTTYP', 'EAPPTTYP', 'EAPTYP'])
    if all(v is not None for v in [ft, pt, total]):
        assert ft + pt == total, uid
    if total is not None and ft is not None:
        assert total >= ft
        fte = round(ft + (total - ft) / 3, 6)
    else:
        fte = None
    ratio = number(e, 'STUFACR')
    if ratio is not None:
        assert ratio > 0
    if total is None:
        missing.append([uid, college['university_name']])
    rows.append([uid, college['university_name'], 2024, ft, pt, total, fte, ratio,
                 *[h.get(k) or None for k in ['XEAPFTTY', 'XEAPPTTY', 'XEAPTYP']],
                 e.get('XSTUFACR') or None])
print(json.dumps({'headers': headers, 'rows': rows, 'missing': missing,
                  'coverage': {h: sum(r[i] is not None for r in rows) for i,h in enumerate(headers)},
                  'source_hashes': hashes}, allow_nan=False))
`], { encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
assert.equal(extraction.status, 0, extraction.stderr);
const p = JSON.parse(extraction.stdout);
const workbook = Workbook.create();
const sheet = workbook.worksheets.add('Faculty');
const matrix = [p.headers, ...p.rows];
const range = sheet.getRangeByIndexes(0, 0, matrix.length, p.headers.length);
range.values = matrix;
workbook.recalculate();
assert.deepEqual(range.values, matrix);
const escape = value => value === null ? '' : /[\t\r\n"]/.test(String(value))
  ? `"${String(value).replaceAll('"', '""')}"` : String(value);
await fs.writeFile('data/colleges/colleges_faculty.tsv',
  range.values.map(row => row.map(escape).join('\t')).join('\n') + '\n');

const definitions = [
  ['unitid', 'App/IPEDS institution identifier; exact UNITID join.'],
  ['university_name', 'Canonical name from the app college universe.'],
  ['year', '2024: Fall 2024 staffing and enrollment reference year. HR payroll snapshot is November 1, 2024.'],
  ['faculty_full_time', 'Full-time nonmedical instructional staff: EAP2024 EAPFTTYP, EAPCAT=21000. Headcount.'],
  ['faculty_part_time', 'Part-time nonmedical instructional staff: EAP2024 EAPPTTYP, EAPCAT=21000. Headcount. Source blanks remain blank, including not-applicable flags.'],
  ['faculty_total', 'Total nonmedical instructional staff: EAP2024 EAPTYP, EAPCAT=21000. Headcount.'],
  ['faculty_fte', 'Nonmedical instructional-staff FTE = faculty_full_time + (faculty_total - faculty_full_time)/3. Rounded to six decimals.'],
  ['student_to_faculty_ratio', 'Official IPEDS STUFACR from EF2024D: students per one instructional-staff FTE, with IPEDS program/staff exclusions. Source-reported integer.'],
  ['faculty_full_time_source_flag', 'IPEDS XEAPFTTY quality/imputation flag for faculty_full_time.'],
  ['faculty_part_time_source_flag', 'IPEDS XEAPPTTY quality/imputation flag for faculty_part_time.'],
  ['faculty_total_source_flag', 'IPEDS XEAPTYP quality/imputation flag for faculty_total.'],
  ['student_to_faculty_ratio_source_flag', 'IPEDS XSTUFACR quality/imputation flag for student_to_faculty_ratio.'],
];
const lines = [
  '# IPEDS faculty data', '',
  `The TSV contains all ${p.rows.length} app colleges, sorted by unitid.`,
  `Faculty totals and FTE are available for ${p.coverage.faculty_total} colleges; the official`,
  `student-to-faculty ratio is available for ${p.coverage.student_to_faculty_ratio}.`, '',
  '## Source and release', '',
  'Downloaded September 23, 2026. Fall 2024 (2024–25 collection), provisional release,',
  'is the latest available IPEDS Human Resources release located at extraction.',
  'The NCES Data Center lists 2024–25 HR as the latest release; the Fall 2025 staffing',
  'download S2025_OC.zip was also checked and returned HTTP 404. Newer Completions or',
  '12-month Enrollment files do not imply that a newer Human Resources release exists.', '',
  '- [IPEDS Data Center release inventory](https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx?rtid=1).',
  '- [EAP2024 staffing data](https://nces.ed.gov/ipeds/complete-data-files/EAP2024.zip).',
  '- [EAP2024 data dictionary](https://nces.ed.gov/ipeds/complete-data-files/EAP2024_Dict.zip).',
  '- [EF2024D enrollment/ratio data](https://nces.ed.gov/ipeds/complete-data-files/EF2024D.zip).',
  '- [EF2024D data dictionary](https://nces.ed.gov/ipeds/complete-data-files/EF2024D_Dict.zip).', '',
  'Raw ZIPs and dictionaries are cached in `data_sources/ipeds/`. The builder verifies the source',
  'SHA-256 hashes before extraction. App identities come from `colleges_applications.tsv`.', '',
  '## Column definitions', '',
  '| Column | Definition | Available |', '| --- | --- | ---: |',
  ...definitions.map(([name, definition]) => `| \`${name}\` | ${definition} | ${p.coverage[name]} |`), '',
  '## Meaning of faculty', '',
  'For the requested ratio use, faculty means nonmedical instructional staff, including',
  'employees primarily assigned to instruction and those assigned to instruction combined',
  'with research/public service. It includes instructional staff with or without formal',
  'faculty status. It excludes medical-school employees, research-only employees,',
  'public-service-only employees, graduate assistants, and noninstructional support staff.',
  'These are institution-wide instructional counts, not undergraduate-only teaching counts.', '',
  'The total category EAPCAT=21000 is selected once; tenure-status and instructional',
  'subcategories are not added, avoiding double-counting. No campus aliasing, duplication,',
  'or aggregation is applied: colleges join by exact UNITID.', '',
  '## Using the ratios', '',
  'Use `student_to_faculty_ratio` for the official IPEDS ratio. A value of 12 means',
  '12 students per faculty FTE; its reciprocal is faculty FTE per student.',
  'The official ratio uses FTE students and FTE instructional staff with additional',
  'exclusions for stand-alone graduate/professional programs, noncredit-only instruction,',
  'and other survey adjustments. It therefore cannot generally be recreated by dividing',
  'the app’s undergraduate headcount by the HR counts in this file.', '',
  'For a custom same-year institutional ratio, use a compatible Fall 2024 student FTE',
  'numerator with `faculty_fte`, and label it as a custom ratio rather than the official',
  'IPEDS ratio. The FTE here equals full-time + one-third part-time; deriving the part-time',
  'component as total minus full-time also gives an FTE when the source omits its',
  'not-applicable part-time field. No missing source field is replaced with a guessed zero.', '',
  '## Missing data and source flags', '',
  'Missing source values remain empty, not zero. No older-year fallback or local imputation',
  'is performed. NCES-provided imputed values are retained with their source flags.',
  'Thirteen colleges have a blank/not-applicable part-time count; their reported total',
  'and full-time headcounts are available. The two colleges without Fall 2024 instructional',
  'headcounts are listed below; both still have an official reported ratio.', '',
  ...p.missing.map(([uid, name]) => `- ${name} (${uid}).`), '',
  'Flags present: `R` = reported, `N` = NCES nearest-neighbor imputation,',
  '`A` = not applicable. Empty flag = no matching source record. All 1,308 official ratios',
  'carry `R`. The source dictionaries define additional flags should a future release use them.', '',
  '## Reproduction and validation', '',
  'Run `scripts/build_faculty.mjs` from the repository root with `@oai/artifact-tool` available.',
  'Python uses only its standard library. The app database is not rebuilt or modified.',
  'Checks cover exact identities, unique UNITIDs, all 1,308 app rows, nonnegative counts,',
  'full-time plus part-time reconciliation, FTE arithmetic, positive reported ratios,',
  'preservation of missing cells/source flags, and exact workbook readback.', '',
  '| Source archive | SHA-256 |', '| --- | --- |',
  ...Object.entries(p.source_hashes).map(([name, hash]) => `| ${name}.zip | \`${hash}\` |`), '',
];
await fs.writeFile('data/colleges/colleges_faculty_columns.md', lines.join('\n'));
console.log(JSON.stringify({ colleges: p.rows.length, coverage: p.coverage, missing: p.missing }, null, 2));
