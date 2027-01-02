# hajimu_test

Test assertions and JUnit XML for Hajimu · [v0.5.0](https://github.com/ReoShiozawa/hajimu_test/releases/tag/v0.5.0) · [API](#api) · [技術資料](docs/usage.md) · [変更履歴](CHANGELOG.md)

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
| `種付き整数` | `seeded_integers(seed, min, max, count)` |
| `性質検査` | `property(name, outcomes, seed)` |
| `期待失敗` | `expected_failure(name, succeeded)` |
| `基準比較` | `snapshot(name, path, actualText)` |
| `差分近似` | `differential(name, actual, expected, absolute, relative)` |
| `単調時刻` | `monotonic_ms()` |
| `時間予算` | `time_budget(name, elapsedMs, maxMs)` |
| `エラー` | `last_error()` |

比較が不一致なら `P["失敗詳細"]()`、引数の形式などが不正なら直後に `P["エラー"]()` を確認してください。辞書の比較やCLIへの組み込みは[技術資料](docs/usage.md)を参照してください。

## 再現できる差分・性質検査

```jp
取り込む "hajimu_test" として P
P["初期化"]()
変数 入力 = P["種付き整数"](123, -100, 100, 100)
変数 結果 = []
i を 0 から 99 繰り返す
    追加(結果, 絶対値(入力[i]) >= 0)
終わり
P["性質検査"]("絶対値は負にならない", 結果, 123)
P["差分近似"]("独立計算と比較", {"x":[1.00001, 2]}, {"x":[1,2]}, 0.0001, 0)
表示(P["全合格"]())
```

乱数のseedは0〜2³²−1、整数範囲は符号付き32bit、最大10万件です。同じ引数に同じ系列を返します（暗号用ではありません）。性質検査は真偽値の配列を集計し、最初の失敗番号（0始まり）とseedを失敗詳細に残します。コールバックを実行したり事例を縮小したりはしません。

基準比較は8MiBまでのファイルをバイト単位で読み取り専用で比較します。基準は作成・更新せず、差分位置を出します。NULを含む基準比較用文字列には非対応です。差分近似は配列・辞書の数値に絶対・相対許容差を適用し、他の基本値は厳密比較します。数値ベクトルや行列は配列化して渡します。

期待失敗は失敗が想定される検査の成功（XPASS）を失敗として記録します。時間予算には単調時刻の差を渡し、タイムゾーン変更に影響されません。時間は環境依存なので実機ごとの合意した予算で判定します。テストプロセス隔離には外部からはじむCLIを起動してください。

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

## 複数バックエンドの検証

[差分テストと性能計測の手引き](docs/differential-lab.md)では、同じ fixture で .jp、HJPB、生成 ESM/C、任意の WASM の結果と入力保持を確かめます。既知不合格と未実行を分け、性能は事前に決めた許容幅とペア単位の再標本化で判断します。まずは `make test-lab`。
