# CodeProof — Mini Project Report (VTU / MIT Mysore Format)

> **To generate the styled `.docx` file (with Cover Page, Certificate, Acknowledgement, Tables, Source Code, and generated Figure 5.2.1–5.2.3 diagrams):**
> ```powershell
> cd "C:\Users\sinch\OneDrive\Desktop\sinchu\CodeProof"
> & "$env:USERPROFILE\.venvs\codeproof\Scripts\python.exe" -m pip install python-docx pillow
> & "$env:USERPROFILE\.venvs\codeproof\Scripts\python.exe" scripts\build_report_docx.py
> ```
> Output file: `docs\CodeProof_Mini_Project_Report.docx`

---

**VISVESVARAYA TECHNOLOGICAL UNIVERSITY**  
**JNANA SANGAMA, BELAGAVI-590018**

*(Insert VTU Logo)*

### A Mini Project Report On
## “CODEPROOF”

Submitted in partial fulfilment for the award of Degree of Bachelor of Engineering in  
**Department of CSE-IoT & CyberSecurity including Blockchain Technology**

**Submitted by**  
Mohan Shetty (`4MH24IC025`)  
Sanidhya S (`4MH24IC039`)  
Sinchana D (`4MH24IC045`)

**Under the guidance of**  
**Prof. Thejaswini N**  
Assistant Professor  
Department of CSE-IC, MITM

*(Insert NBA / MIT Mysore / NAAC Logos)*

**DEPARTMENT OF CSE-IoT & CYBERSECURITY INCLUDING BLOCKCHAIN TECHNOLOGY**  
**MAHARAJA INSTITUTE OF TECHNOLOGY MYSORE**  
An Autonomous Institute, Affiliated to VTU, Belagavi  
BELAWADI, SRIRANGAPATNA TALUK, MANDYA-571477

---

## CERTIFICATE

Certify that the Project entitled **“CODEPROOF: BLOCKCHAIN-BASED CODE ORIGINALITY & COPYRIGHT MANAGEMENT SYSTEM”** has been successfully carried out by **Mohan Shetty**, **Sanidhya S**, **Sinchana D** bearing USNs **(4MH24IC025)**, **(4MH24IC039)**, **(4MH24IC045)**, bonafide students of Maharaja Institute of Technology Mysore in partial fulfilment of the requirements for the Degree of Bachelor of Engineering in **CSE-IoT & CyberSecurity including Blockchain Technology** of Visvesvaraya Technological University, Belagavi during the academic year **2026-2027**. It is certified that all corrections/suggestions indicated for the Internal Assessment have been incorporated in the report deposited in the department library. The project report has been approved as it satisfies the academic requirements with respect to the project work prescribed for Bachelor of Engineering Degree.

- **Signature of the HOD:** Dr. Bharath K, Professor & Head, Dept. of CSE-IC
- **Signature of the Guide:** Prof. Thejaswini N, Assistant Professor, Dept. of CSE-IC

---

## ACKNOWLEDGEMENT

We sincerely owe our gratitude to all the persons who helped and guided us in completing this mini project work.

We are thankful to **Dr. Murali S**, Principal, Maharaja Institute of Technology Mysore, for having supported us in our academic endeavors.

We are extremely thankful to **Dr. Bharath K**, Professor and Head, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for his valuable support and timely inquiries into the progress of the work.

We are greatly indebted to our guide **Prof. Thejaswini N**, Assistant Professor, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for the consistent co-operation and support.

We are obliged to all teaching and non-teaching staff members, Department of CSE-IoT & CyberSecurity including Blockchain Technology, for the valuable information provided by them in their respective fields. We are grateful for their co-operation during the period of our mini project.

Mohan Shetty (`4MH24IC025`)  
Sanidhya S (`4MH24IC039`)  
Sinchana D (`4MH24IC045`)

---

## ABSTRACT

Open-source software and collaborative repositories face growing risks of unauthorized code reuse, plagiarism, and false authorship claims. Traditional code similarity detectors operate centrally without providing tamper-proof timestamped proof of ownership, while naive single-step blockchain registrations expose project digests in the public mempool and are vulnerable to front-running attacks.

This project presents **CodeProof**, a blockchain-based source-code originality checking and copyright management system inspired by Jin and Ling (2025). CodeProof combines multi-language structural code analysis with a front-running-proof commit-reveal smart contract on Ethereum. Source files are parsed in memory using Python's built-in AST and `tree-sitter` grammars for Java, JavaScript, C, and C++, and fingerprinted at three levels: exact SHA-256 hash, structural hash (detecting renamed variables and functions), and MOSS-style winnowing over k-gram shingles (`k = 10`, `window = 4`) to detect partially edited code, optionally augmented with CodeBERT embeddings.

Source code is never stored on the server or on chain. Only fingerprints, per-file hashes, and a SHA-256 Merkle root digest are retained, enabling single-file Merkle inclusion proofs without revealing other project files. Authorship registration uses a two-step commit-reveal contract (`CodeProofRegistry.sol`) signed directly by the developer's MetaMask wallet. Evaluated across 815,533 unrelated standard-library function pairs (0.002% false matches), sample multi-language rewrites (100% detection on identical and renamed copies), and 131 automated tests, CodeProof is deployed live on Render and Ethereum Sepolia.

---

## Algorithms Used & Their Purpose

| Algorithm / Primitive | Module | Purpose in CodeProof |
|---|---|---|
| **Python AST Traversal (`ast.parse`)** | `codeproof/analyzer.py` | Extracts Python functions/methods/scripts while ignoring comments, formatting, docstrings, and type hints. |
| **Tree-sitter Grammar Parsing** | `codeproof/languages.py` | Parses Java, JavaScript, C, and C++ iteratively into uniform syntax token streams. |
| **Alpha-Renaming Normalization** | `analyzer.py`, `languages.py` | Indexes identifiers by first appearance (`ID0`, `ID1`, …) and masks literals (`CONST:type`) to catch renamed copies. |
| **SHA-256 Exact & Structural Hashing** | `fingerprints.py`, `project.py` | Produces `exact_hash`, `structural_hash`, normalized file `content_hash`, and project Merkle root. |
| **MOSS Winnowing + BLAKE2b (`k=10, w=4`)** | `codeproof/fingerprints.py` | Picks rightmost minimum hash per 4-shingle window; guarantees catching any >=13-token shared run (`0.002%` FPR). |
| **Jaccard Similarity & Greedy 1-to-1 Match** | `codeproof/similarity.py` | Scores partial edits (`>= 0.30`) and computes project Jaccard & containment scores. |
| **SHA-256 Merkle Tree & Inclusion Proofs** | `project.py`, `web.py` | Proves single-file membership (`0x00` leaves, `0x01` nodes) without exposing other files. |
| **CodeBERT / GraphCodeBERT / UniXcoder Cosine** | `codeproof/ai.py` | Optional semantic similarity layer (`AI_THRESHOLD = 0.997`) for heavily rewritten functions. |
| **Keccak-256 Commit-Reveal Smart Contract** | `CodeProofRegistry.sol` | Seals `keccak256(abi.encode(digest, msg.sender, salt))` before revealing in a later block to stop front-running. |
| **Adaptive Event-Log Chunking (Phase 3)** | `codeproof/chain.py` | Scans `ProjectRegistered` logs in descending 5,000-block chunks so `/explorer` & `/ownership` stay live across weeks of Sepolia blocks. |
| **Security & Auth Controls** | `codeproof/web.py` | Password hashing, constant-time HMAC CSRF checks, 5-try/10-min `LoginLimiter`, strict CSP, and QR generation (`segno`). |

---

## Phase 3 Plan & Working Demo Items
1. **Adaptive Sepolia Log Chunking (Implemented in `codeproof/chain.py`):** `_fetch_registered_events()` handles RPC `eth_getLogs` block-span caps cleanly for next Thursday's live demo.
2. **3D AI Cybersecurity Dashboard UI (Implemented in `templates/`, `style.css`, `effects.js`):** Interactive 3D sphere hero, Tree-sitter AST explorer, Commit-Reveal timeline, Ownership Transfer graph, and 3D AI model comparison.
3. **Final Rollout & Verification:** Run `pytest tests`, regenerate `docs/CodeProof_Mini_Project_Report.docx`, push to GitHub, deploy on Render, test a real Sepolia registration + transfer + Merkle proof, and paste live screenshots into Chapter 6 of the `.docx`.

---

## Full Chapters Included in `scripts/build_report_docx.py`
- **Chapter 1: Introduction** (1.1 Overview, 1.2 Problem Statement, 1.3 Existing System, 1.4 Proposed System)
- **Chapter 2: Literature Survey** (2.1 Review of Literature Survey, 2.2 Summary)
- **Chapter 3: System Analysis** (3.1 Introduction, 3.2 Study of Feasibility)
- **Chapter 4: Software Requirement Specification** (4.1 Purpose and Scope, 4.2 Overall Description, 4.3 Functional Requirements, 4.4 Non-Functional Requirements, 4.5 System Requirements)
- **Chapter 5: System Design** (5.1 Introduction, 5.2 System Architecture + Figures 5.2.1–5.2.3, 5.3 Methodology, 5.4 Algorithm, 5.5 Source Code)
- **Chapter 6: Results** (Evaluation Table, Calibration Metrics, Screenshot Placeholders)
- **Conclusion and Future Enhancement**
- **Bibliography**
