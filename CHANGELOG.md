# Changelog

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
