# 同じ入力で別の実装を確かめる

既存の `一致`・`近似`・snapshot・JUnit は、はじむ側の小さな単体テストに使います。この検証キットは、その上で「別々に実行したプログラムが、同じ入力に対して同じ答え、同じ拒否、同じ入力の状態を返したか」を検査します。外部サービスや実データは使いません。Python 3.10 以降が必要です。

## まず、ソースとバイトコードを照合する

```sh
make test-lab
make test-lab-native HAJIMU=/path/to/nihongo
python3 lab/run_example.py --runtime /path/to/nihongo --out evidence/native
```

出力先は新しいディレクトリを指定してください（親ディレクトリはあらかじめ作成）。公開可能なサンプルは、指定点以上の行数、数量と単価の積の合計、点の射影という3関数です。同じプログラムをそのまま実行し、また公式 CLI の「構築」で1本の HJPB にして実行します。HJPB 内から元のソースを読み直す方式ではありません。期待値は別の Python コードが作ります。seed 固定の通常例・空列・全候補列挙・上限 4096・反転・境界の553事例を含みます。

実際にコンパイルされた同じ関数がある場合：

```sh
# kernels.jp と kernels.json は lab/examples/ に格納。
python3 path/to/hjc.py lab/examples/kernels.jp lab/examples/kernels.json generated
python3 lab/run_example.py --runtime /path/to/nihongo --emitted generated --out evidence/direct
# 任意: freestanding wasm32 用 clang + wasm-ld がある場合
WASM_LD=/path/to/wasm-ld python3 lab/run_example.py --runtime /path/to/nihongo \
  --emitted generated --wasm-cc /path/to/clang --out evidence/wasm
python3 lab/examples/compiler_contract.py path/to/hjc.py evidence/compiler-contract.json
```

ソース・スキーマ・IR・ESM・C・ヘッダの SHA-256 を照合してから ESM を Node で、C をシステムコンパイラで作った共有ライブラリで、任意で C→WASM を Node の WebAssembly 実装で実行します。WASM は「公式インタプリタをブラウザで実行」の意味ではありません。IR チェックはヘッダ、既知の命令・演算子・反復上限の独立検査で、完全な型検査器の代替ではありません。コンパイラ本体の `--verify` でも source→artifact の再生成を確認できます。

表現できない入力を無理に比較しません。有限 i32 の型・積や途中の和のあふれは生成先の制約で、無型の公式ランタイムの拒否と同一とは限りません。オブジェクトの欠損フィールドなど JS 固有の境界は ESM のみで確認し、他は理由付き SKIP にします。C/WASM の検査ではポインタ先と線形メモリの値を呼出後に読み戻します。ネイティブ C の不正なポインタへのアクセスはテストしません。入力が不変であることは一般的なメモリ安全性の証明ではありません。

## 自分のバックエンドを追加する

`lab/conformance.py SUITE.json RECEIPT.json --junit RESULTS.xml`。suite は、自分で点検したローカルのプログラムを起動するための設定です。ダウンロードした第三者の設定をそのまま実行しないでください。シェルコマンド文字列は使わず、引数配列を渡します。ファイルハッシュは内容の一致を示しますが、配布者の署名を代替しません。

```json
{"schema":"hajimu.suite.v1","commit":"自分のコミットID",
 "lock":{"fixture.json":"SHA256","adapter.py":"SHA256"},"fixture":"fixture.json",
 "backends":{"native":{"argv":["python3","adapter.py"],"xfails":{}},
             "実機":{"skip":"実機未接続"}}}
```

- 入力は1行1事例の JSON。例：`{"id":"r1","fn":"add","args":[3,2]}`。期待値は送らない。
- アダプターの出力は同じ順序で `{"id":"r1","outcome":{"ok":5},"after":[3,2]}`。拒否は `{"refuse":"range"}`。クラッシュの終了コードを「正しく拒否」とは扱わない。
- fixture 全体は `{"schema":"hajimu.fixture.v1","seed":19,"cases":[{"id":"r1","fn":"add","args":[3,2],"expect":{"ok":5}}]}`。
- 既知不合格を区別するには、xfails に `{"r1":{"why":"issue 12","outcome":{"ok":4}}}` のように実際の既知不正結果と理由を書く。別の不正結果や入力書き換えは通常の失敗。急に改善した XPASS も CI を止め、除外指定を取り除く機会にする。
- 終了コード0は、実行した項目に新規失敗や XPASS がなかったという意味。未実行や既知不合格がゼロという意味ではない。全バックエンドが未実行なら失敗。
- `python3 lab/compare.py OLD.json NEW.json DIFF.json` は同じ seed・fixture・入力の結果だけを比較し、消えた合格項目も報告する。実装が変わってよい比較なので、OSや成果物ハッシュが異なる場合も環境情報をレポートに残す。別機種の速度を同じものとして比較しない。

## 速度を判断する前に決めること

1. 作業量・計測区間・許容上限を決める。例えば「絞り込み1回の次の rAF まで」のように具体化する。
2. 独立した起動を1ブロックにする。入力は A/B で同一。AB と BA を同数程度用意し、事前に seed で混ぜる。1画面の連続フレームを100個の独立実験として数えない。
3. `lab/measure.py` は**先に** preregistered.json を作る。子プロセスに同じ `{"cluster":番号,"seed":値}` を渡し、実際の処理結果から計算した `check` と、事前指定の計測列 `metrics` を受け取る。結果のチェックサムが異なれば比較を打ち切る。`process.wallNs` はプロセス作成から終了観測まで（1 ms ポーリングを含む）、`process.cpuNs` は OS の wait4、`process.peakRssBytes` は Linux/macOS の単位を正規化した maxrss。複数プロセスアプリ全体の物理メモリではない。
4. 各ブロック内の反復を中央値にまとめ、candidate/base の比をブロック単位で比較する。再標本化するのは**元の対応を保ったブロック**。時計分解能により反復に 0 が出ても捨てず、どちらかのブロック中央値が 0 なら対数比を判定できないため INCONCLUSIVE。幾何平均の片側上限が、事前に定めた許容倍率以下である場合だけ PASS。複数指標は Bonferroni 補正する。閾値を超えた場合は「非劣性を示せなかった」であって、直ちに「遅いことを証明」とはしない。順序が偏る、必要な独立起動数がない場合は INCONCLUSIVE。計画を書いた時刻を第三者に証明するには、そのファイルを測定前にコミットする等の別の手段が必要。
5. `lab/paired.py POLICY.json PAIRS.json RESULT.json` は取得済みのペアでも再計算できる。遅い回を都合よく除外したり、集計後に閾値を緩めたりしない。

`lab/examples/probe.mjs` は Node 計測用の小例。`lab/examples/browser-probe.cjs` は任意の Playwright Core と Chromium を使う。新しい headless プロファイルで、ローカルの2ファイルだけを返し、外部 URL は遮断する。実際のボタンクリックから layout 強制読取まで／次の rAF コールバック開始までを記録し、ブラウザの CPU カウンタと RSS スナップショットを別名で出す。rAF 開始は画面への表示完了時刻ではなく、RSS 合計は共有ページを二重計上し得る。物理 iPhone や本番アプリの値ではない。`PLAYWRIGHT_CORE`, `CHROME_BIN` には手元の既存インストールを指定できる。

```sh
python3 lab/examples/make_plan.py GENERATED_DIR ./bench-fixture --browser
python3 lab/measure.py ./bench-fixture/plan.json evidence/browser
```

比較のための公開 fixture のみであり、実アプリの性能判定は、同じ操作・データを備えた旧／新アプリと対象端末で改めて行うこと。
