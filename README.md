# Biscutella collection map

React/Leaflet map of public Biscutella sequencing collections submitted by the
Christian Parisod group and collaborators. ENA and NCBI SRA are queried
directly; NCBI-only genome projects are included where they are associated with
Rimjhim Roy Choudhury, Manuel Poretti, or Yile Huang.

The production map is designed for GitHub Pages at
`https://parisodlab.github.io/Tools/BiscutellaMap/`.

## Run locally

```bash
npm install
npm start
```

## Refresh collection data

```bash
python3 scripts/refresh_ena_collections.py
```

The script queries configured ENA and NCBI study accessions and discovers new
public Biscutella projects associated with ParisodLab collaborators. It
collapses runs to one record per biological sample, validates coordinates, and
writes `src/data/collections.json`. Samples without public coordinates remain in
the searchable list but do not receive map markers.

The only automatic correction is a documented Europe-bounds check for ENA
records whose latitude and longitude fields are swapped.

## Validate

```bash
npm test -- --watchAll=false
npm run build
```

## Deploy

The workflow in `.github/workflows/deploy.yml` refreshes ENA/NCBI data, tests,
and builds the static site as a downloadable artifact:

1. Push source changes to `rimjhimroy/biscutella_map`.
2. Download the `biscutella-map-site` artifact from the successful workflow.
3. Copy its contents into `Tools/BiscutellaMap/` in
   `parisodlab/parisodlab.github.io`.
4. Commit and push the ParisodLab site repository.

The workflow refreshes public data and creates a new build artifact on the first
day of every month. It also runs when triggered manually.
