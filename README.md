# CodeProof

Checks source code for reuse, explains which functions match, and records a project's
digest and time on Ethereum using the developer's own MetaMask wallet.

Team Eclipse. Based on Jin and Ling, "A Blockchain-Based Copyright Management Scheme for
Open-Source Software and Hardware Designs", *Tsinghua Science and Technology* 30(3),
2025 (published online July 2024).

## Features

- **Five languages.** Python through its own AST; Java, JavaScript, C and C++ through
  tree-sitter.
- **Three levels of match per function.** Identical, renamed copy, and partly edited.
  Partial matches use winnowing, the algorithm behind MOSS.
- **Explainable report.** The share of code matched, Jaccard similarity, each matching
  function side by side, and whether the matched project's record checks out on chain.
- **Front-running-proof registration.** A two-step commit-reveal registration, so nobody
  who sees your pending transaction can register your code first.
- **Ownership transfer.** The original registrant and date stay on record.
- **Public verification and certificates.** Anyone can check a project or digest without
  an account. Each registration has a printable certificate with a QR code.
- **Single-file proofs.** The owner can download a proof for one file. Anyone can then
  check, on the Verify page, that the file belongs to the registered project, without
  seeing the project's other files. The proof is the file's path up the Merkle tree.
- **GitHub import.** Paste a public repository link instead of uploading a ZIP.
- **Login protection.** Five wrong passwords lock that login for 10 minutes.
- **On-chain explorer.** A public page listing every registered project, read live from
  the contract's event log, with current owner, date and block.
- **PDF reports.** Any similarity report downloads as a clean, printable PDF.
- **Live statistics.** The home page counts checks run, projects registered and copies caught.
- **Private by design.** Source code is never stored. The database keeps fingerprints
  and each file's hash, and only the digest and project name go on chain.

## Setup (once)

You need Python 3.14, Node.js and the MetaMask browser extension. The virtual environment
sits outside this folder because OneDrive would otherwise try to sync thousands of files.

```bash
python -m venv %USERPROFILE%\.venvs\codeproof
%USERPROFILE%\.venvs\codeproof\Scripts\python -m pip install -r requirements.txt
```

The optional AI check needs about 1 GB more for its libraries and model:

```bash
%USERPROFILE%\.venvs\codeproof\Scripts\python -m pip install -r requirements-ai.txt
```

To put CodeProof on the internet with the contract on Sepolia, follow
[DEPLOY.md](DEPLOY.md). The steps below run everything on your own computer.

## Run it

1. Start the blockchain in its own Command Prompt and leave it open. It prints test
   accounts and their private keys.

   ```bash
   scripts\start-chain.cmd
   ```

2. In a second Command Prompt, deploy the contract. Do this the first time, after
   deleting `instance\chain`, and after the contract changes. (This version changed it.)

   ```bash
   %USERPROFILE%\.venvs\codeproof\Scripts\python -m codeproof.deploy
   ```

3. Start the website, then open http://127.0.0.1:5000

   ```bash
   %USERPROFILE%\.venvs\codeproof\Scripts\python -m flask --app codeproof run
   ```

4. In MetaMask, choose **Import account** and paste a private key that Ganache printed.
   The **Register with MetaMask** button adds the local network for you.

**These Ganache keys are public test keys. Never send real funds to them, and never use
them on a real network.**

To try it, register `samples\original` (or `samples\java-original`, `samples\js-original`).
Then, with a second account, upload `samples\renamed`, `samples\modified` and
`samples\unrelated` (or the Java and JavaScript `-renamed` versions).

## How it works

| Step | What happens | Code |
|---|---|---|
| Upload | Reads source files or a ZIP in memory, with size limits | `codeproof/project.py` |
| Extract | Splits code into functions, methods and top-level code | `analyzer.py` (Python), `languages.py` (others) |
| Fingerprint | Exact, structural and winnowed fingerprints per function; a Merkle root per project | `fingerprints.py`, `project.py` |
| Compare | One-to-one function matching, and Jaccard similarity for whole projects | `similarity.py` |
| Commit | MetaMask sends a sealed hash of digest, wallet and a random salt | `chain.py`, `static/register.js` |
| Reveal | A later block reveals the digest; the contract dates it from the commitment | `contracts/CodeProofRegistry.sol` |
| Verify | Anyone can look up a project, digest or certificate; the answer comes from the contract | `web.py` |

### Why commit-reveal

A one-step `register(digest)` shows the digest in the public mempool before it's mined. A
copier can resend it with a higher fee and be mined first: a front-running attack
(Eskandari, Moosavi and Clark, "SoK: Transparent Dishonesty", FC 2019). With commit-reveal:

1. The commitment is `keccak256(digest, wallet, salt)`. It reveals nothing, and it names
   the wallet, so copying it is useless.
2. The reveal must come in a later block. A copier who sees the digest then can only
   commit after the honest commitment, and **the earlier commitment always wins**, even if
   the copier's reveal is mined first.

### Reading a report

- **Identical**: same code, ignoring formatting and comments.
- **Renamed copy**: same structure with different names, literals, docstrings, type hints,
  or optional braces.
- **Partly edited**: at least 30% of winnowed fingerprints are shared.
- **AI: very similar**: CodeBERT cosine of at least 0.997 (see below).
- **"% of your code matches"** is the headline figure. It stays high when a small project
  is copied into a big one.
- **Jaccard similarity** compares the two whole projects, as in the paper.

## Evaluation

Reproduce these with `python scripts/evaluate.py`, `python scripts/calibrate.py` and
`python scripts/compare_models.py`.

### Detection on the samples

| Compared with the original | Jaccard | Code matched | Match types |
|---|---|---|---|
| Identical (Python) | 100% | 100% | Identical |
| Everything renamed (Python) | 100% | 100% | Renamed copy |
| Renamed and partly edited (Python) | 45% | 62% | Partly edited |
| Unrelated (Python) | 0% | 0% | None |
| Renamed, braces and comments changed (Java) | 100% | 100% | Renamed, partly edited |
| Renamed, braces and comments changed (JavaScript) | 100% | 100% | Renamed, partly edited |
| JavaScript compared with Java | 0% | 0% | None (languages never cross-match) |

### False matches

1,314 functions from 30 standard-library modules gave 815,533 unrelated pairs across
files. With winnowing (k = 10 tokens, window 4, so any shared run of 13+ tokens is always
caught), 16 pairs (0.002%) reach the 30% threshold. Thresholds were set for Python and
reused for the other languages without separate calibration.

### AI models for rewritten code

The benchmark (`scripts/benchmark_data.py`) has 40 hand-written rewrite pairs (same
behaviour, different code), 15 lookalike pairs (similar code, different behaviour) and
about 20,000 unrelated pairs. For each model, the threshold is set so only 0.1% of
unrelated pairs pass. The best setup is chosen on half the rewrites and reported on the
other half.

| Model | Ranks a rewrite above a wrong pair | Rewrites caught (unseen half) | Lookalikes wrongly flagged |
|---|---|---|---|
| CodeBERT, in use (mean) | 60% | 5% | 2 of 15 |
| GraphCodeBERT (CLS) | 91% | 5% | 3 of 15 |
| UniXcoder (CLS) | 96% | 5% | 2 of 15 |

UniXcoder ranks rewrites far better than CodeBERT. At a threshold strict enough to avoid
false accusations, though, every model catches only a small share of rewrites, so the AI
check stays an extra signal. Because the benchmark is small and hand-written, these
figures are a guide, not a definitive ranking.

## Limitations

- Function extraction replaces the paper's Code Property Graph, Girvan-Newman and
  Weisfeiler-Lehman pipeline, and Ganache replaces its PBFT consortium chain.
- Only registered projects are compared, so "no match" doesn't prove the code is original.
- The digest covers supported source files by path and content, so renaming a file
  changes it.
- Code that tree-sitter can't fully parse (often C macros) is compared only in part. The
  report lists these files.
- A blockchain record shows which wallet registered code and when. It doesn't prove
  authorship or legal ownership, and results need human review.
- Project names on chain are public and permanent.
- GitHub import works for public repositories only.
- The website is for local use: Flask's development server over plain HTTP. Put it
  behind HTTPS and a production web server before hosting it publicly.

## Tests

131 tests. The 19 contract tests, including the front-running scenarios, use a real
Ganache node and are skipped if none is running.

```bash
%USERPROFILE%\.venvs\codeproof\Scripts\python -m pytest tests
```

## References

- Jin, Ling. A Blockchain-Based Copyright Management Scheme for Open-Source Software and
  Hardware Designs. *Tsinghua Science and Technology* 30(3):1157-1173, 2025.
  doi:10.26599/TST.2023.9010112
- Schleimer, Wilkerson, Aiken. Winnowing: Local Algorithms for Document Fingerprinting.
  SIGMOD 2003.
- Maertens et al. Discovering and exploring cases of educational source code plagiarism
  with Dolos. *SoftwareX*, 2024. doi:10.1016/j.softx.2024.101755
- Eskandari, Moosavi, Clark. SoK: Transparent Dishonesty: front-running attacks on
  Blockchain. Financial Cryptography 2019. arXiv:1902.05164
- Guo et al. GraphCodeBERT: Pre-training Code Representations with Data Flow. ICLR 2021.
  arXiv:2009.08366
- Guo et al. UniXcoder: Unified Cross-Modal Pre-training for Code Representation.
  ACL 2022. arXiv:2203.03850
