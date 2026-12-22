# About this build

This documentation was built on **2026-12-22 00:31 UTC** from commit de43854 on branch main, for **nw 0.0.177** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | de43854710b4253dfcd165d128ac0b1d987a9553 |
| Branch              | main                                     |
| Tags at this commit | 0.0.177                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/nw           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/nw                                                                   |
| Run          | 50935260527                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 27e26c9c0219edbc1d16cea909dc38a051fa7ae9 (in the history of the built commit) |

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

Latest release: 0.0.177, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/nw && cd nw
git checkout de43854710b4253dfcd165d128ac0b1d987a9553
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
