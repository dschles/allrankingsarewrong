#!/bin/bash
# Downloads the raw HERD / GSS / IPEDS files used to build the research columns.
# Idempotent: skips any archive already present. Everything lands in
# data_sources/research/sources/, which is gitignored (~29 MB of archives, ~142 MB extracted).
set -euo pipefail

cd "$(dirname "$0")/../.."
mkdir -p data_sources/research/sources
cd data_sources/research/sources

HERD=https://ncses.nsf.gov/821/assets/0/files
GSS=https://ncses.nsf.gov/826/assets/0/files
IPEDS=https://nces.ed.gov/ipeds/datacenter/data

fetch() {  # url, filename
  if [ -f "$2" ]; then
    echo "have   $2"
  else
    echo "get    $2"
    curl -sSL -o "$2" "$1"
  fi
}

# HERD FY2024. Standard form carries field x agency detail; short form is
# major-field only and is a separate file, not a subset of the standard one.
fetch "$HERD/higher_education_r_and_d_2024.zip"       herd2024.zip
fetch "$HERD/higher_education_r_and_d_2024_short.zip" herd2024_short.zip

# GSS 2024. Only the .xlsx is extracted; the .sas7bdat is the same data.
fetch "$GSS/graduate_students_postdocs_2024.zip" gss2024.zip

# IPEDS Completions 2023-24 (UNITID x CIPCODE x AWLEVEL).
fetch "$IPEDS/C2024_A.zip" c2024_a.zip

unzip -o -q herd2024.zip       herd2024.csv
unzip -o -q herd2024_short.zip short2024.csv
unzip -o -q gss2024.zip        gss2024_Code.xlsx
unzip -o -q c2024_a.zip        C2024_a.csv

# GSS ships only .xlsx/.sas7bdat. Flatten its three sheets to CSV so the build
# steps need nothing beyond duckdb. all_varchar keeps UNITID from becoming a
# float and dropping its leading zeros.
for sheet in Race Support PD_NFR; do
  if [ ! -f "gss2024_$sheet.csv" ]; then
    echo "conv   gss2024_$sheet.csv"
    python3 -c "
import duckdb, sys
con = duckdb.connect()
con.execute('INSTALL excel; LOAD excel;')
con.execute(\"COPY (SELECT * FROM read_xlsx('gss2024_Code.xlsx', sheet='$sheet', all_varchar=true)) TO 'gss2024_$sheet.csv' (HEADER)\")
"
  fi
done

echo "ok     data_sources/research/sources/ ready"
