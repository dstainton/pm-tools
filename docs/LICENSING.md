# Licence review for the product owner

[Guide index](README.md) · [Contributing](CONTRIBUTING.md)

**Decision pending.** The product owner describes pm-tools as free to use and intends open-source distribution.
The public repository and that intention do not by themselves grant an open-source licence.
This review supplies no licence, copyright declaration, or permission to redistribute.

## What the repository establishes

At [the 0.17.0 baseline](https://github.com/dstainton/pm-tools/commit/25d5926f9a64e4b689845036b57b78292c876f9d),
GitHub reported no licence. A review of tracked files, history, and package metadata found no licence text,
package licence identifier, rights notice establishing ownership, contributor agreement, or third-party notice bundle.
The North Star requires independence from the Sixern Software factory. Product attribution alone does not settle ownership.

The 231 commits reachable from that revision list Drew Stainton, Codex, and Cursor Agent as author names.
Co-author trailers also include variations of those names. Commit attribution alone cannot establish who holds rights.
Confirm contributor provenance, employment or assignment obligations, tool terms, and permission for any imported material.
Review the logo and trademarks separately. Decide explicitly whether and how branding and documentation may be reused.

The package declares Requests, PyYAML, defusedxml, pypdf, keyring, and wcwidth as separately resolved dependencies.
The package includes Python code, a settings template, and a PowerShell helper. The repository also contains
prompt snapshots, test fixtures, and measurement files. No vendored library tree or model weights were found.
Check provenance of those materials and review the exact versions, notices, and terms of dependencies, tools,
and models before bundling or redistributing them. A source checkout differs from a future packaged runtime.

## Options

All three permit use, commercial activity, modification, and redistribution under their respective conditions.

| Licence | When distributing copies or changes | Consequence for derivative products |
|---|---|---|
| [MIT](https://opensource.org/license/mit) | Preserve the copyright and permission notice in copies or substantial portions. | Proprietary derivatives allowed. Short terms, with no express patent grant. |
| [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) | Include the licence, identify modified files, preserve applicable notices, and reproduce relevant NOTICE material if present. | Proprietary derivatives allowed. Express contributor patent grant and patent termination provisions. No general trademark permission. |
| [GPL-3.0](https://www.gnu.org/licenses/gpl-3.0.en.html) | Retain notices and licence terms. When conveying covered modified works, mark changes, license under GPL terms, and supply corresponding source as required. | Distributed covered derivatives stay under the GPL. Private modification alone generally does not require publication. Choose version-only or later-version permission explicitly. |

**Recommendation for approval** · Apache-2.0 fits broad organizational and commercial adoption and provides an explicit patent framework.
MIT is simpler where minimal notice administration matters most. Choose GPL-3.0 if keeping distributed derivatives open is the priority.

Before adopting any choice, have the authorized owner confirm the rights holder, contribution rights, branding scope,
and exact legal terms. After approval, add the unmodified licence text and required notices, align package metadata
and public wording, and check the built distributions. No legal terms have been selected in M7.
