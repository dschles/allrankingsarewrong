// Run from the repository root with @oai/artifact-tool available.
// CSRankings sources are pinned and hash-checked; the app database is not rebuilt.
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import assert from 'node:assert/strict';
import { Workbook } from '@oai/artifact-tool';

const revision = 'b2e76bcec658a429c26011530767528839d524df';
const expected = {
  'generated-author-info.csv': 'b92284079773e59cf0ec1b782062a2c511ef2882ba1d6088dab5d436a530042a',
  'institutions.csv': '254ead69bb539611cdf05033d5c95064db23acabddeca762b581f8ca5a867a70',
  'csrankings.js': '444e6523c60b95415916532cc8bf5db179c33b5cd9f4a2e0abf01b549b717f54',
};
const cache = process.env.CSRANKINGS_SOURCE_DIR || path.join(os.tmpdir(), `collegelist-csrankings-${revision}`);
await fs.mkdir(cache, { recursive: true });
await Promise.all(Object.entries(expected).map(async ([file, hash]) => {
  const local = path.join(cache, file);
  let data;
  try { data = await fs.readFile(local); }
  catch (e) {
    if (e.code !== 'ENOENT') throw e;
    const response = await fetch(`https://raw.githubusercontent.com/emeryberger/CSRankings/${revision}/${file}`);
    assert.ok(response.ok, `${file}: HTTP ${response.status}`);
    data = Buffer.from(await response.arrayBuffer());
    assert.equal(createHash('sha256').update(data).digest('hex'), hash, file);
    await fs.writeFile(local, data);
  }
  assert.equal(createHash('sha256').update(data).digest('hex'), hash, file);
}));
const result = spawnSync('python3', ['scripts/extract_csrankings.py', cache],
  { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
assert.equal(result.status, 0, result.stderr);
const p = JSON.parse(result.stdout);

// Execute only the site's definitions and scoring functions, before UI/chart code.
const source = await fs.readFile(path.join(cache, 'csrankings.js'), 'utf8');
const end = source.indexOf('    /* Count author publications per area for pie charts */');
assert.ok(end > 0);
const context = vm.createContext({});
vm.runInContext(source.slice(0, end) + '\n})(CSRankings || (CSRankings = {}));', context);
const csr = context.CSRankings;
for (const { area } of csr.areaMap) if (!(area in csr.parentMap)) csr.topLevelAreas[area] = area;
const groups = {
  systems_theory: [...csr.systemsAreas, ...csr.theoryAreas],
  ai: [...csr.aiAreas],
  all: Object.keys(csr.topLevelAreas),
};
assert.equal(groups.systems_theory.length, 15);
assert.equal(groups.ai.length, 5);
assert.equal(groups.all.length, 27);
const countryInfo = {}, countryAbbrv = {};
for (const r of p.institutions) { countryInfo[r.institution] = r.region; countryAbbrv[r.institution] = r.countryabbrv; }
const totals = {};
const conferences = {};
for (const [group, areas] of Object.entries(groups)) {
  const weights = {};
  for (const { area } of csr.areaMap) {
    weights[area] = areas.includes(csr.parentMap[area] || area) && !(area in csr.nextTier) ? 1 : 0;
  }
  conferences[group] = Object.keys(csr.parentMap).filter(area => weights[area] === 1);
  const faculty = {}, names = {}, facultyCount = {}, facultyAdjusted = {}, areaCounts = {};
  csr.buildDepartments(p.authors, 2024, 2026, weights, 'us', faculty, names,
    facultyCount, facultyAdjusted, countryInfo, countryAbbrv, areaCounts);
  const counts = csr.computeStats(names, areas.length, weights, areaCounts);
  totals[group] = { faculty, counts };

  // Independently reproduce every count and faculty set, without calling site functions.
  const independent = new Map();
  for (const r of p.authors) {
    if (!weights[r.area]) continue;
    if (!independent.has(r.dept)) independent.set(r.dept, { people: new Set(), sums: {} });
    const entry = independent.get(r.dept);
    entry.people.add(r.name);
    const area = csr.parentMap[r.area] || r.area;
    entry.sums[area] = (entry.sums[area] || 0) + Number(r.adjustedcount);
  }
  assert.equal(independent.size, Object.keys(counts).length);
  for (const [dept, entry] of independent) {
    assert.equal(entry.people.size, faculty[dept], dept);
    const geometricMean = Math.exp(areas.reduce((sum, area) => sum + Math.log1p(entry.sums[area] || 0), 0) / areas.length);
    assert.ok(Math.abs(geometricMean - counts[dept]) < 1e-10, dept);
  }
}
const headers = ['unitid', 'university_name', 'cs_count_per_faculty',
  'ai_count_per_faculty', 'cs_faculty_count', 'ai_faculty_count', 'total_faculty_count'];
const rows = Object.entries(p.matches).map(([dept, college]) => {
  const faculty = group => totals[group].faculty[dept] || 0;
  const rate = group => faculty(group) ? Number((totals[group].counts[dept] / faculty(group)).toFixed(10)) : null;
  return [college.unitid, college.university_name, rate('systems_theory'), rate('ai'),
    faculty('systems_theory'), faculty('ai'), faculty('all')];
}).sort((a, b) => a[0] - b[0]);
assert.equal(new Set(rows.map(r => r[0])).size, rows.length);
assert.ok(rows.every(r => r.slice(2).every(v => v === null || Number.isFinite(v))));
assert.ok(rows.every(r => r[6] >= Math.max(r[4], r[5])));
const workbook = Workbook.create();
const sheet = workbook.worksheets.add('CSRankings');
const matrix = [headers, ...rows];
const range = sheet.getRange(`A1:G${matrix.length}`);
range.values = matrix;
workbook.recalculate();
const readback = range.values;
assert.deepEqual(readback, matrix);
const escape = v => v === null ? '' : /[\t\r\n"]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v);
await fs.writeFile('data/colleges/colleges_csrankings.tsv',
  readback.map(r => r.map(escape).join('\t')).join('\n') + '\n');

const sourceUrl = `https://github.com/emeryberger/CSRankings/blob/${revision}`;
const lines = [
  '# CSRankings college data', '',
  `The TSV contains ${rows.length} matched app colleges and seven columns. Rows are sorted by unitid.`,
  'Only institutions marked `us` by CSRankings and present in the app’s 1,308-college universe are included.', '',
  '| Column | Definition |', '| --- | --- |',
  '| `unitid` | App/IPEDS institution identifier. |',
  '| `university_name` | Canonical university name used in the app. |',
  '| `cs_count_per_faculty` | Unrounded CSRankings Count for all 15 Systems + Theory areas, divided by contributing faculty in those areas. |',
  '| `ai_count_per_faculty` | Unrounded CSRankings Count for all 5 AI areas, divided by contributing faculty in those areas. |',
  '| `cs_faculty_count` | Distinct faculty with at least one included publication in Systems + Theory during 2024–2026. |',
  '| `ai_faculty_count` | Distinct faculty with at least one included publication in AI during 2024–2026. |',
  '| `total_faculty_count` | Distinct faculty with at least one included publication across all 27 CSRankings areas during 2024–2026, including interdisciplinary areas. Each person counts once per college. |', '',
  '## Calculation', '',
  'The publication window is calendar years 2024 through 2026, inclusive. Counts cover the whole',
  'window, not an annual average. 2026 is partial in this snapshot.',
  'For each group, let A_i be the sum of `adjustedcount` in area i and F the distinct contributing faculty count.',
  '`Count = product(A_i + 1)^(1 / number_of_selected_areas)` and `count_per_faculty = Count / F`.',
  'The +1 smoothing is preserved, with no subtraction afterward. Per-faculty values are rounded',
  'to ten decimal places only after dividing the unrounded Count. The website displays Count',
  'rounded to one decimal; dividing that displayed value may give a slightly different result.', '',
  'The website itself does not present Count as a per-faculty measure. This file divides its',
  'Count by its Faculty value, rather than dividing the arithmetic sum of publication credits.',
  'CSRankings publication credit splits each paper among all coauthors. Faculty are counted once',
  'within a group across all selected years and venues; a faculty member may count in both groups.',
  '`total_faculty_count` deduplicates across all areas, including AI, Systems, Theory, and',
  'Interdisciplinary. It is not the sum of the two group faculty counts.',
  'Faculty counts measure publication-active faculty in this dataset, not total department headcount.',
  'Affiliations follow the source snapshot, not a reconstructed employment history for each year.', '',
  'Registered institutions with no included publications in a group have faculty count 0 and a',
  'blank per-faculty value (division by zero is undefined). Colleges absent from the matched',
  'CSRankings institution list are omitted, not assigned zero research activity.', '',
  '## Selected areas and venues', '',
  'The selections reproduce the site’s default top-tier venues when the group checkboxes are enabled.',
  'Optional next-tier conferences remain off. AI uses the site’s AI group; interdisciplinary',
  'areas such as robotics and human-computer interaction are included in `total_faculty_count`',
  'but not in the AI or Systems + Theory columns.', '',
  `- Systems + Theory area codes: ${groups.systems_theory.join(', ')}.`,
  `- AI area codes: ${groups.ai.join(', ')}.`,
  `- Additional interdisciplinary area codes included in the total: ${csr.interdisciplinaryAreas.join(', ')}.`,
  `- Systems + Theory conference codes: ${conferences.systems_theory.join(', ')}.`,
  `- AI conference codes: ${conferences.ai.join(', ')}.`, '',
  `- All-area conference codes used for total faculty: ${conferences.all.join(', ')}.`, '',
  '## Sources and reproducibility', '',
  `- GitHub revision: [${revision}](https://github.com/emeryberger/CSRankings/commit/${revision}), dated 2026-09-12.`,
  `- [Publication data](${sourceUrl}/generated-author-info.csv).`,
  `- [Institution geography and homepages](${sourceUrl}/institutions.csv).`,
  `- [Area definitions and scoring functions](${sourceUrl}/csrankings.js).`,
  '- [CSRankings website](https://csrankings.org/) and [methodology FAQ](https://csrankings.org/faq.html).',
  '- App identities: `colleges_applications.tsv` and `colleges_urls.tsv`.', '',
  'On extraction (2026-09-23), the publication CSV, institution CSV, and JavaScript on the live site',
  'were byte-identical to this pinned GitHub snapshot. The builder hash-checks its source files.',
  'The exact source `buildDepartments` and `computeStats` functions produce the counts; independent',
  'set-based faculty counts and log-space geometric means verify every department/group result.',
  'The app database and existing rankings are not modified.', '',
  '## Institution matching', '',
  'Names use exact normalized app names/aliases and explicit campus mappings, never fuzzy matches.',
  'Source homepages identify Minnesota as Twin Cities, Rutgers as New Brunswick, Michigan as Ann Arbor,',
  'Nebraska as Lincoln, Nevada as Reno, North Carolina as Chapel Hill, and Tennessee as Knoxville.',
  'The source’s legacy IUPUI label is attached to the app’s Indiana University - Indianapolis identity.',
  'LIU Post is attached to the app’s Long Island University identity; its data remain scoped to the',
  'source’s Post campus. These mappings do not duplicate institution results to other campuses.', '',
  '| CSRankings institution | unitid | App university name | Source homepage |',
  '| --- | --- | --- | --- |',
  ...Object.entries(p.matches).sort(([a], [b]) => a.localeCompare(b)).map(([name, c]) =>
    `| ${name} | ${c.unitid} | ${c.university_name} | ${c.homepage} |`), '',
  '## Excluded source institutions', '',
  ...Object.entries(p.excluded).map(([name, reason]) => `- ${name}: ${reason}`), '',
  '## Rebuild', '',
  'Run `scripts/build_csrankings.mjs` from the repository root with `@oai/artifact-tool` available.',
  'It downloads the pinned source files into a temporary cache, or uses `CSRANKINGS_SOURCE_DIR`',
  'when provided. `scripts/extract_csrankings.py` requires only Python’s standard library.', '',
];
await fs.writeFile('data/colleges/colleges_csrankings_columns.md', lines.join('\n'));
console.log(JSON.stringify({ colleges: rows.length, columns: headers.length,
  sourceUsInstitutions: p.us_institutions, excluded: Object.keys(p.excluded).length,
  systemsTheoryActive: rows.filter(r => r[4] > 0).length, aiActive: rows.filter(r => r[5] > 0).length,
  examples: rows.filter(r => ['MIT', 'Stanford University', 'Carnegie Mellon University'].includes(r[1])) }, null, 2));
