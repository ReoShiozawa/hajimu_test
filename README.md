# hajimu_test 0.3.0

はじむ v1.5.2向け。単一スレッドで使用し、失敗時は直後に「エラー」または last_error() を呼びます。

一致/equal(名前,実測,期待)、不一致/not_equal、近似/near(名前,実測,期待,絶対許容差)、真を確認/is_true、偽を確認/is_false。基本型と配列に対応。集計/report() は [総数,失敗数,失敗名一覧]。結果保存/junit(path) でJUnit XMLを出力。全合格/passed() は未実行時も偽。初期化/reset() でスレッド内の記録を消します。例は意図的に1件失敗させます。

## 検証

C++17とmakeでビルド。WindowsはMSYS2 UCRT64。はじむ本体を指定して次のコマンドを実行します。

```sh
make
python3 stress.py test /path/to/nihongo
```

[はじむの実行例](example.jp) はローカルの .hjp を読み込みます。公式パッケージ導入後は取り込み先を "hajimu_test" に変更してください。

JUnit のテスト名のタブ・改行は文字参照で保持します。XML 1.0 に書けない U+FFFE/U+FFFF はレポート上だけ置換文字にします。
