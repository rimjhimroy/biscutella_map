import { useEffect, useMemo, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Popup,
  TileLayer,
  Tooltip,
  useMapEvents,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import collections from "./data/collections.json";
import "./App.css";

const TYPE_COLORS = {
  Illumina: "#2563eb",
  PacBio: "#dc2626",
  Nanopore: "#7c3aed",
  "Hi-C": "#059669",
  Other: "#64748b",
};

const READ_TYPES = ["Illumina", "PacBio", "Nanopore", "Hi-C"];

const PROJECT_COLORS = [
  "#2563eb",
  "#dc2626",
  "#7c3aed",
  "#059669",
  "#d97706",
  "#0891b2",
  "#db2777",
  "#4f46e5",
  "#65a30d",
  "#0f766e",
  "#9333ea",
];

function projectColor(project, studies) {
  const index = Math.max(
    0,
    studies.findIndex((study) => study.study_accession === project)
  );
  return PROJECT_COLORS[index % PROJECT_COLORS.length];
}

function groupColor(samples, groupBy) {
  if (groupBy === "project") {
    return projectColor(
      samples[0].studyAccession,
      collections.studies
    );
  }

  const activeTypes = new Set(samples.flatMap((sample) => sample.readTypes));
  for (const type of ["Nanopore", "PacBio", "Hi-C", "Illumina"]) {
    if (activeTypes.has(type)) return TYPE_COLORS[type];
  }
  return TYPE_COLORS.Other;
}

function MapViewport({ onZoom, selectedSample }) {
  const map = useMapEvents({
    zoomend: () => onZoom(map.getZoom()),
  });

  useEffect(() => {
    if (selectedSample?.latitude != null && selectedSample?.longitude != null) {
      map.flyTo(
        [selectedSample.latitude, selectedSample.longitude],
        Math.max(map.getZoom(), 9),
        { duration: 0.8 }
      );
    }
  }, [map, selectedSample]);

  return null;
}

function LocationMarker({
  coordinate,
  samples,
  showLabels,
  selectedSample,
  groupBy,
}) {
  const selected = samples.some((sample) => sample.id === selectedSample?.id);
  const center = [coordinate.latitude, coordinate.longitude];
  const sampleCount = samples.length;
  const firstSample = samples[0];
  const label =
    sampleCount === 1
      ? firstSample.sampleName
      : `${firstSample.location || firstSample.country || firstSample.sampleName} · ${sampleCount} samples`;

  return (
    <CircleMarker
      center={center}
      radius={selected ? 11 : Math.min(8 + Math.log2(sampleCount + 1), 14)}
      pathOptions={{
        color: selected ? "#111827" : "#ffffff",
        weight: selected ? 3 : 2,
        fillColor: groupColor(samples, groupBy),
        fillOpacity: selected ? 1 : 0.88,
      }}
    >
      {(showLabels || selected) && (
        <Tooltip permanent direction="top" offset={[0, -8]} opacity={0.92}>
          {selected ? selectedSample.sampleName : label}
        </Tooltip>
      )}
      <Popup minWidth={280} maxWidth={430} className="collection-popup">
        <div className="popup-heading">
          <strong>{label}</strong>
          <span>{sampleCount === 1 ? "1 sample" : `${sampleCount} samples`}</span>
        </div>
        <p>
          {center[0].toFixed(5)}, {center[1].toFixed(5)}
        </p>
        <div className="sample-scroll">
          {samples.map((sample) => (
            <article
              className={`popup-sample ${sample.id === selectedSample?.id ? "is-selected" : ""}`}
              key={sample.id}
            >
              <strong>{sample.sampleName}</strong>
              <span>{sample.readTypes.join(" + ")}</span>
              <span>{sample.strategies.join("; ")}</span>
              <a
                href={sample.sampleUrl}
                target="_blank"
                rel="noreferrer"
              >
                {sample.sampleAccession}
              </a>
            </article>
          ))}
        </div>
      </Popup>
    </CircleMarker>
  );
}

function App() {
  const [query, setQuery] = useState("");
  const [enabledTypes, setEnabledTypes] = useState(new Set(READ_TYPES));
  const [selectedStudy, setSelectedStudy] = useState("all");
  const [groupBy, setGroupBy] = useState("technology");
  const [selectedSampleId, setSelectedSampleId] = useState("");
  const [zoom, setZoom] = useState(4);

  const filteredSamples = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return collections.samples.filter((sample) => {
      if (selectedStudy !== "all" && sample.studyAccession !== selectedStudy) {
        return false;
      }
      if (
        !sample.readTypes.some((readType) => enabledTypes.has(readType)) &&
        !sample.readTypes.includes("Other")
      ) {
        return false;
      }
      if (!normalizedQuery) return true;
      return [
        sample.sampleName,
        sample.sampleAlias,
        sample.sampleAccession,
        sample.country,
        sample.location,
        sample.studyAccession,
        ...sample.strategies,
      ]
        .join(" ")
        .toLowerCase()
        .includes(normalizedQuery);
    });
  }, [enabledTypes, query, selectedStudy]);

  const mappedSamples = useMemo(
    () => filteredSamples.filter((sample) => sample.latitude !== null),
    [filteredSamples]
  );

  const coordinateGroups = useMemo(() => {
    const groups = new Map();
    for (const sample of mappedSamples) {
      const projectKey =
        groupBy === "project" ? sample.studyAccession : "all-projects";
      const key = `${sample.latitude}:${sample.longitude}:${projectKey}`;
      if (!groups.has(key)) {
        groups.set(key, {
          latitude: sample.latitude,
          longitude: sample.longitude,
          samples: [],
        });
      }
      groups.get(key).samples.push(sample);
    }
    return [...groups.values()];
  }, [mappedSamples, groupBy]);

  const selectedSample = collections.samples.find(
    (sample) => sample.id === selectedSampleId
  );

  const toggleReadType = (readType) => {
    setEnabledTypes((current) => {
      const next = new Set(current);
      if (next.has(readType)) {
        next.delete(readType);
      } else {
        next.add(readType);
      }
      return next;
    });
  };

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">Parisod Lab · public sequencing collections</p>
          <h1>Biscutella collection map</h1>
          <p className="subtitle">
            ENA records mirrored by NCBI SRA, grouped by collection coordinates.
          </p>
        </div>
        <div className="source-stamp">
          <strong>{collections.stats.mappedSamples.toLocaleString()}</strong>
          <span>samples mapped</span>
          <small>
            Refreshed {new Date(collections.generatedAt).toLocaleDateString()}
          </small>
        </div>
      </header>

      <section className="map-layout">
        <aside className="filters-panel">
          <label className="search-label" htmlFor="sample-search">
            Find a sample or population
          </label>
          <input
            id="sample-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. A2-Sch or PRJEB48987"
          />

          <fieldset>
            <legend>Color markers by</legend>
            <div className="view-toggle" aria-label="Marker grouping">
              <button
                type="button"
                className={groupBy === "technology" ? "is-active" : ""}
                onClick={() => setGroupBy("technology")}
              >
                Read technology
              </button>
              <button
                type="button"
                className={groupBy === "project" ? "is-active" : ""}
                onClick={() => setGroupBy("project")}
              >
                Project
              </button>
            </div>
          </fieldset>

          <fieldset>
            <legend>Read technology filters</legend>
            {READ_TYPES.map((readType) => {
              const count = collections.samples.filter((sample) =>
                sample.readTypes.includes(readType)
              ).length;
              return (
                <label className="filter-option" key={readType}>
                  <input
                    type="checkbox"
                    checked={enabledTypes.has(readType)}
                    disabled={count === 0}
                    onChange={() => toggleReadType(readType)}
                  />
                  <span
                    className="legend-dot"
                    style={{ backgroundColor: TYPE_COLORS[readType] }}
                  />
                  <span>{readType}</span>
                  <small>{count.toLocaleString()}</small>
                </label>
              );
            })}
          </fieldset>

          {groupBy === "project" && (
            <fieldset className="project-legend">
              <legend>Project colors</legend>
              {collections.studies
                .filter((study) =>
                  collections.samples.some(
                    (sample) =>
                      sample.studyAccession === study.study_accession &&
                      sample.latitude !== null
                  )
                )
                .map((study) => (
                  <div className="project-legend-item" key={study.study_accession}>
                    <span
                      className="legend-dot"
                      style={{
                        backgroundColor: projectColor(
                          study.study_accession,
                          collections.studies
                        ),
                      }}
                    />
                    <span>{study.study_accession}</span>
                  </div>
                ))}
            </fieldset>
          )}

          <label className="field-label" htmlFor="study-filter">
            ENA study
          </label>
          <select
            id="study-filter"
            value={selectedStudy}
            onChange={(event) => setSelectedStudy(event.target.value)}
          >
            <option value="all">All Parisod Biscutella studies</option>
            {collections.studies
              .filter((study) =>
                collections.samples.some(
                  (sample) => sample.studyAccession === study.study_accession
                )
              )
              .map((study) => (
                <option key={study.study_accession} value={study.study_accession}>
                  {study.study_accession} · {study.study_title}
                </option>
              ))}
          </select>

          <div className="results-summary" aria-live="polite">
            <strong>{filteredSamples.length.toLocaleString()}</strong> samples
            <span>{mappedSamples.length.toLocaleString()} have coordinates</span>
          </div>

          <div className="sample-list" aria-label="Matching samples">
            {filteredSamples.slice(0, 250).map((sample) => (
              <button
                type="button"
                className={`sample-row ${sample.id === selectedSampleId ? "is-selected" : ""}`}
                key={sample.id}
                disabled={sample.latitude === null}
                onClick={() => setSelectedSampleId(sample.id)}
              >
                <span>{sample.sampleName}</span>
                <small>{sample.readTypes.join(" + ")}</small>
                <em>
                  {sample.latitude === null
                    ? "no public coordinates"
                    : `${sample.sourceArchive} · ${sample.studyAccession}`}
                </em>
              </button>
            ))}
            {filteredSamples.length > 250 && (
              <p className="list-note">
                Showing the first 250. Refine the search to inspect a sample.
              </p>
            )}
            {filteredSamples.length === 0 && (
              <p className="empty-results">No samples match these filters.</p>
            )}
          </div>
        </aside>

        <div className="map-panel">
          <MapContainer
            center={[46.5, 8.5]}
            zoom={4}
            minZoom={3}
            maxZoom={18}
            scrollWheelZoom
          >
            <MapViewport
              onZoom={setZoom}
              selectedSample={selectedSample}
            />
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {coordinateGroups.map((coordinate) => (
              <LocationMarker
                coordinate={coordinate}
                samples={coordinate.samples}
                showLabels={zoom >= 8}
                selectedSample={selectedSample}
                groupBy={groupBy}
                key={`${coordinate.latitude}:${coordinate.longitude}`}
              />
            ))}
          </MapContainer>
          <div className="map-caption">
            <span>
              Zoom to level 8 to show sample labels. Markers with multiple
              samples list every sample in the pop-up.
            </span>
            <span>
              {collections.stats.unmappedSamples} public samples lack
              coordinates.
            </span>
          </div>
        </div>
      </section>
    </main>
  );
}

export default App;
