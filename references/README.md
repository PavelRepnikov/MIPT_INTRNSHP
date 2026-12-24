# Assignment bibliography

[Задание МФТИ](assignment.pdf) · [Обзор методов на русском](DISCOVERY_RU.md) · [Как проверить результаты](../docs/REPRODUCE.md)

The assignment and our own reports are included in Git. The papers below are third-party downloads. To restore all 21 external PDFs, including both benchmark papers, and their copies under `docs/`, run these commands from the project root after [installing the documentation tools](../docs/REPRODUCE.md).

```bash
bash references/download.sh --all
python3 scripts/sync_docs.py
```

For the autonomous DeepSeek pilot, see the [review of recent work and proposed experiment on cross-task learning (in Russian)](DISCOVERY_RU.md).

See the [literature review](REVIEW.md) for a comparison of the 11 papers, related studies and the resulting [research hypothesis](../PLAN.md).

Run `bash references/download.sh` from the project root with network access, curl and Poppler's pdfinfo. The script skips readable PDFs and reports failed downloads. Numbering follows page 2 of the assignment. Downloaded PDFs are ignored by Git.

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

For [ToolHang](../PLAN.md#why-toolhang), see Mandlekar et al., [What Matters in Learning from Offline Human Demonstrations for Robot Manipulation](https://arxiv.org/pdf/2108.03298), Section 3.1 and Appendix E. The [robosuite 1.5.2 implementation](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/environments/manipulation/tool_hang.py) defines the randomization and completion checks used in the plan. The local copy is named `benchmark-robomimic.pdf`.

## Papers used to design the matched memory experiment

[Experiment guide](../pilots/lessons/README.md) · [Research notes in Russian](DISCOVERY_RU.md) · [Pinned versions and SHA-256 digests](discovery-pdfs.txt)

Run `bash references/download.sh --discovery` to fetch the eight additional papers and verify these nine PDFs with `sha256sum` and `pdfinfo`. ASPIRE is also in the original list. Existing files are checked in place. To verify the local copies without a network request use `bash references/download.sh --check-discovery`. Run `python3 scripts/sync_docs.py` to copy downloaded papers into `docs/references/`. PDFs remain local to the checkout.

| Paper | Focus | Local copy |
|---|---|---|
| [Lessons, Not Gradients](https://arxiv.org/abs/2612.27860v1) | Conditional strategies and counterexamples | `discovery-lessons.pdf` |
| [From My Robot to Yours](https://arxiv.org/abs/2612.17072v2) | Transferring experience between robots | `discovery-opensauce.pdf` |
| [GigaEvo-Robotics](https://arxiv.org/abs/2612.02290v2) | Paired evaluations and skill reuse | `discovery-gigaevo-robotics.pdf` |
| [SCALPEL](https://arxiv.org/abs/2612.23648v1) | Repairing individual actions | `discovery-scalpel.pdf` |
| [ReSkill](https://arxiv.org/abs/2611.10510v2) | Selective improvement | `discovery-reskill.pdf` |
| [Grounded Recursive Self-Improvement of Robot Agents](https://arxiv.org/abs/2611.39595v2) | Testing the improvement procedure | `discovery-grounded.pdf` |
| [Recursive Self-Improvement in Embodied Agents](https://arxiv.org/abs/2612.06775v1) | Evidence for improvement across experiments | `discovery-self-improvement.pdf` |
| [What Stops Recursive Self-Improvement in Robotics?](https://arxiv.org/abs/2609.31760v1) | Failure patterns over 123 rounds | `discovery-skill-rounds.pdf` |
| [ASPIRE](https://arxiv.org/abs/2607.00272v2) | Extracting skills from investigations | `06-aspire.pdf` |
