import { render, screen } from "@testing-library/react";
import App from "./App";
import collections from "./data/collections.json";

jest.mock("react-leaflet", () => ({
  CircleMarker: ({ children }) => <div>{children}</div>,
  MapContainer: ({ children }) => <div>{children}</div>,
  Popup: ({ children }) => <div>{children}</div>,
  TileLayer: () => <div />,
  Tooltip: ({ children }) => <div>{children}</div>,
  useMapEvents: () => ({
    getZoom: () => 4,
    flyTo: jest.fn(),
  }),
}));

test("renders the collection map and public-data source", () => {
  render(<App />);

  expect(
    screen.getByRole("heading", { name: /Biscutella collection map/i })
  ).toBeInTheDocument();
  expect(screen.getByText(/ENA records mirrored by NCBI SRA/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/Find a sample or population/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Project" })).toBeInTheDocument();
});

test("generated collection data contains mapped and unmapped ENA samples", () => {
  expect(collections.stats.runRecords).toBeGreaterThan(0);
  expect(collections.stats.mappedSamples).toBeGreaterThan(0);
  expect(collections.stats.unmappedSamples).toBeGreaterThan(0);
  expect(collections.samples.every((sample) => sample.sampleName)).toBe(true);
  for (const readType of ["Illumina", "PacBio", "Nanopore", "Hi-C"]) {
    expect(
      collections.samples.some((sample) => sample.readTypes.includes(readType))
    ).toBe(true);
  }
});
