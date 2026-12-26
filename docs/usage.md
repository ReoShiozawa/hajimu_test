# hajimu_test の仕様と使用例

[READMEに戻る](../README.md)

一致/equal(名前,実測,期待)、不一致/not_equal、近似/near(名前,実測,期待,絶対許容差)、真を確認/is_true、偽を確認/is_false。基本型と配列に対応。集計/report() は [総数,失敗数,失敗名一覧]。結果保存/junit(path) でJUnit XMLを出力。全合格/passed() は未実行時も偽。初期化/reset() でスレッド内の記録を消します。例は意図的に1件失敗させます。

JUnit のテスト名のタブ・改行は文字参照で保持します。XML 1.0 に書けない U+FFFE/U+FFFF はレポート上だけ置換文字にします。
