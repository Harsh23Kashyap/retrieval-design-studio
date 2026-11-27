# Source coverage

Checked 28 November 2026. Reading is distinguished from code execution and reproduction.

| Source | Coverage | Use and boundary |
| --- | --- | --- |
| [Cosine, official PVLDB PDF](https://www.vldb.org/pvldb/vol15/p112-chatterjee.pdf) | All 15 pages, extracted text lines 1–2671 through references before the protocol freeze; Table 2 rendered and inspected. Vector pseudocode Algorithms 1–3 additionally inspected on rendered pages 117/119/120 during calibration, before held-out evaluation; no method changed. | Central technical source; DOI 10.14778/3485450.3485461. PDF SHA-256 `c4a8def566ecbd21a484e6e58a60a4fe038044b63347b8402806f5436551c5c6`. The paper's reference format says 2022 despite its 2021 online metadata. Its large-space Section 7.2 comparisons use the validated model, rather than physically running every cloud design. |
| [2025 keynote abstract](https://www.vldb.org/pvldb/vol18/p5537-stratos.pdf) | Entire one-page abstract | Archived lead, motivation only; not a full methods paper. |
| [Current faculty page](https://stratos.idreos.ai/) | Full page | Current Harvard affiliation and listed RAG/context-management direction. No application/SOP claim follows from this. |
| [Cosine public demo repository](https://github.com/cloud-demo-2021/cloud-demo-2021.github.io) | README/structure and worker.js opening/navigation excerpt; not the entire codebase | Paper directly links this demo in Section 5. Root license was absent in GitHub metadata; no upstream code is copied, executed or distributed. This study is not a full demo or engine reproduction. |
| [BEIR official repository](https://github.com/beir-cellar/beir) | Acquisition/evaluation examples, dataset table, license/disclaimer | Official SciFact download URL and expected MD5. No BEIR model results are asserted reproduced. |
| [BEIR SciFact card](https://huggingface.co/datasets/BeIR/scifact) | Full dataset description/split/download tables and metadata | 5,183 corpus records, 1,109 queries; HF metadata says CC BY-SA 4.0. |
| [SciFact owner repository](https://github.com/allenai/scifact) and [license](https://github.com/allenai/scifact/blob/master/LICENSE.md) | README dataset/evaluation sections, full license | Original claims/evidence: CC BY 4.0; abstracts: ODC-By 1.0; code: Apache 2.0. The original verification test split and BEIR retrieval test split are different conventions; this study evaluates the public BEIR retrieval qrels. |

The PDFs, extracted text, demo excerpts and raw SciFact release remain local and ignored by Git. Our code is independently written. Paper computational checks cover Amdahl limiting cases and constrained Pareto selection only, not Cosine's full I/O formulas, Rust engines, cloud deployment or cost accuracy.

Acquisition checksum and file hashes are recorded in `results/source-manifest.json`. Before scoring, exact normalized-text duplication was detected in two official train/test pairs; `AMENDMENTS.md` records the training-only exclusions and preserves the official test set. No retrieval quality or timing was used to make that correction.
