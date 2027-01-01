# Large folder checks and evidence

[Set up a folder or continue a scan](FILES.md) · [Review scheduled checks](AUTOMATION.md#knowledge-refresh)

## What was tested

The measurements below used synthetic files in temporary directories on Linux. No employee documents, real profiles, synchronized drives or connected services were used. The results describe individual runs on this machine. They cannot predict a laptop's scan time.

### 1. Baseline and resource checks

Run `python scripts/measure_libraries.py` from a checkout with dependencies installed. The default uses 100 small text documents with the real isolated parser. The original collector took 3.69 seconds to build the index and 0.045 seconds to check it again. Its single-edit run took 0.082 seconds. The first implementation of automatic batches took 3.81, 0.043 and 0.072 seconds respectively.

A simulated low-space test checks that the scanner stops before opening a document and continues the same scan once space is available. The reserve leaves room for the system and a database journal. It cannot predict every SQLite write. The 512 MiB and ten CPU second parser controls are OS-specific. Windows Job Object operation needs native verification.

### 2. Larger inventories

Run `python scripts/measure_libraries.py --files 10000 --simulate-parser`. Repeat with `--managed`, then change the managed run to `--files 100000`. Both paths use real file creation, directory traversal, reads, hashing, SQLite, full-text indexing and verified search. A fixed text result replaces the document parser to isolate collection overhead. Measurements include every continuation, with 20 batches allowed per call. The final runs shared CPU with tests.

| Collector | Files | Initial | Unchanged | One edit | Directory listings per run | Database size |
|---|---:|---:|---:|---:|---:|---:|
| Original | 10,000 | 24.58 s | 24.16 s | 23.70 s | 1,071 | 25.0 MiB |
| Automatic batches | 10,000 | 5.39 s | 3.44 s | 3.62 s | 42 | 35.2 MiB |
| Automatic batches | 100,000 | 51.21 s | 36.39 s | 32.00 s | 402 | 354.9 MiB |

The larger test reached a verified index after eight calls per run. An unchanged scan reused all extracted text. Editing one file caused one extraction. Every run checked reference stability and searched the resulting index. The database grows to hold pending work and can retain free pages after promotion. Real documents, longer paths, journals and embeddings can require considerably more space. These tests do not establish capacity for a million files.

An inventory still checks the directory tree and hashes eligible files. A single very large directory must finish listing before that checkpoint commits. An interrupted final index transaction rolls back. The staged work can be reused until the verification deadline. File changes during a scan can require another metadata pass. The folder is never locked against outside edits.

### 3. OneDrive

Tests simulated cloud tags, incomplete ranges, offline and recall flags, account boundaries and provider failures. The [isolated Windows trial](FILES.md#isolated-onedrive-residency-trial-for-maintainers) permits only a named test location and a synthetic local control. [Manual availability checks](FILES.md#check-onedrive-availability-on-windows) report counts without opening documents. Routine checks continue to refuse registered OneDrive locations and cloud reparse points.

On 2027-01-01, a laptop trial using the separate PowerShell 2.0 script on Windows build 26200 with OneDrive 26.228.1122.0003 verified one pinned synthetic file and withheld one online-only file. After the first file became online-only, the collector refused both. Only the root exposed a cloud tag. Both sets of availability checks were stable during each pass. The script checked the local file through the Windows Cloud Files APIs. This observation predates the integrated checks. Transfer activity was unknown and access withdrawal was not tested.

Before enabling collection, repeat the integrated test on Windows with provider transfer monitoring and independent access withdrawal. Require zero document downloads, no text from the withdrawn reference, and successful verification after access is restored. A provider's local availability, silent downloads and revocation behaviour require observations on the intended Windows and client versions. An ordinary approved local copy is the supported route while that evidence is missing.

### 4. Document readers

Run `python scripts/measure_documents.py`. Python 3.9 and 3.13 on Linux both indexed and verified 256 MiB PowerPoint and PDF inputs and 128 MiB Word and Excel inputs. The Office packages contain minimal XML and large inert media. The PDF has one page of selectable text and whitespace padding. Each test uses the real separate parser and verifies the text through search. These examples measure input handling. They do not establish how much complex text, calculation or page content will fit.

A large XML member, a slide link to a media member, a parser timeout and files above each configured limit were tested separately. An unreadable document contributes no partial text. The text and CSV defaults stay at 8 MiB because larger plain data files readily exceed the separate one-million-character or 20,000-block output limits. Large spreadsheet XML and image-only PDFs can still be unsuitable. Check originals for skipped documents.

### 5. Guided use and recovery

From a disposable profile, add a test folder, review the suggested limits, save and decline the immediate scan. Check that the selection persists and no scan starts. Approve a check later. Test a single batch, reopen status, resume, edit one file, remove another and refresh. Verify the counts, old reference refusal, prior-index expiry, access denial, exclusion changes, limited storage, interruption during promotion and purge. Repeat with a 60-column plain terminal.

The automated versions use `python -m unittest tests.test_libraries tests.test_file_sources tests.test_onboarding tests.test_knowledge_status`. Separate tests cover the existing scheduled budget, the manual default and explicit `--pages` choices. The recovery view must keep filenames and extracted text private. These checks exercise scripted interactions. They do not establish usability with participants or screen reader compatibility.
