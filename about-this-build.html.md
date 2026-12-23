# About this build

This documentation was built on **2026-12-23 14:57 UTC** from commit a98700c on branch main, for **nw 0.0.182** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | a98700c4ae2d21564adf5dd78f68c39fda50c087 |
| Branch              | main                                     |
| Tags at this commit | 0.0.182                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/nw           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/nw                                                                   |
| Run          | 51361454884                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 22af2c5ba7a0cfb1fc72918b5a5a6b610bde6ae3 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #26691b                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.182, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/nw && cd nw
git checkout a98700c4ae2d21564adf5dd78f68c39fda50c087
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
