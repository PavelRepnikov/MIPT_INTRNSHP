# Assignment bibliography

For the autonomous DeepSeek pilot, see the [review of recent work and proposed experiment on cross-task learning (in Russian)](DISCOVERY_RU.md).

See the [literature review](REVIEW.md) for a comparison of the 11 papers, related studies and the resulting [research hypothesis](../PLAN.md).

Run `bash references/download.sh` from the project root with network access, curl and Poppler's pdfinfo. The script skips readable PDFs and reports failed downloads. Numbering follows page 2. PDFs are ignored by Git.

| File | Paper | PDF |
|---|---|---|
| 01-rax.pdf | Scaling Online Exploration for Robot Agents (RAX) | https://arxiv.org/pdf/2610.22496 |
| 02-gigaevo.pdf | GigaEvo | https://arxiv.org/pdf/2511.17592 |
| 03-shinkaevolve.pdf | ShinkaEvolve | https://arxiv.org/pdf/2509.19349 |
| 04-code-as-policies.pdf | Code as Policies | https://arxiv.org/pdf/2209.07753 |
| 05-rapid.pdf | RAPID | https://arxiv.org/pdf/2609.30249 |
| 06-aspire.pdf | ASPIRE | https://arxiv.org/pdf/2607.00272 |
| 07-eureka.pdf | Eureka | https://arxiv.org/pdf/2310.12931 |
| 08-alphaevolve.pdf | AlphaEvolve | https://arxiv.org/pdf/2506.13131 |
| 09-funsearch.pdf | [FunSearch](https://doi.org/10.1038/s41586-023-06924-6) | https://storage.googleapis.com/deepmind-media/DeepMind.com/Blog/funsearch-making-new-discoveries-in-mathematical-sciences-using-large-language-models/Mathematical-discoveries-from-program-search-with-large-language-models.pdf |
| 10-maniskill3.pdf | ManiSkill3 | https://arxiv.org/pdf/2410.00425 |
| 11-voyager.pdf | Voyager | https://arxiv.org/pdf/2305.16291 |

The two additional web resources in the brief are the [ManiSkill documentation](https://maniskill.readthedocs.io/) and [ICML 2025 Overleaf template](https://www.overleaf.com/latex/templates/icml2025-template/dhxrkcgkvnkt).

## Additional benchmark sources

For [Three Piece Assembly D2](../benchmarks/ASSEMBLY.md), see Mandlekar et al., [MimicGen, Table I.1](https://proceedings.mlr.press/v229/mandlekar23a/mandlekar23a.pdf#page=26). The [pinned code](https://github.com/NVlabs/mimicgen/blob/c0fbff22ba40060f05a917a80817f3f5c20731e7/mimicgen/envs/robosuite/three_piece_assembly.py) specifies the D2 placement ranges and completion predicates. The additional paper is saved locally as `benchmark-mimicgen.pdf`.

For [ToolHang](../PLAN.md#why-toolhang), see Mandlekar et al., [What Matters in Learning from Offline Human Demonstrations for Robot Manipulation](https://arxiv.org/pdf/2108.03298), §3.1 and Appendix E. The [robosuite 1.5.2 implementation](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/environments/manipulation/tool_hang.py) defines the randomization and completion checks used in the plan. This paper is separate from the eleven assignment references.
