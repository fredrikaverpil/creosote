# Changelog

## [6.0.0](https://github.com/fredrikaverpil/creosote/compare/v5.3.1...v6.0.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* `--format porcelain` prints warnings and errors to stderr, which used to stay empty unless the configuration was invalid. Stdout is unchanged. Scripts that merge the two (`2>&1`) should read stdout alone.
* `--section` accepts only the supported dependency sections. Other tables below `project`, `tool.pdm`, `tool.poetry`, `dependency-groups` or `packages`, such as `tool.poetry` itself, exit with code 2.
* is_dict_of_objects moves from creosote.parsers to creosote.guards; IPYTHON_LINE, as_list, read_notebook_cells, is_cell_magic and cell_as_python move from creosote.parsers to creosote.notebooks.
* get_module_info_from_python_file, get_module_names_from_code and get_modules_from_django_settings are renamed to parse_file, parse_code and parse_django_settings.
* --exclude-dep and --use-feature replace the exclude-deps and features lists in [tool.creosote] instead of adding to them. To keep the configured values, repeat them on the command line.
* invalid values in [tool.creosote] (an unknown format or feature, a string instead of a list or a bool, a non-string path), a [tool] or [tool.creosote] that is not a table, and invalid TOML in pyproject.toml now exit with code 2. Before, they were accepted, misread or raised a traceback.
* a missing --deps-file now exits 2 instead of 1. An unsupported deps file or section, or a missing --path, exits 2 with an error message instead of a traceback. A missing --venv or --django-settings file exits 2 instead of logging a warning and scanning anyway.
* `--include-deferred` and the `include-deferred` key in `[tool.creosote]` are removed; imports anywhere in a file are always scanned. Passing the flag fails with "unrecognized arguments", and the key with "unrecognized keys in [tool.creosote]", both with exit code 2. Remove them. `get_module_info_from_python_file` and `get_module_names_from_code` no longer take `include_deferred`.
* `--exclude-deps`, `--paths` and `--sections` now fail with argparse's "unrecognized arguments" and exit code 2, instead of the migration message and exit code 1. Use `--exclude-dep`, `--path` and `--section`, once per value.
* Python 3.10 is no longer supported. The minimum required version is now Python 3.11.

### Features

* add --format json ([#493](https://github.com/fredrikaverpil/creosote/issues/493)) ([0db3881](https://github.com/fredrikaverpil/creosote/commit/0db388148c2a112dab1f21bd92c2d028888732f7))
* always scan every import and remove --include-deferred ([#461](https://github.com/fredrikaverpil/creosote/issues/461)) ([6754608](https://github.com/fredrikaverpil/creosote/commit/6754608ff7244084cba9b4c9a13bfbe0056436b1))
* drop Python 3.10, require 3.11+ and add 3.15 support ([#427](https://github.com/fredrikaverpil/creosote/issues/427)) ([ccbcd06](https://github.com/fredrikaverpil/creosote/commit/ccbcd063079718e106a8e9cc8fee51c4736a59c9))
* exit with code 2 on invalid [tool.creosote] values ([#474](https://github.com/fredrikaverpil/creosote/issues/474)) ([6acb3db](https://github.com/fredrikaverpil/creosote/commit/6acb3dba1cb06e80c6489c258c6c03b4b20499dd))
* exit with code 2 on invalid configuration ([#466](https://github.com/fredrikaverpil/creosote/issues/466)) ([d82addd](https://github.com/fredrikaverpil/creosote/commit/d82adddc8a98b59b4b2b9d31fcdd5ff5e4b8f416))
* let --exclude-dep and --use-feature replace config values ([#475](https://github.com/fredrikaverpil/creosote/issues/475)) ([537c328](https://github.com/fredrikaverpil/creosote/commit/537c3283d88506b61425b3077f5a8f8a9c695527))
* name the failing feature in a final error line ([#484](https://github.com/fredrikaverpil/creosote/issues/484)) ([b21af79](https://github.com/fredrikaverpil/creosote/commit/b21af79f47faf018c45834318c742de327d19807))
* read Poetry groups and follow their include-groups ([#513](https://github.com/fredrikaverpil/creosote/issues/513)) ([d72871e](https://github.com/fredrikaverpil/creosote/commit/d72871eee6b66fa1c3c369157c7f9d3f7c18c2d1))
* remove the v2 command-line argument migration message ([#462](https://github.com/fredrikaverpil/creosote/issues/462)) ([6e0e076](https://github.com/fredrikaverpil/creosote/commit/6e0e076cd27b50324de04b1b422001852edadf17))
* scan stub files (.pyi) for imports ([#498](https://github.com/fredrikaverpil/creosote/issues/498)) ([fb5f470](https://github.com/fredrikaverpil/creosote/commit/fb5f470733d9ccc46c439f5df15e812da8e02def))
* show warnings in the porcelain and json formats ([#522](https://github.com/fredrikaverpil/creosote/issues/522)) ([af2e018](https://github.com/fredrikaverpil/creosote/commit/af2e018ba4939ae940a61446edec53ad8835b415))
* skip uninstalled dependencies declared with a marker ([#472](https://github.com/fredrikaverpil/creosote/issues/472)) ([21d5dc0](https://github.com/fredrikaverpil/creosote/commit/21d5dc0b47bd90df17e78a71aeef979e12761407)), closes [#451](https://github.com/fredrikaverpil/creosote/issues/451)
* suggest a newer Python when code cannot be parsed ([#509](https://github.com/fredrikaverpil/creosote/issues/509)) ([2b79f15](https://github.com/fredrikaverpil/creosote/commit/2b79f15b8cca5dbcb63d520a8092a53d1c3d1d36))
* support uv's legacy dev-dependencies ([#520](https://github.com/fredrikaverpil/creosote/issues/520)) ([0b5c5c8](https://github.com/fredrikaverpil/creosote/commit/0b5c5c84f5c3af691bf2208a11646bfa6437fae1))


### Bug Fixes

* accept only sections that hold dependencies ([#519](https://github.com/fredrikaverpil/creosote/issues/519)) ([b5350a0](https://github.com/fredrikaverpil/creosote/commit/b5350a0f46d7825d778b0b9c30fbe8345a9fc624))
* credit no dependency for imports of the project's own modules ([#499](https://github.com/fredrikaverpil/creosote/issues/499)) ([defd60b](https://github.com/fredrikaverpil/creosote/commit/defd60bbf0061fce4267ab115c61f6ba5ee000b4))
* discover dist-info folders once and skip vendored ones ([#473](https://github.com/fredrikaverpil/creosote/issues/473)) ([275dc66](https://github.com/fredrikaverpil/creosote/commit/275dc6622988694933b76c54e4c7f7d298a4c5dd))
* do not scan an excluded dep skipped for its marker ([#511](https://github.com/fredrikaverpil/creosote/issues/511)) ([4b4569e](https://github.com/fredrikaverpil/creosote/commit/4b4569e9436db017941d910da49b8853de4972db))
* find dist-info folders when the venv is given as "." ([#469](https://github.com/fredrikaverpil/creosote/issues/469)) ([9f1d9e2](https://github.com/fredrikaverpil/creosote/commit/9f1d9e213384ee323d75973de46ab1b96787debb))
* find imports in notebooks with IPython syntax ([#496](https://github.com/fredrikaverpil/creosote/issues/496)) ([30bb3bf](https://github.com/fredrikaverpil/creosote/commit/30bb3bf4052710f472403485348e686049d2a581))
* follow include-group entries in dependency groups ([#506](https://github.com/fredrikaverpil/creosote/issues/506)) ([3e5a685](https://github.com/fredrikaverpil/creosote/commit/3e5a685165857f9f6a0e020822933dc0a052c1e2))
* ignore relative imports ([#477](https://github.com/fredrikaverpil/creosote/issues/477)) ([e3719d4](https://github.com/fredrikaverpil/creosote/commit/e3719d4a11171fe11065ac989b97f3a149cc8d5b))
* ignore stray stdlib names among a dependency's modules ([#500](https://github.com/fredrikaverpil/creosote/issues/500)) ([3594c93](https://github.com/fredrikaverpil/creosote/commit/3594c931adc4fb6eb52899c3ad519c2fa0cb79c3))
* ignore UTF-8 BOM in Python source and Django settings files ([#507](https://github.com/fredrikaverpil/creosote/issues/507)) ([8500e47](https://github.com/fredrikaverpil/creosote/commit/8500e4754019a108e70c8c0535ad8161cc857719))
* list Django modules in the same order on every run ([#516](https://github.com/fredrikaverpil/creosote/issues/516)) ([2956ed5](https://github.com/fredrikaverpil/creosote/commit/2956ed51acdc92ce9399f07371953cc817d67982))
* name modules in .pth sys.path dirs by their import name ([#502](https://github.com/fredrikaverpil/creosote/issues/502)) ([43ab55b](https://github.com/fredrikaverpil/creosote/commit/43ab55bbf9b7ed71066ee0d6fff8eeb8d1b8b4e7))
* read Django settings files that are not UTF-8 ([#523](https://github.com/fredrikaverpil/creosote/issues/523)) ([f4cae72](https://github.com/fredrikaverpil/creosote/commit/f4cae720668fd5c25bb6f079c42d4cb9b4ec9113))
* read top-level modules from RECORD files ([#467](https://github.com/fredrikaverpil/creosote/issues/467)) ([83cd9a8](https://github.com/fredrikaverpil/creosote/commit/83cd9a8ef1cd6f171d7151fd160c17550efeaa5a))
* report unknown keys in [tool.creosote] like unknown arguments ([#458](https://github.com/fredrikaverpil/creosote/issues/458)) ([fb380d7](https://github.com/fredrikaverpil/creosote/commit/fb380d74ac5418370634117cdb2d0cfd3a7d7de3))
* skip directories named like source files when scanning code ([#497](https://github.com/fredrikaverpil/creosote/issues/497)) ([dfbd0b0](https://github.com/fredrikaverpil/creosote/commit/dfbd0b0db833760af724376e8ac505661d9c62cd))


### Performance Improvements

* import nbconvert only when parsing a notebook ([#456](https://github.com/fredrikaverpil/creosote/issues/456)) ([378e46a](https://github.com/fredrikaverpil/creosote/commit/378e46aa2e606522183dc184f45ed003a0b8a903))
* look up skipped dependencies in a set ([#518](https://github.com/fredrikaverpil/creosote/issues/518)) ([b0e274c](https://github.com/fredrikaverpil/creosote/commit/b0e274c499be427a207bd95b9fb9bd8cd0ba17b0))
* read top_level.txt only when RECORD yields no import names ([#468](https://github.com/fredrikaverpil/creosote/issues/468)) ([1ed7361](https://github.com/fredrikaverpil/creosote/commit/1ed7361c5d15d91f7c0442c9e7ea40c8b056edf3))


### Documentation

* drop dotty-dict from README examples ([#486](https://github.com/fredrikaverpil/creosote/issues/486)) ([1a30d44](https://github.com/fredrikaverpil/creosote/commit/1a30d444eb0f9c31b36729fbcd7143e2ac850f73))
* fix typo in --help description ([#483](https://github.com/fredrikaverpil/creosote/issues/483)) ([c9a03c2](https://github.com/fredrikaverpil/creosote/commit/c9a03c2b390a52f7f00c0666b2b363810664238e))
* point scripts at porcelain output ([#491](https://github.com/fredrikaverpil/creosote/issues/491)) ([f1917e0](https://github.com/fredrikaverpil/creosote/commit/f1917e0264b9dfc7047f77677414fae8257889ab))
* update README for 6.0 ([#488](https://github.com/fredrikaverpil/creosote/issues/488)) ([ae8fd01](https://github.com/fredrikaverpil/creosote/commit/ae8fd01aa1b540ea643b71f4e89a295bdd555237))


### Code Refactoring

* split parsers and resolvers by domain, slim down main ([#510](https://github.com/fredrikaverpil/creosote/issues/510)) ([f66d1af](https://github.com/fredrikaverpil/creosote/commit/f66d1afd3cc1f67bdef7b3d7c5710b3e6486119d))

## [5.3.1](https://github.com/fredrikaverpil/creosote/compare/v5.3.0...v5.3.1) (2026-12-12)


### Bug Fixes

* read notebooks as UTF-8 ([#455](https://github.com/fredrikaverpil/creosote/issues/455)) ([d2197c1](https://github.com/fredrikaverpil/creosote/commit/d2197c12f44b9b1878e1fd23e1597a6d7f9b222a))

## [5.3.0](https://github.com/fredrikaverpil/creosote/compare/v5.2.1...v5.3.0) (2026-12-12)


### Features

* allow suppressing exclusion warnings ([38cba0b](https://github.com/fredrikaverpil/creosote/commit/38cba0b371b0741f3da4fb0a49b22491846ecccf))


### Bug Fixes

* attribute PEP 420 namespace portions to the right dependency ([#422](https://github.com/fredrikaverpil/creosote/issues/422)) ([f982b41](https://github.com/fredrikaverpil/creosote/commit/f982b4181dee35b02cf892676cad7e3a05a66844))
* **deps:** update all non-major dependencies ([#440](https://github.com/fredrikaverpil/creosote/issues/440)) ([8604929](https://github.com/fredrikaverpil/creosote/commit/860492932419dcaf51657dbc2c2aade0499798fb))
* evaluate fail-redundant-excludes when excludes are not installed ([#443](https://github.com/fredrikaverpil/creosote/issues/443)) ([bc469e4](https://github.com/fredrikaverpil/creosote/commit/bc469e430754360ecc35daf61b89e70d83cd262d))
* list each declared dependency once ([#450](https://github.com/fredrikaverpil/creosote/issues/450)) ([da77fdb](https://github.com/fredrikaverpil/creosote/commit/da77fdb3fb5105e7b63cebc4bee2b9a7193af8d8))
* match dependency names per PEP 503 ([#445](https://github.com/fredrikaverpil/creosote/issues/445)) ([2e41663](https://github.com/fredrikaverpil/creosote/commit/2e41663b7582efc9b50594d11231fa83a02a4aa1))
* match import names against the leading import segment only ([#424](https://github.com/fredrikaverpil/creosote/issues/424)) ([bee3499](https://github.com/fredrikaverpil/creosote/commit/bee349956b080220eb7e6a98db3b8910c1afd41c))
* name only the missing venv in the nonexistent-venv warning ([#449](https://github.com/fredrikaverpil/creosote/issues/449)) ([bb55e89](https://github.com/fredrikaverpil/creosote/commit/bb55e894a875bc3866515ff595377a9e8a8f4135))
* name the venvs lacking each excluded dep not installed ([#452](https://github.com/fredrikaverpil/creosote/issues/452)) ([e56fdc8](https://github.com/fredrikaverpil/creosote/commit/e56fdc883cf65bf32c7a2d2bf19c2aa413120507))
* parse dependency strings with packaging's PEP 508 parser ([#448](https://github.com/fredrikaverpil/creosote/issues/448)) ([ababfb7](https://github.com/fredrikaverpil/creosote/commit/ababfb71feec7ba63d3213517ec49b5268735071))
* resolve import names from every venv ([#446](https://github.com/fredrikaverpil/creosote/issues/446)) ([aa8ac22](https://github.com/fredrikaverpil/creosote/commit/aa8ac228a5875c3f3824a6319c715928ac4a842b))
* **rumdl:** disable MD076 list item spacing ([#454](https://github.com/fredrikaverpil/creosote/issues/454)) ([a61a19e](https://github.com/fredrikaverpil/creosote/commit/a61a19e2114451eda828ed7194dfe94d230fbd87))

## [5.2.1](https://github.com/fredrikaverpil/creosote/compare/v5.2.0...v5.2.1) (2026-11-21)


### Performance Improvements

* dedupe imports with a set instead of a list scan ([#419](https://github.com/fredrikaverpil/creosote/issues/419)) ([20f2258](https://github.com/fredrikaverpil/creosote/commit/20f22581f6ca8dd5defb9a5fdba7a059efdf0023))


### Documentation

* list uv as supported package manager ([#414](https://github.com/fredrikaverpil/creosote/issues/414)) ([7963948](https://github.com/fredrikaverpil/creosote/commit/7963948ff5d87d6b1dce53f196daf5aeb3eb8bd3))


### Code Refactoring

* make ImportInfo frozen and hashable ([#421](https://github.com/fredrikaverpil/creosote/issues/421)) ([2b21c33](https://github.com/fredrikaverpil/creosote/commit/2b21c33a5be3c37f9991dab656cdfc1b903b2188))

## [5.2.0](https://github.com/fredrikaverpil/creosote/compare/v5.1.1...v5.2.0) (2026-03-28)


### Features

* detect redundant excludes ([#389](https://github.com/fredrikaverpil/creosote/issues/389)) ([642f440](https://github.com/fredrikaverpil/creosote/commit/642f44062f8d3ebd8035254f48733f3530132b88))

## [5.1.1](https://github.com/fredrikaverpil/creosote/compare/v5.1.0...v5.1.1) (2026-03-11)


### Bug Fixes

* **django:** improve resolution, variable mutation tracking ([#347](https://github.com/fredrikaverpil/creosote/issues/347)) ([1c25046](https://github.com/fredrikaverpil/creosote/commit/1c25046d52f4b1c2f8df44ccbf307aab354250ab))


### Documentation

* add --include-deferred to README ([#377](https://github.com/fredrikaverpil/creosote/issues/377)) ([3e86a70](https://github.com/fredrikaverpil/creosote/commit/3e86a7099356e5b66a43e279622a78ed08a5f33d))

## [5.1.0](https://github.com/fredrikaverpil/creosote/compare/v5.0.1...v5.1.0) (2026-03-07)


### Features

* add --include-deferred flag to detect imports inside functions ([#373](https://github.com/fredrikaverpil/creosote/issues/373)) ([570ca77](https://github.com/fredrikaverpil/creosote/commit/570ca77dbff30de9970f357088c1daba42935870)), closes [#372](https://github.com/fredrikaverpil/creosote/issues/372)

## [5.0.1](https://github.com/fredrikaverpil/creosote/compare/v5.0.0...v5.0.1) (2026-03-05)


### Bug Fixes

* handle single PEP 735 dependency group in section path ([#368](https://github.com/fredrikaverpil/creosote/issues/368)) ([d2c7cf4](https://github.com/fredrikaverpil/creosote/commit/d2c7cf4b13a3c83768770637aea4fa3c8c4aeaae))

## [5.0.0](https://github.com/fredrikaverpil/creosote/compare/v4.2.1...v5.0.0) (2026-02-12)


### ⚠ BREAKING CHANGES

* Python 3.9 is no longer supported as it has reached end-of-life. The minimum required version is now Python 3.10.

### Features

* drop Python 3.9, require 3.10+ and add 3.14 support ([#362](https://github.com/fredrikaverpil/creosote/issues/362)) ([3b16b4b](https://github.com/fredrikaverpil/creosote/commit/3b16b4b850bceedf454b8acb62ad8ee26a37622f))

## [4.2.1](https://github.com/fredrikaverpil/creosote/compare/v4.2.0...v4.2.1) (2026-02-12)


### Documentation

* **contrib:** mention python versions ([#360](https://github.com/fredrikaverpil/creosote/issues/360)) ([96a1553](https://github.com/fredrikaverpil/creosote/commit/96a1553f9aa8e2e07fb28c5f09c34ad11b5311c8))
* **readme:** mention contributions ([#358](https://github.com/fredrikaverpil/creosote/issues/358)) ([e5272d3](https://github.com/fredrikaverpil/creosote/commit/e5272d3c11e7da0a77f97fd96b304e9e6864ed07))

## [4.2.0](https://github.com/fredrikaverpil/creosote/compare/v4.1.0...v4.2.0) (2026-01-01)


### Features

* support Django apps not explicitly imported ([#339](https://github.com/fredrikaverpil/creosote/issues/339)) ([1644679](https://github.com/fredrikaverpil/creosote/commit/1644679995870036f6b4057457c3b6cda0363e7b))

## [4.1.0](https://github.com/fredrikaverpil/creosote/compare/v4.0.3...v4.1.0) (2025-08-18)


### Features

* ignore missing deps sections with warning ([#323](https://github.com/fredrikaverpil/creosote/issues/323)) ([18aa596](https://github.com/fredrikaverpil/creosote/commit/18aa59645cc23cb36ceebe11b801c407e065bd56))

## [4.0.3](https://github.com/fredrikaverpil/creosote/compare/v4.0.2...v4.0.3) (2025-04-10)


### Bug Fixes

* **poetry:** support list ([#311](https://github.com/fredrikaverpil/creosote/issues/311)) ([57cbb43](https://github.com/fredrikaverpil/creosote/commit/57cbb43588c06f3789092ebc380e2fc2d345bab2))

## [4.0.2](https://github.com/fredrikaverpil/creosote/compare/v4.0.1...v4.0.2) (2025-03-29)


### Bug Fixes

* version suffix not supported by regexp ([#305](https://github.com/fredrikaverpil/creosote/issues/305)) ([20b5203](https://github.com/fredrikaverpil/creosote/commit/20b5203cc27875d85cfc11e111effad199aeba98))


### Documentation

* remove badge ([#279](https://github.com/fredrikaverpil/creosote/issues/279)) ([b9b8b53](https://github.com/fredrikaverpil/creosote/commit/b9b8b53aacd089d463ca2925f0baac38e3798c20))

## [4.0.1](https://github.com/fredrikaverpil/creosote/compare/v4.0.0...v4.0.1) (2025-03-01)


### Bug Fixes

* support dependency spec where version can either be str or dict ([#270](https://github.com/fredrikaverpil/creosote/issues/270)) ([4f36024](https://github.com/fredrikaverpil/creosote/commit/4f360248fedde8aff44b9241a1fd746f6de5bdeb))

## [4.0.0](https://github.com/fredrikaverpil/creosote/compare/v3.2.0...v4.0.0) (2025-01-05)


### ⚠ BREAKING CHANGES

* **python:** drop python 3.8 support ([#260](https://github.com/fredrikaverpil/creosote/issues/260))

### Features

* **python:** drop python 3.8 support ([#260](https://github.com/fredrikaverpil/creosote/issues/260)) ([27e1e0c](https://github.com/fredrikaverpil/creosote/commit/27e1e0c70231633ceec268e8d61e0254070e8860))

## [3.2.0](https://github.com/fredrikaverpil/creosote/compare/v3.1.2...v3.2.0) (2024-11-18)


### Features

* **parser:** add PEP-735 support for dependency-groups ([#231](https://github.com/fredrikaverpil/creosote/issues/231)) ([55d638e](https://github.com/fredrikaverpil/creosote/commit/55d638e57eb9c5eb2b75d3571397a70c919bd025))

## [3.1.2](https://github.com/fredrikaverpil/creosote/compare/v3.1.1...v3.1.2) (2024-11-16)


### Bug Fixes

* **parser:** catch prefix "project." (not "project") ([#233](https://github.com/fredrikaverpil/creosote/issues/233)) ([b15d8df](https://github.com/fredrikaverpil/creosote/commit/b15d8df89d476a73937f57b544824cc71e65b070))


### Documentation

* format README ([#232](https://github.com/fredrikaverpil/creosote/issues/232)) ([58bc805](https://github.com/fredrikaverpil/creosote/commit/58bc80570b3f015bbd89aac7cea628e2ccd7810f))

## [3.1.1](https://github.com/fredrikaverpil/creosote/compare/v3.1.0...v3.1.1) (2024-11-15)


### Bug Fixes

* compare using canonicalization ([#222](https://github.com/fredrikaverpil/creosote/issues/222)) ([0002145](https://github.com/fredrikaverpil/creosote/commit/0002145a207167442a185bd283f0dbe40a01cf82)), closes [#205](https://github.com/fredrikaverpil/creosote/issues/205)
