# hajimu_test

Test assertions and JUnit XML for Hajimu · [v0.4.0](https://github.com/ReoShiozawa/hajimu_test/releases/tag/v0.4.0) · [API](#api) · [技術資料](docs/usage.md) · [変更履歴](CHANGELOG.md)

値の比較、浮動小数点の近似判定、失敗の集計を行い、CI向けのJUnit XMLを出力します。

## 導入

[はじむ](https://github.com/ReoShiozawa/hajimu) v1.5.2 と最新の署名付き公式レジストリで確認しています。対象は macOS arm64、Ubuntu 24.04 x64、Windows x64 です。

```sh
# 新しいディレクトリでのみ初期化
hajimu pkg init
hajimu pkg add hajimu_test
hajimu pkg audit
```

既存プロジェクトは初期化せず、更新時は `hajimu pkg update hajimu_test` を実行します。名前が見つからない場合は[公式一覧の更新と実行環境の準備](https://github.com/ReoShiozawa/hajimu/blob/main/docs/PACKAGE_MANAGEMENT_V2.md)を確認してください。

追加のサードパーティーライブラリは不要です。Windowsでは公式本体に付属するランタイムを使用します。

## 最初のプログラム

結果ファイルは result.xml です。テストが失敗しても自動終了しません。CIでは passed() が偽なら throw で失敗を通知します。

[examples/quickstart.jp](examples/quickstart.jp) をプロジェクト直下で `hajimu quickstart.jp` として実行します。

```jp
取り込む "hajimu_test" として P
P["初期化"]()
P["一致"]("整数の和", 2 + 3, 5)
P["近似"]("小数", 0.1 + 0.2, 0.3, 0.000001)
P["結果保存"]("result.xml")
表示(P["全合格"]())
```

出力例：

```text
真
```

## API

日本語名と英語名は同じ関数です。引数の順序も共通です。

| 日本語 | 英語と引数 |
|---|---|
| `一致` | `equal(name, actual, expected)` |
| `不一致` | `not_equal(name, actual, expected)` |
| `近似` | `near(name, actual, expected, tolerance)` |
| `相対近似` | `close(name, actual, expected, absolute, relative)` |
| `失敗詳細` | `failures()` |
| `検証位置` | `location(file, line)` |
| `真を確認` | `is_true(name, condition)` |
| `偽を確認` | `is_false(name, condition)` |
| `集計` | `report()` |
| `全合格` | `passed()` |
| `結果保存` | `junit(path)` |
| `初期化` | `reset()` |
| `エラー` | `last_error()` |

比較が不一致なら `P["失敗詳細"]()`、引数の形式などが不正なら直後に `P["エラー"]()` を確認してください。辞書の比較やCLIへの組み込みは[技術資料](docs/usage.md)を参照してください。

## 開発とテスト

C++17、make、Python 3を使います。リポジトリ直下で実行してください。

```sh
make
python3 stress.py test /path/to/nihongo
python3 tests/regression.py /path/to/nihongo
```

修正PRには、変更前に失敗して変更後に成功する最小の例を添えてください。[不具合報告](https://github.com/ReoShiozawa/hajimu_test/issues/new)にはOS、はじむとパッケージの版、期待結果、実際の出力を記載し、認証情報や個人データは除いてください。

## ライセンス
[MIT License](LICENSE) © 2026 Reo Shiozawa。
[第三者の権利表示と再配布条件](THIRD_PARTY_NOTICES.txt)も参照してください。
