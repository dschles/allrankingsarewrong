"""Read a pinned CSRankings snapshot and match US institutions to app identities."""
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(sys.argv[1])


def norm(name):
    name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    name = re.sub(r'\buniv\.', 'university', name)
    name = re.sub(r'\binst\.', 'institute', name)
    name = re.sub(r'^the\s+', '', name).replace('&', 'and')
    return re.sub(r'[^a-z0-9]', '', name)


def read(path, delimiter=','):
    with path.open(newline='') as f:
        return list(csv.DictReader(f, delimiter=delimiter))


base = read(ROOT / 'data/colleges/colleges_applications.tsv', '\t')
canonical = {int(r['unitid']): r['university_name'] for r in base}
assert len(canonical) == len(base) == 1308
lookup = {}
for r in base + read(ROOT / 'data/colleges/colleges_urls.tsv', '\t'):
    uid = int(r['unitid'])
    if uid not in canonical:
        continue
    for name in (r['university_name'], r.get('alias')):
        if name:
            key = norm(name)
            assert key not in lookup or lookup[key] == uid
            lookup[key] = uid

# Explicit campus/name matches; source institution homepages distinguish campuses.
MANUAL = {
    'College of William and Mary': 231624,
    'Colorado State University': 126818,
    'IUPUI': 151111,
    'Kent State University': 203517,
    'LIU Post': 192448,
    'Missouri S&T': 178411,
    'NJIT': 185828,
    'New Mexico Tech': 187967,
    'New York Tech': 194091,
    'Rutgers University': 186380,
    'SIU Carbondale': 149222,
    'Texas A&M University': 228723,
    'UCCS': 126580,
    'UNC - Charlotte': 199139,
    'UNC - Greensboro': 199148,
    'Univ. of Arkansas - Little Rock': 106245,
    'Univ. of Illinois at Urbana-Champaign': 145637,
    'Univ. of Louisiana - Lafayette': 160658,
    'University at Albany - SUNY': 196060,
    'University of Alabama - Birmingham': 100663,
    'University of Alabama - Huntsville': 100706,
    'University of Illinois at Chicago': 145600,
    'University of Michigan': 170976,
    'University of Minnesota': 174066,
    'University of Nebraska': 181464,
    'University of Nebraska - Omaha': 181394,
    'University of Nevada': 182290,
    'University of North Carolina': 199120,
    'University of Oklahoma': 207500,
    'University of Tennessee': 221759,
    'University of Texas - El Paso': 228796,
}
EXCLUDED = {
    'Air Force Inst. of Technology': 'Separate graduate institution outside the app universe.',
    'CUNY': 'Source homepage identifies the CUNY Graduate Center, not an app undergraduate campus.',
    'Claremont Graduate University': 'Separate graduate institution outside the app universe.',
    'Naval Postgraduate School': 'Separate graduate institution outside the app universe.',
    'OHSU': 'Oregon Health & Science University is outside the app universe.',
    'TTI Chicago': 'Toyota Technological Institute at Chicago is outside the app universe.',
}
institutions = read(SOURCE / 'institutions.csv')
us = {r['institution']: r for r in institutions if r['countryabbrv'] == 'us'}
matches = {}
for name in us:
    if name in EXCLUDED:
        continue
    uid = MANUAL.get(name, lookup.get(norm(name)))
    assert uid in canonical, f'Unreviewed institution: {name}'
    matches[name] = {'unitid': uid, 'university_name': canonical[uid], 'homepage': us[name]['homepage']}
assert len({r['unitid'] for r in matches.values()}) == len(matches)
authors = [r for r in read(SOURCE / 'generated-author-info.csv')
           if r['dept'] in us and 2024 <= int(r['year']) <= 2026]
assert all(float(r['count']) > 0 and float(r['adjustedcount']) > 0 for r in authors)
assert all(float(r['adjustedcount']) <= float(r['count']) for r in authors)
print(json.dumps({'matches': matches, 'excluded': EXCLUDED, 'authors': authors,
                  'us_institutions': len(us), 'institutions': institutions}, allow_nan=False))
