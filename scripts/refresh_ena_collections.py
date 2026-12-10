#!/usr/bin/env python3
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


STUDIES = [
    "PRJEB67631",
    "PRJEB79036",
    "PRJEB72221",
    "PRJEB48987",
    "PRJEB48869",
    "PRJEB56527",
    "PRJEB48599",
    "PRJEB48469",
]

NCBI_STUDIES = [
    "PRJNA646339",
    "PRJNA1124645",
    "PRJNA1439612",
]

NCBI_PUBLIC_QUERIES = [
    'Biscutella[Organism] AND ("University of Bern"[All Fields])',
    'Biscutella[Organism] AND ("University of Fribourg"[All Fields])',
    'Biscutella[Organism] AND ("Masaryk University"[All Fields])',
    'Biscutella[Organism] AND ("Christian Parisod"[All Fields])',
]

ENA_API = "https://www.ebi.ac.uk/ena/portal/api/search"
NCBI_API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
RUN_FIELDS = [
    "run_accession",
    "experiment_accession",
    "study_accession",
    "sample_accession",
    "sample_alias",
    "sample_title",
    "scientific_name",
    "library_strategy",
    "library_source",
    "instrument_platform",
    "instrument_model",
    "library_layout",
    "read_count",
    "base_count",
    "lat",
    "lon",
    "collection_date",
    "country",
    "location",
]
STUDY_FIELDS = [
    "study_accession",
    "study_title",
    "study_description",
    "center_name",
]
OUTPUT = Path(__file__).resolve().parents[1] / "src" / "data" / "collections.json"


def ena_search(result, query, fields):
    params = urllib.parse.urlencode(
        {
            "result": result,
            "query": query,
            "fields": ",".join(fields),
            "format": "json",
            "limit": "0",
        }
    )
    with urllib.request.urlopen(f"{ENA_API}?{params}", timeout=120) as response:
        return json.load(response)


def discover_ena_studies():
    rows = ena_search(
        "study", 'center_name="Christian Parisod"', STUDY_FIELDS
    )
    discovered = {
        row["study_accession"]
        for row in rows
        if "biscutella"
        in " ".join(
            [
                row.get("study_title", ""),
                row.get("study_description", ""),
            ]
        ).lower()
    }
    return sorted(discovered)


def ncbi_json(database, operation, **params):
    params["db"] = database
    if operation == "esearch":
        params.setdefault("retmode", "json")
    elif operation == "esummary":
        params.setdefault("retmode", "json")
    url = f"{NCBI_API}/{operation}.fcgi?{urllib.parse.urlencode(params)}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                result = json.load(response)
            time.sleep(0.4)
            return result
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 4:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("NCBI request failed after retries")


def ncbi_xml(database, accessions):
    params = urllib.parse.urlencode(
        {"db": database, "id": ",".join(accessions), "retmode": "xml"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(
                f"{NCBI_API}/efetch.fcgi?{params}", timeout=120
            ) as response:
                result = ET.fromstring(response.read())
            time.sleep(0.4)
            return result
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 4:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("NCBI XML request failed after retries")


def chunks(values, size):
    return [values[index : index + size] for index in range(0, len(values), size)]


def normalize_coordinates(lat, lon):
    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return None, None, None

    if 35 <= lat <= 72 and -15 <= lon <= 35:
        return round(lat, 7), round(lon, 7), None

    # Some ENA samples from the Parisod submissions contain swapped fields.
    if 35 <= lon <= 72 and -15 <= lat <= 35:
        return round(lon, 7), round(lat, 7), "ENA latitude and longitude swapped"

    return None, None, "Coordinates outside expected European sampling range"


def parse_ncbi_lat_lon(value):
    match = re.match(
        r"\s*([0-9.]+)\s+([NS])\s+([0-9.]+)\s+([EW])", value or "", re.I
    )
    if not match:
        return "", ""
    latitude = float(match.group(1)) * (1 if match.group(2).upper() == "N" else -1)
    longitude = float(match.group(3)) * (1 if match.group(4).upper() == "E" else -1)
    return str(latitude), str(longitude)


def read_types(row):
    values = []
    platform = (row.get("instrument_platform") or "").upper()
    if "ILLUMINA" in platform:
        values.append("Illumina")
    elif "PACBIO" in platform:
        values.append("PacBio")
    elif "NANOPORE" in platform or "ONT" in platform:
        values.append("Nanopore")

    strategy_text = " ".join(
        [row.get("library_strategy") or "", row.get("title") or ""]
    ).upper()
    if any(term in strategy_text for term in ("HI-C", "HIC", "CHICAGO", "OMNI-C")):
        values.append("Hi-C")

    return values or ["Other"]


def strategy_label(row):
    title = (row.get("title") or "").lower()
    value = row.get("library_strategy")
    labels = {
        "RAD-Seq": "ddRAD/RAD-seq",
        "ssRNA-seq": "RNA-seq",
        "RNA-Seq": "RNA-seq",
        "WGS": "Whole-genome sequencing",
        "Hi-C": "Hi-C",
    }
    if any(term in title for term in ("hi-c", "hic", "chicago", "omni-c")):
        return "Hi-C"
    return labels.get(value, value or "Unspecified")


def get_ncbi_projects():
    projects = {}
    ids = []
    for accession in NCBI_STUDIES:
        result = ncbi_json(
            "bioproject", "esearch", term=f"{accession}[BioProject]", retmax=10
        )
        project_ids = result["esearchresult"]["idlist"]
        if project_ids:
            ids.extend(project_ids)

    summary = ncbi_json("bioproject", "esummary", id=",".join(ids))
    for project_id in summary["result"]["uids"]:
        project = summary["result"][project_id]
        accession = project["project_acc"]
        projects[accession] = {
            "study_accession": accession,
            "study_title": project["project_title"],
            "study_description": project["project_description"],
            "center_name": project["submitter_organization"],
        }
    return projects


def discover_ncbi_studies():
    discovered = set()
    for query in NCBI_PUBLIC_QUERIES:
        result = ncbi_json("bioproject", "esearch", term=query, retmax=2000)
        if not result["esearchresult"]["idlist"]:
            continue
        summary = ncbi_json(
            "bioproject",
            "esummary",
            id=",".join(result["esearchresult"]["idlist"]),
        )
        for project_id in summary["result"]["uids"]:
            project = summary["result"][project_id]
            title = (
                project.get("project_title", "")
                + " "
                + project.get("project_description", "")
            ).lower()
            if "biscutella" in title and project["project_acc"].startswith("PRJNA"):
                discovered.add(project["project_acc"])
    return sorted(discovered)


def get_ncbi_runs():
    run_summaries = []
    for accession in NCBI_STUDIES:
        search = ncbi_json(
            "sra", "esearch", term=f"{accession}[BioProject]", retmax=2000
        )
        for id_chunk in chunks(search["esearchresult"]["idlist"], 100):
            summary = ncbi_json("sra", "esummary", id=",".join(id_chunk))
            run_summaries.extend(
                summary["result"][uid] for uid in summary["result"]["uids"]
            )

    runs = []
    for summary in run_summaries:
        experiment = ET.fromstring(
            f"<experiment>{summary['expxml']}</experiment>"
        )
        title = experiment.findtext(".//Summary/Title", "")
        platform = experiment.find(".//Summary/Platform")
        library = experiment.find(".//Library_descriptor")
        sample = experiment.findtext(".//Sample")
        if sample is None:
            sample = experiment.find(".//Sample")
        sample_node = experiment.find(".//Sample")
        sample_acc = (
            sample_node.attrib.get("acc", "") if sample_node is not None else ""
        )
        biosample = experiment.findtext(".//Biosample", "")
        study = experiment.findtext(".//Study")
        study_node = experiment.find(".//Study")
        bioproject = experiment.findtext(".//Bioproject", "")
        run_node = ET.fromstring(f"<runs>{summary.get('runs', '')}</runs>").find(
            ".//Run"
        )
        organism = experiment.find(".//Organism")
        layout = library.find("LIBRARY_LAYOUT/*") if library is not None else None
        statistics = experiment.find(".//Summary/Statistics")

        runs.append(
            {
                "source": "NCBI SRA",
                "run_accession": run_node.attrib.get("acc", "")
                if run_node is not None
                else "",
                "experiment_accession": experiment.find(".//Experiment").attrib.get(
                    "acc", ""
                ),
                "study_accession": bioproject or study_node.attrib.get("acc", ""),
                "sample_accession": sample_acc,
                "biosample_accession": biosample,
                "sample_title": "",
                "title": title,
                "scientific_name": organism.attrib.get("ScientificName", "")
                if organism is not None
                else "",
                "library_strategy": library.findtext("LIBRARY_STRATEGY", "")
                if library is not None
                else "",
                "library_source": library.findtext("LIBRARY_SOURCE", "")
                if library is not None
                else "",
                "instrument_platform": platform.text.strip()
                if platform is not None and platform.text
                else "",
                "instrument_model": platform.attrib.get("instrument_model", "")
                if platform is not None
                else "",
                "library_layout": layout.tag if layout is not None else "",
                "read_count": statistics.attrib.get("total_spots", "")
                if statistics is not None
                else "",
                "base_count": statistics.attrib.get("total_bases", "")
                if statistics is not None
                else "",
                "lat": "",
                "lon": "",
                "collection_date": "",
                "country": "",
                "location": "",
            }
        )

    biosamples = sorted(
        {run["biosample_accession"] for run in runs if run["biosample_accession"]}
    )
    sample_metadata = {}
    for accession_chunk in chunks(biosamples, 100):
        root = ncbi_xml("biosample", accession_chunk)
        for biosample in root.findall("BioSample"):
            accession = biosample.attrib["accession"]
            identifiers = {
                identifier.attrib.get("db_label"): identifier.text
                for identifier in biosample.findall("./Ids/Id")
                if identifier.attrib.get("db_label")
            }
            attributes = {
                attribute.attrib.get("harmonized_name")
                or attribute.attrib.get("attribute_name"): attribute.text
                for attribute in biosample.findall("./Attributes/Attribute")
            }
            lat, lon = parse_ncbi_lat_lon(attributes.get("lat_lon", ""))
            location = attributes.get("geo_loc_name", "")
            sample_metadata[accession] = {
                "sample_alias": identifiers.get("Sample name", ""),
                "sample_title": identifiers.get("Sample name", accession),
                "lat": lat,
                "lon": lon,
                "collection_date": attributes.get("collection_date", ""),
                "country": location.split(":", 1)[0],
                "location": location.split(":", 1)[-1].strip()
                if ":" in location
                else location,
            }

    for run in runs:
        metadata = sample_metadata.get(run["biosample_accession"], {})
        run.update(metadata)

    return runs


def main():
    studies = {}
    global STUDIES, NCBI_STUDIES
    STUDIES = sorted(set(STUDIES + discover_ena_studies()))
    NCBI_STUDIES = sorted(set(NCBI_STUDIES + discover_ncbi_studies()))
    runs = get_ncbi_runs()
    studies.update(get_ncbi_projects())

    for accession in STUDIES:
        study_rows = ena_search(
            "study", f"study_accession={accession}", STUDY_FIELDS
        )
        if study_rows:
            studies[accession] = study_rows[0]
        else:
            studies[accession] = {
                "study_accession": accession,
                "study_title": accession,
                "study_description": "",
                "center_name": "Christian Parisod",
            }

        runs.extend(
            ena_search("read_run", f"study_accession={accession}", RUN_FIELDS)
        )

    grouped = defaultdict(list)
    for run in runs:
        run.setdefault("source", "ENA")
        sample_accession = run.get("biosample_accession") or run.get(
            "sample_accession"
        )
        if sample_accession:
            grouped[(run["source"], run["study_accession"], sample_accession)].append(run)

    samples = []
    for (
        source,
        study_accession,
        sample_accession,
    ), sample_runs in sorted(grouped.items()):
        first = sample_runs[0]
        latitude, longitude, coordinate_note = normalize_coordinates(
            first.get("lat"), first.get("lon")
        )
        types = sorted(
            {value for run in sample_runs for value in read_types(run)}
        )
        strategies = sorted(
            {strategy_label(run) for run in sample_runs}
        )
        instruments = sorted(
            {
                run.get("instrument_model")
                for run in sample_runs
                if run.get("instrument_model")
            }
        )
        run_accessions = sorted(
            {
                run.get("run_accession")
                for run in sample_runs
                if run.get("run_accession")
            }
        )
        read_count = sum(
            int(run.get("read_count") or 0) for run in sample_runs
        )
        base_count = sum(
            int(run.get("base_count") or 0) for run in sample_runs
        )

        samples.append(
            {
                "id": f"{study_accession}:{sample_accession}",
                "sampleName": first.get("sample_title")
                or first.get("sample_alias")
                or sample_accession,
                "sampleAlias": first.get("sample_alias") or "",
                "sampleAccession": sample_accession,
                "studyAccession": study_accession,
                "studyTitle": studies[study_accession]["study_title"],
                "sourceArchive": source,
                "sampleUrl": (
                    f"https://www.ncbi.nlm.nih.gov/biosample/{sample_accession}"
                    if source == "NCBI SRA"
                    else f"https://www.ebi.ac.uk/ena/browser/view/{sample_accession}"
                ),
                "scientificName": first.get("scientific_name") or "",
                "latitude": latitude,
                "longitude": longitude,
                "coordinateNote": coordinate_note,
                "collectionDate": first.get("collection_date") or "",
                "country": first.get("country") or "",
                "location": first.get("location") or "",
                "readTypes": types,
                "strategies": strategies,
                "instrumentModels": instruments,
                "runAccessions": run_accessions,
                "readCount": read_count,
                "baseCount": base_count,
            }
        )

    mapped = [sample for sample in samples if sample["latitude"] is not None]
    sites = {
        (sample["latitude"], sample["longitude"]) for sample in mapped
    }
    document = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "source": {
            "name": "European Nucleotide Archive (mirrored in NCBI SRA)",
            "organization": "Christian Parisod Lab and collaborators",
            "api": f"{ENA_API}; {NCBI_API}",
            "studyAccessions": STUDIES + NCBI_STUDIES,
        },
        "stats": {
            "runRecords": len(runs),
            "samples": len(samples),
            "mappedSamples": len(mapped),
            "unmappedSamples": len(samples) - len(mapped),
            "coordinateSites": len(sites),
        },
        "studies": [
            studies[accession]
            for accession in STUDIES + NCBI_STUDIES
            if accession in studies
        ],
        "samples": samples,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(document["stats"], indent=2))
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
