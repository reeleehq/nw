# About this build

This documentation was built on **2026-12-23 06:45 UTC** from commit e3202f1 on branch main, for **nw 0.0.178** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | e3202f142114890a551ba4eb7e5bf2c92e4ed469 |
| Branch              | main                                     |
| Tags at this commit | 0.0.178                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/nw           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/nw                                                                   |
| Run          | 51268358426                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 384a3943f48f60834dcaf054e2d1e2c4f83a7950 (in the history of the built commit) |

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

Latest release: 0.0.178, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/nw && cd nw
git checkout e3202f142114890a551ba4eb7e5bf2c92e4ed469
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
