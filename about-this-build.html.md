# About this build

This documentation was built on **2026-12-23 12:23 UTC** from commit 85a9013 on branch main, for **nw 0.0.180** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 85a9013e05b653e08c6208379d261d6243de852d |
| Branch              | main                                     |
| Tags at this commit | 0.0.180                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/nw           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/nw                                                                   |
| Run          | 51330808947                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 4db357dcf9a1330631d1969431ec32134374566b (in the history of the built commit) |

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

Latest release: 0.0.180, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/nw && cd nw
git checkout 85a9013e05b653e08c6208379d261d6243de852d
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
