// Run from the repository root with artifact-tool available and QS_PYTHON set
// to a Python interpreter with openpyxl. Reads source files; never rebuilds the DB.
import fs from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { Workbook } from '@oai/artifact-tool';

const extraction = spawnSync(process.env.QS_PYTHON || 'python3', ['scripts/extract_qs.py'],
  { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
assert.equal(extraction.status, 0, extraction.stderr);
const p = JSON.parse(extraction.stdout);
const matrix = [p.headers, ...p.rows];
const wb = Workbook.create();
const sheet = wb.worksheets.add('QS data');
const range = sheet.getRangeByIndexes(0, 0, matrix.length, p.headers.length);
range.values = matrix;
wb.recalculate();
const readback = range.values;
assert.deepEqual(readback, matrix);
assert.equal(new Set(p.rows.map(r => r[0])).size, p.rows.length);
const escapeTsv = value => {
  if (value === null) return '';
  const s = String(value);
  return /[\t\r\n"]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
};
const output = 'data/colleges/colleges_qs.tsv';
await fs.writeFile(output, readback.map(row => row.map(escapeTsv).join('\t')).join('\n') + '\n');

const md = value => String(value ?? '').replaceAll('|', '\\|').replaceAll('\n', ' ');
const table = (headers, rows) => [
  `| ${headers.join(' | ')} |`, `| ${headers.map(() => '---').join(' | ')} |`,
  ...rows.map(row => `| ${row.map(md).join(' | ')} |`), '',
];
const lines = [
  '# QS college data: column dictionary', '',
  `\`colleges_qs.tsv\` contains ${p.rows.length} colleges and ${p.headers.length} columns.`,
  'The first columns are `unitid` and the app’s canonical `university_name`.',
  'Rows are sorted by unitid. Only institutions present in the app’s 1,308-college universe',
  'and identified as United States of America in QS are included. Colleges with no matched',
  'QS results are omitted, rather than added as empty rows.', '',
  '## Sources and scope', '',
  `- **World 2027:** [${p.world_file}](../${encodeURIComponent(p.world_file)}) — Sheet1.`,
  `- **Subject 2026:** [${p.subject_file}](../${encodeURIComponent(p.subject_file)}) — all 60 result tabs.`,
  '- App identities: `colleges_applications.tsv` and `colleges_urls.tsv`; checked against the existing app database.', '',
  'All 63 workbook tabs were accounted for: 61 contain institution results, the subject',
  '`Index` tab contains navigation, and `methodology` contains subject identifiers and',
  'weights reproduced below. Index links introduce no additional college data.', '',
  'Overall ranks, prior-year ranks, indicator ranks, rank bands, and the World workbook’s',
  'sequential Index field are excluded. Indicator scores and published overall composite',
  'scores are retained as supplied. These are QS scores, not raw survey responses, citation',
  'counts, faculty/student ratios, employment percentages, or raw H-index values.',
  'No scores are recalculated, imputed, normalized, averaged across tabs, or used to alter the Elo model.', '',
  'Blank source cells and the World overall-score placeholder `-` become empty TSV fields.',
  'A blank is not a zero or a penalty. A subject without a source result stays blank.',
  'All six score fields are retained for every subject, including indicators that are not',
  'used for that subject and therefore have no reported values. Published numerical zeros are preserved.',
  'The two editions are kept separate in column names. Subject country fields serve as the',
  'US filter and are not repeated 60 times; original QS institution labels are preserved',
  'in the matching audit below instead of duplicating them across the data columns.', '',
  '## Column definitions', '',
  'All `score` columns are numerical QS scores on a 0–100 scale. Higher scores are better.',
  'Classification codes and status labels are copied verbatim, without inferred expansions.',
  '“Available” counts nonblank cells. The source column letter identifies the original',
  'Excel column; World headers are on row 3 and subject headers on row 4.', '',
  ...table(['Column', 'Meaning', 'Type / scale', 'Source', 'Tab', 'Excel column / header', 'Available'],
    p.columns.map(c => [`\`${c.name}\``, c.description, c.type === 'score' ? 'number, 0–100' : c.type,
      c.source, c.sheet || '', c.source_column ? `${c.source_column}: ${c.source_header}` : '', c.nonmissing])),
  '## Subject methodology', '',
  'These are the source `methodology` tab’s weights (fractions, not percentages). Blank',
  'weights remain blank here; explicit source zeros remain 0. Blank and zero weights both',
  'indicate no contribution in the source sheet headers. All weights were checked against',
  'each result tab. Scores are extracted directly, not reconstructed from these weights.', '',
  ...table(['Subject', 'Tab', 'Subject ID', 'Subject code', 'Academic', 'Employer', 'Citations per paper', 'H-index', 'International research network'],
    p.methodology.map(m => [m.subject, m.sheet, m.subject_id, m.subject_code, ...m.weights])),
  '## Coverage by tab', '',
  'Matched app colleges counts output identities, including both Embry-Riddle campuses',
  'for its single shared source record.', '',
  ...table(['Source', 'Tab', 'US source rows', 'Matched app colleges'],
    p.coverage.map(c => [c.source, c.sheet, c.us_rows, c.matched])),
  '## Institution matching audit', '',
  'Matches use app names and aliases after case, punctuation, accent, leading “The”, and',
  'uppercase parenthetical abbreviation normalization, plus explicit reviewed spelling',
  'and campus mappings. No fuzzy matches are accepted. Multiple source labels may refer',
  'to the same app college across different tabs; within a tab, each unitid must be unique.', '',
  'Source scope is preserved: Babson’s graduate business-school label is attached to',
  'Babson, the New School’s New York/Paris label to the New School, and the source’s',
  'Colorado Denver/Anschutz label to the app’s University of Colorado Denver identity.',
  'Those rows should not be interpreted as separately measured undergraduate-only or campus-only scores.', '',
  'At the user’s request, the QS entry “Embry-Riddle Aeronautical University” is duplicated',
  'to both Daytona Beach (unitid 133553) and Prescott (unitid 104586). Both receive the',
  'same published source values and missing fields; these are shared institution data,',
  'not independently measured campus results.', '',
  ...table(['QS institution label', 'unitid', 'App university name'],
    p.matches.map(m => [m.qs_name, m.unitid, m.university_name])),
  '## Excluded US source institutions', '',
  'Separate medical and specialist institutions outside the app universe are not assigned',
  'to similarly named colleges. System-level or unspecified-campus records are excluded',
  'when they cannot be matched to a single app institution, except for the explicitly',
  'requested Embry-Riddle duplication documented above.', '',
  ...table(['QS institution label', 'Source rows', 'Reason'],
    p.exclusions.map(e => [e.qs_name, e.rows, e.reason])),
  '## Reproduction and verification', '',
  '`scripts/extract_qs.py` reads both workbooks with openpyxl and emits the extraction.',
  '`scripts/build_qs.mjs` writes this dictionary and the TSV through an artifact-tool workbook.',
  'Run the builder from the repository root with artifact-tool available and `QS_PYTHON`',
  'pointing to a Python interpreter with openpyxl. Source workbooks and the database are read-only.',
  'Checks cover the complete tab inventory, expected columns, unique app identifiers,',
  'duplicate matches within tabs, score bounds, agreement of methodology weights,',
  'missing values, absence of rank columns, and exact artifact workbook readback.', '',
];
await fs.writeFile('data/colleges/colleges_qs_columns.md', lines.join('\n'));
console.log(JSON.stringify({ output, colleges: p.rows.length, columns: p.headers.length,
  resultTabs: p.coverage.length, matchedSourceRows: p.coverage.reduce((a, c) => a + c.matched, 0),
  excludedUsInstitutions: p.exclusions.length }));
