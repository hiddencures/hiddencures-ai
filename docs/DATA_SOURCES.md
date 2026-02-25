# Data Sources — OpenCures AI

A detailed guide to every open dataset and API used in the pipeline, including access instructions, data quality notes, and how each source is used in the system.

---

## Knowledge Graphs (Core Infrastructure)

### Hetionet
**URL:** https://het.io  
**Format:** JSON (nodes + edges), also available as Neo4j dump  
**Size:** ~47,000 nodes, ~2.2 million edges  
**License:** CC0 (public domain)  
**Access:** Direct download, no authentication required  

The single most important dataset in the pipeline. Hetionet integrates 29 biomedical databases into a single heterogeneous network with 11 node types and 24 edge types. Crucially, it already encodes the kinds of drug-gene-pathway-disease relationships we need for repurposing signal detection.

**Node types relevant to us:**
- `Compound` — drugs and small molecules (from DrugBank)
- `Disease` — diseases (from Disease Ontology)
- `Gene` — human genes (from Entrez Gene)
- `Biological Process` — GO biological processes
- `Pathway` — biological pathways (from Reactome, WikiPathways)
- `Pharmacologic Class` — drug classes (from DrugCentral)

**Edge types most useful for repurposing:**
- `Compound-binds-Gene` — drug targets a gene product
- `Compound-upregulates-Gene` / `Compound-downregulates-Gene`
- `Gene-participates-Pathway`
- `Pathway-participates-Disease` (via gene associations)
- `Compound-treats-Disease` (known indications — we *exclude* these)
- `Compound-palliates-Disease` (symptomatic treatment — also exclude)

**Download:**
```bash
wget https://github.com/hetio/hetionet/raw/main/hetnet/json/hetionet-v1.0.json.bz2
bunzip2 hetionet-v1.0.json.bz2
```

---

### PrimeKG (Harvard)
**URL:** https://zitniklab.hms.harvard.edu/projects/PrimeKG/  
**Format:** CSV  
**Size:** 129,375 nodes, 8 million edges  
**License:** CC BY 4.0  
**Access:** Direct download  

A more recent and larger knowledge graph specifically designed for precision medicine ML tasks. Includes drug-disease, drug-protein, protein-protein, and disease-phenotype relationships. Useful as a complementary or replacement graph for Hetionet, especially for its richer disease-phenotype coverage.

**Best used for:** Supplementing Hetionet signal detection; cross-validating paths found in Hetionet.

---

## Drug & Molecular Databases

### DrugBank Open Data
**URL:** https://go.drugbank.com/releases/latest  
**Format:** XML, CSV  
**License:** Creative Commons Attribution-NonCommercial 4.0 (free for non-commercial)  
**Access:** Free registration required  

The most comprehensive drug information database. Contains drug targets, mechanisms of action, drug class, pharmacokinetics, known interactions, and approved indications.

**Fields we use:**
- Drug targets (proteins/genes)
- Mechanism of action text (fed to LLM)
- Drug class and pharmacologic category
- Approved indications (for filtering already-indicated pairs)
- Drug SMILES / InChI (for molecular similarity, future use)

**Integration note:** DrugBank IDs map to Hetionet Compound nodes, making cross-referencing straightforward.

---

### ChEMBL
**URL:** https://www.ebi.ac.uk/chembl/  
**Format:** REST API, bulk download (PostgreSQL dump)  
**License:** CC BY-SA 3.0  
**Access:** No authentication required for API  

Bioactivity database from EMBL-EBI with assay data for millions of compounds. Particularly useful for finding *quantitative* binding affinity data between drugs and protein targets.

**API endpoint we use:**
```
GET https://www.ebi.ac.uk/chembl/api/data/activity?molecule_chembl_id={id}&format=json
```

**Best used for:** Validating that a drug-target relationship is genuinely strong (IC50, Ki values) versus merely associative.

---

### PubChem
**URL:** https://pubchem.ncbi.nlm.nih.gov/  
**Format:** REST API  
**License:** Public domain (NIH)  
**Access:** No authentication required  

NIH's open chemistry database. Over 100 million compounds with biological assay data. Good for cross-referencing compound identifiers and finding bioassay data.

**Primary use:** Identifier resolution (mapping drug names to standard IDs across databases).

---

## Clinical & Real-World Evidence

### PubMed / NCBI Entrez
**URL:** https://pubmed.ncbi.nlm.nih.gov/  
**Format:** REST API (E-utilities)  
**License:** Public domain  
**Access:** No key required for low volume; NCBI API key recommended for >3 req/sec  

35+ million biomedical citations. For each candidate drug-disease pair, we search for papers co-mentioning both and retrieve abstracts for LLM summarization.

**Key API calls:**
```python
# Search for papers
esearch: https://edata.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi
         ?db=pubmed&term={drug}+AND+{disease}&retmode=json

# Fetch abstracts
efetch:  https://edata.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi
         ?db=pubmed&id={pmids}&rettype=abstract&retmode=xml
```

**PubMed Central Open Access Subset:** For papers with full text available under open access terms, we can retrieve complete articles rather than just abstracts. ~4 million papers available. Accessed via the same E-utilities API with `pmc` as the database.

**Biopython integration:**
```python
from Bio import Entrez
Entrez.email = "your@email.com"
handle = Entrez.esearch(db="pubmed", term=f"{drug} AND {disease}")
```

---

### ClinicalTrials.gov
**URL:** https://clinicaltrials.gov/api/v2/  
**Format:** REST API (v2, JSON)  
**License:** Public domain (US federal government)  
**Access:** No authentication required  

All registered clinical trials globally. This is one of the most valuable sources because *terminated trials* are gold — a trial that ran out of funding but showed early safety signals is a strong repurposing candidate.

**Key search:**
```python
GET https://clinicaltrials.gov/api/v2/studies
    ?query.intr={drug_name}
    &query.cond={disease_name}
    &fields=NCTId,BriefTitle,OverallStatus,StartDate,CompletionDate,
            WhyStopped,PrimaryOutcomeMeasure
    &format=json
```

**Status values we care about:**
- `TERMINATED` — stopped early (why? funding? safety? lack of enrollment?)
- `COMPLETED` — check results
- `WITHDRAWN` — never started (why?)
- `RECRUITING` — someone is already on this

**Interpretation note:** A terminated trial for non-safety reasons (funding, enrollment) on our candidate pair is a positive signal, not a negative one.

---

### OpenFDA
**URL:** https://open.fda.gov/apis/  
**Format:** REST API (JSON)  
**License:** Public domain  
**Access:** No authentication required (rate limited); API key available free  

FDA's public data platform. We use two endpoints:

**Drug Labels (`/drug/label`):** Structured drug labeling information including mechanism of action, pharmacodynamics, clinical pharmacology. The mechanism of action text is fed directly to the LLM for reasoning.

**FAERS (`/drug/event`):** FDA Adverse Event Reporting System. This is the counterintuitive source — we're looking for *unexpected improvements* in unrelated conditions, which occasionally surface in adverse event reports. Requires careful statistical analysis to separate signal from noise.

```python
# Get drug label / mechanism
GET https://api.fda.gov/drug/label.json
    ?search=openfda.brand_name:"{drug_name}"&limit=1

# Get adverse event reports
GET https://api.fda.gov/drug/event.json
    ?search=patient.drug.medicinalproduct:"{drug_name}"&limit=100
```

---

## Biological Pathway & Gene Databases

### Reactome
**URL:** https://reactome.org/  
**Format:** REST API, bulk download  
**License:** CC0  
**Access:** No authentication required  

Open-source biological pathway database. Maps genes/proteins to biological pathways and processes. Used to understand *what* a drug's target gene does in the context of broader cellular machinery.

**API:**
```
GET https://reactome.org/ContentService/data/pathways/low/diagram/entity/{uniprot_id}
```

---

### UniProt
**URL:** https://www.uniprot.org/  
**Format:** REST API  
**License:** CC BY 4.0  
**Access:** No authentication required  

Comprehensive protein sequence and function database. Used to look up what a gene product (protein) does when a drug's target gene appears in our graph paths.

```
GET https://rest.uniprot.org/uniprotkb/{accession}.json
```

---

### DisGeNET
**URL:** https://www.disgenet.org/  
**Format:** REST API, bulk download  
**License:** Free for academic use  
**Access:** Free registration for API key  

Gene-disease association database aggregated from multiple sources including GWAS, animal models, and literature. Useful for identifying which genes are implicated in the target disease and cross-referencing with drug targets.

---

## Population Health Data (Future / Advanced)

These datasets require more setup but unlock the most powerful signal type — real-world patient data showing unexpected outcomes.

### UK Biobank
**URL:** https://www.ukbiobank.ac.uk/  
**Access:** Application required (institutional affiliation needed)  
**Size:** 500,000 participants, genetic + health + lifestyle data  

World-leading population health database. Enables analysis like "patients taking Drug X for Condition A — what's their rate of Condition B versus matched controls?" This is how aspirin's cardiac benefit was discovered in population data.

**Access path:** Apply through the UK Biobank Access Management System. Requires institutional affiliation. A registered nonprofit research entity qualifies.

---

### NIH All of Us
**URL:** https://allofus.nih.gov/  
**Access:** Researcher Workbench registration  
**Size:** 1M+ participants (growing), diverse US population  

NIH's precision medicine cohort study. Similar population-level analysis capability to UK Biobank, with stronger US representation and racial/ethnic diversity.

---

### MIMIC-IV
**URL:** https://physionet.org/content/mimiciv/  
**Access:** CITI training + data use agreement  
**Size:** ~300,000 ICU admissions, Beth Israel Deaconess Medical Center  

De-identified ICU patient records. Excellent for finding unexpected drug response patterns in critically ill patients.

---

## Data Integration Map

How data sources connect in the pipeline:

```
Hetionet ──────────┐
PrimeKG ───────────┤
                   ▼
              [Signal Detection]
              (candidate pairs)
                   │
         ┌─────────┼──────────┐
         ▼         ▼          ▼
      PubMed   ClinTrials   OpenFDA
      ChEMBL   DrugBank     FAERS
         │         │          │
         └─────────┼──────────┘
                   ▼
            [Evidence Bundle]
                   │
                   ▼
            [Reasoning Agent]
            (Claude API)
                   │
                   ▼
          [Hypothesis + Score]
```

---

## Identifier Mapping

Different databases use different identifiers for the same drugs and diseases. Managing this is non-trivial. Key mappings we maintain:

| Entity | Hetionet ID | Other IDs |
|--------|-------------|-----------|
| Drugs | DrugBank ID (DB00001) | ChEMBL ID, PubChem CID, RxNorm |
| Diseases | Disease Ontology ID (DOID:1234) | MeSH, OMIM, ICD-10 |
| Genes | Entrez Gene ID | UniProt, Ensembl, HGNC |

We maintain a local identifier mapping table and use the Bioregistry (https://bioregistry.io/) as a reference for standardization.

---

## Data Freshness and Updates

| Source | Update Frequency | Our Update Strategy |
|--------|-----------------|---------------------|
| Hetionet | Infrequent (major versions) | Re-download on new version |
| DrugBank | Quarterly | Quarterly refresh |
| PubMed | Daily (new papers) | API queries at runtime |
| ClinicalTrials.gov | Continuous | API queries at runtime |
| OpenFDA | Monthly | API queries at runtime |
| ChEMBL | Periodic releases | Re-download on new release |

Static databases (Hetionet, DrugBank, ChEMBL) are downloaded and stored locally. Dynamic databases (PubMed, ClinicalTrials, FDA) are queried via API at pipeline runtime to ensure fresh results.
