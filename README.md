# Biscutella collection map

React/Leaflet map of public Biscutella sequencing collections submitted by the
Christian Parisod group and collaborators. ENA and NCBI SRA are queried
directly; NCBI-only genome projects are included where they are associated with
Rimjhim Roy Choudhury, Manuel Poretti, or Yile Huang.

The production map is designed for GitHub Pages at
`https://parisodlab.github.io/biscutella-map/`.

## Run locally

```bash
npm install
npm start
```

## Refresh collection data

```bash
python3 scripts/refresh_ena_collections.py
```

The script queries the configured ENA and NCBI study accessions, collapses runs
to one record per biological sample, validates coordinates, and writes
`src/data/collections.json`. Samples without public coordinates remain in the
searchable list but do not receive map markers.

The only automatic correction is a documented Europe-bounds check for ENA
records whose latitude and longitude fields are swapped.

## Validate

```bash
npm test -- --watchAll=false
npm run build
```

## Deploy

The workflow in `.github/workflows/deploy.yml` refreshes ENA/NCBI data, tests,
builds, and deploys the map to GitHub Pages:

1. Create `parisodlab/biscutella-map` on GitHub.
2. Push this repository with `main` as its default branch.
3. In **Settings → Pages**, select **GitHub Actions** as the source.
4. Run the **Build and deploy Biscutella map** workflow once, or push to `main`.

The workflow also refreshes and redeploys the public data every Monday.
