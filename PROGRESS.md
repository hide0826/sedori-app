# sedori-app 進捗（Cursor 向け）

本体デスクトップ（PySide6）＋事務PWA の詳細。HIRIO 全体の地図は [`C:\HIRIO\PROGRESS.md`](../../PROGRESS.md)。

更新日: 2027-01-02（仕入DB全体の商品名／取込92件の出品日）

---

## いまの状態

**2027-01-02（仕入DB全体の商品名をAmazonカタログタイトルへ）:**  
- 対象は仕入DBスナップショット全体。Amazon と違う商品名をすべて差し替えた（取込92件だけではない）。  
- 優先: 台帳 `amazon_title` → `asin_main_image_cache.json` の title → 不足は SP-API `get_catalog_item`（失敗時はキャッシュに空タイトルを書かない）。  
- 結果: 変更 **249**／同じ **1514**／タイトル無し **3**（ASIN `B09295V6RP`／`B09Y5D1PN1`／`B0CJYB9SDY` は未変更）。`products.product_name` 更新 **168**。  
- スナップショット `Amazon商品名全体_20270102_200426`。その後、出品日取込で最新は `出品日取込_20270102_200511`（1766行）。  
- バックアップ: `python/desktop/data/backup_before_old_amazon_title_20270102_193813`。  
- コード変更なし。**仕入DB再読込は未実施**（先に「仕入DB保存」しない）。  
**2027-01-02（取込92件の出品日）:**  
- 対象は直前に台帳から入れた92件だけ。古い行の出品日空欄は触っていない。  
- HIRIO の「SP-API取得」と同じく Listings Items の `createdDate`。FBA。在庫0の売切も含む。  
- 結果: 記入 **67**／空のまま **25**（Amazon に SKU が無い。スタンバイ・未出品が多い）。手数料は上書きしていない。  
- 例: `20261203-MERCARI-3300-3P-001re` の出品日は `2026/12/11`。  
- `hirio.db` purchases の出品日空欄は **218→151**。  
- バックアップ: `python/desktop/data/backup_before_listed_date_20270102_200511`。  
- コード変更なし。**仕入DB再読込は未実施**（先に「仕入DB保存」しない）。  
**2027-01-02（取込92件の商品名をAmazonカタログタイトルへ）:**  
- 対象は直前に台帳から入れた92件だけ。既存行の商品名は触っていない。  
- 優先: 台帳 `amazon_title` → `asin_main_image_cache.json` の title → 不足7件は `.venv` から SP-API `get_catalog_item`。  
- 92件すべて置換。`products.product_name` も更新。スナップショット `Amazon商品名残り_*`。  
- バックアップ: `python/desktop/data/backup_before_amazon_title_20270102_191041`。  
- **仕入DB再読込済**。コード変更なし。  
**2027-01-02（12/3以降の仕入を仕入DBへ取込）:**  
- 原因: 12/11以降の出品本線がスタンバイ→プライスターCSVになり、ネット仕入の仕入DB保存を通らなくなった。仕入DB最終保存は 2026-12-06。  
- 対応: `shared/hit_purchases.jsonl` の入力日 2026-12-03 以降で、SKU（末尾 `re` 含む）が仕入DBに無い行を `purchase_to_inventory_row` 相当で追加。スタンバイ・未出品も含む。  
- 件数: スナップショット 1674→1766、画面（DBのみ行込み）1675→**1767**。追加92（ready 86／sold 5／unlistable 1）。既存 5件スキップ（A0004／A0009／A0010／A0011／A0051）。  
- 仕入れ日は証憑のメルカリ購入日時優先（無いときは台帳 `at`）。出品日は空のまま（後の同期で埋まる想定）。  
- バックアップ: `python/desktop/data/backup_before_ledger_import_20270102_190554`（`hirio.db`／`hirio_product_purchase.db`／`import_report.json`）。  
- **仕入DB再読込済**（先に保存しない）。コード変更なし。  
**2026-12-27（欠品テンプレとレシート控え）:** `missing_keywords.json` の条件説明を1行にし、custom4〜6（イヤホン残量／電話子機電池対象外／子機電池交換済み）を追加。未保存だったレシート控え3件もリポジトリへ入れた。DBバックアップ・ログ・認証情報・`.bak` は入れない。  
**2026-12-27（SP-API 注文・返金の新API移行）:**  
- 販売取込: `sp_api_orders.fetch_sale_payloads_from_sp_api` が `search_orders`（`GET /orders/2026-01-01/orders`、`includedData=FULFILLMENT,PROCEEDS`）を先に使う。明細は同じ応答の `orderItems`。  
- ステータス絞り込み `fulfillmentStatuses` に `INVOICE_UNCONFIRMED` が無いので、APIでは絞らず手元で Unshipped / PartiallyShipped / Shipped / InvoiceUnconfirmed だけ残す。保存表記は従来どおり `Shipped` など。  
- 新APIが最初のページで失敗したら、廃止前の `getOrders` / `getOrderItems` へ戻す。  
- 返金: `sp_api_refunds` が `list_transactions` をページ送りし、`DEFERRED` は除外。`RELEASED` と `DEFERRED_RELEASED` の Refund だけ使う。金額は商品代金＋商品税＋送料（手数料差引後の合計は使わない）。  
- 財務ロール未許可で新APIが失敗したら、従来の `listFinancialEvents` → 返品レポート。  
- 注文レポート（出荷・請求）の `recipient-company-name` 列追加は、HIRIO がそのレポートを取り込んでいないのでコード変更なし。返品レポートは列名で読む。  
- 試験: `python/desktop/tests/test_sp_api_orders.py` / `test_sp_api_refunds.py` / `test_sp_api_sales_sync.py` 22件 OK。実APIは未呼び出し。  
- **反映は HIRIO 再起動**。毎朝の同期ジョブも再起動後のコードを使う。  
**2026-12-13（撮影終了→購入一覧の中古画像同期）:** `purchase_photo_sync`。ルート／店舗の撮影終了で SKU 一致の購入台帳へ画像を追加＋`use_images`。UI に同期メモ。試験 `test_purchase_photo_sync`。  
**2026-12-13（画像管理 JANグループ D&D マージ）:** 分断された同一JANをドラッグで寄せる `reorder_records_into_group`。試験 `test_image_group_merge`。**HIRIO再起動**で反映。  
**2026-12-13（デスクトップ Session0／二重起動ゾンビ対策）:**  
- `single_instance`: 既存が ACK しない（画面なし／応答なし）ならロックを奪う。前面化は `showNormal`。  
- `watch_hirio_desktop.ps1`: Session 0 では起動しない／Session0 の見えない HIRIO を掃除／AtStartup 廃止（logon+5分）。窓判定は EnumWindows。  
- `purchase_db`: 返金再出品列（`refund_checklist` 等）。  
- **反映:** 見えない python `desktop\main.py` を終了→**RDP画面から** `start_hirio.bat`。番人は `watch_hirio_desktop.ps1 -Install` 済。  
**2026-12-07（月別クリアボタン）:** 仕入DB行編集の月別表に「クリア」（目標到達価格を全空）。`clear_ladder_target_prices_in_table`。**HIRIO再起動**で反映。  
**2026-12-07（月別運用UX＋360日Discord）:**  
- 仕入DB行編集: 空欄自動埋め（損益分岐日／等間隔・加重／271–360→500円）、akaji下限表示、到達プレビュー  
- 共通計算: `utils/repricer_ladder_core.py`（`compute_ladder_fill_empty_prices` 等）  
- Discord: 設定「360日超を通知に含める」既定ON。週次ジョブ完了通知にSKU一覧（最大20件）  
- 試験: `test_ladder_fill_empty` OK。**反映は HIRIO 再起動**（設定保存後にジョブへ）  
**2026-12-07（中古撮影画像の箱コピー優先）:**  
- `_copy_selected_images` の force フォールバックは `captured_image_paths` → `image_paths`。  
- 通常は shared `effective_image_paths`（撮影チェックがあれば撮影のみ）を使う。  
**2026-12-06（④全画像リネーム・箱route優先）:**  
- `NET-item` 名でも、今の箱 `route.json` のファイル名／ASIN→SKU でリネーム可能に。  
- 仕入DBフォールバックは **箱日付（フリマYYYYMMDD）一致だけ**（同じASINの古い仕入は使わない）。  
- 関連: `services/route_product_seed.resolve_sku_from_route_box`／`ui/image_manager/rename_mixin.py`。  
- 単体 `test_image_asin_link` 13件OK。**反映は HIRIO 再起動**→画像管理で再スキャン→④リネーム。  
**2026-12-06（ネット仕入へJAN引き継ぎ）:**  
- `purchase_to_inventory_row` が購入台帳の `jan` を `"JAN"` 列へ載せる（以前は空文字固定）。  
- 電脳仕入→購入一覧→スタンバイ→ネット仕入／商品DBでJANが空になる経路を修正。  
- **反映は HIRIO 再起動**（既に台帳にJANがある行から有効）。  
**2026-12-06（出品CSV関所・証憑後回し可）:**  
- ネット仕入の出品CSV関所を **検品OK・取引OK** に変更（証憑は後から一斉撮影で可）。  
- 関連: `ui/inventory/listing_mixin.py`（shared `listing_csv_block_reason` に追随）。  
- **反映は HIRIO 再起動**。  
**2026-12-05（仕入DB・欠損行削除）:**  
- 商品名・ASIN・JAN・価格が空の誤行を判定（`is_purchase_incomplete_empty_row`）。「欠損行削除」ボタン追加。  
- **原因:** スナップショットだけ消すと、再読込の `merge_purchase_history_db_into_display_records(include_db_only_rows=True)` で `hirio.db` purchases から101件が戻っていた。  
- **対応:** スナップショット1674件＋`purchases` からも同SKUを削除（1775→1674）。行削除／欠損行削除／全行削除時に `purchase_history_db.delete` も実行。  
- 関連: `ui/product/support.py`／`purchase_edit_mixin.py`／`widget.py`。  
- **反映は HIRIO 再起動** → **先に「仕入DB保存」せず**「仕入DB再読込」（画面がまだ1775のまま保存すると purchases に戻る）。  
**2026-12-05（Amazon実振込・日次自動）:**  
- `HIRIO_sp_api_daily_sync`（毎朝9時）に実振込取得を追加。`run_sp_api_daily_sync_job.py`（`--deposit-days` 既定90／`--skip-deposits`）。  
- 財務ロール未許可は警告のみ（日次全体は落とさない）。手動はデータ取得の「SP-APIで実振込を取得」。  
**2026-12-05（Amazon実振込・SP-API）:**  
- データ取得→トランザクションに **「SP-APIで実振込を取得」**（Finances financialEventGroups）。  
- `services/sp_api_deposits.py`／`database/amazon_deposit_db.py`。CSV振込行取込も併用可。  
- 要「財務と会計」ロール。試験 `test_sp_api_deposits` OK。  
**2026-12-05（Amazon実振込 CSV）:**  
- トランザクション取込で注文＋振込行→`amazon_deposits`。販売の `delete_all` は振込テーブルを消さない。  
**2026-12-03（撮影・巡回→購入一覧の中古画像同期）:**  
- **双方向:** 購入／スタンバイで「中古を撮る」or「画像を使用する」ON → 巡回の撮影済み（バッジ「購入画像」）は従来どおり。  
- **新規（逆向き）:** 巡回Webで「撮影終了」すると、箱の商品写真を購入台帳の `hit_snapshots` へ追記し、`image_selection.json` で「画像を使用する」ON＋撮った枚を選択。内容ハッシュで二重取込防止。購入が突合できないときはスキップ。  
- 実装: `route_web/purchase_photo_sync.py`／`app.py`（`products/confirm`・店舗confirm）／`route_photos.html`（同期メッセージ）／`route_photos_done.html`（案内文）。  
- 試験: `test_purchase_photo_sync.py` 2件 OK（既存 `test_product_images_sku.py` も OK）。  
- **反映は :8792 再起動**＋スマホの商品撮影を F5。購入一覧は :8790 側を開き直せば見える。  
**2026-12-02（商品撮影・カメラ止め＋購入画像は撮影済み）:**  
- **カメラ固まり対策:** `route_photos.html` に `stopCamera()`。「撮影終了」成功／「画像不要」で選択解除／QR読取オープン／`pagehide` で本番カメラを停止。次の商品選択で `ensureLiveCamera()` が新規 `getUserMedia`。  
- **購入画像＝撮影済み:** `list_use_images_products` が購入台帳の `image_selection.json`（`use_images`）と撮影候補を SKU優先で突合。`GET .../products/done` に載せ、未撮影リストから除外。撮影済み画面はバッジ「購入画像」。戻すには購入一覧でチェックOFF。  
- 関連: `route_web/static/route_photos.html`／`route_photos_done.html`／`route_purchases.py`／`app.py`。  
- 手元確認: `フリマ20261130` で use_images ON の SHARP 電子辞書が done 1件。同ASIN別SKUの誤除外はなし。  
- **反映は :8792 再起動**＋スマホ F5。  
**2026-12-02（ネット仕入商品撮影・管理ID QR）:** `route_photos.html` に「QRで撮る／QRで別商品へ」。`GET /api/management-id/{id}` で台帳突合→候補の SKU/ASIN で商品選択。vendor `html5-qrcode`。**:8792 再起動済** → スマホでネット仕入箱の商品撮影を F5。  
**2026-12-01（二重起動対策・スタンバイ取込保護）:**  
- **単一起動:** `utils/single_instance.py`＋`main.py`。2つ目は既存ウィンドウへ raise して終了（「すでに起動しています」）。  
- **session 保護:** ネット仕入 `session_current.json` は **dev_mode（仕入管理→ネット仕入）だけ**が保存。空メモリでの上書き／削除はしない（明示クリアのみ）。`save_session_records(..., allow_empty=)`。旧タブの `save_settings` で消える事故を防止。  
- **番人:** `watch_hirio_desktop.ps1` に `desktop_starting.lock`（約45秒）。番人二重の同時 `start_hirio.bat` を抑止。  
- 試験: `test_inventory_work_snapshot.py` 5件 OK。  
**反映は HIRIO 再起動**（番人は次回ループから starting.lock 有効。番人プロセス自体の差し替えは任意）。  
**2026-11-29（中古写真・仮SKU→箱）:** SKU生成後に `sync_inventory_rows_product_photos` で日付箱へ同期。仮SKU名のファイルは本SKUへ付け替え。関連: `hit_amasearch_match.sync_*`／`listing_mixin._sync_product_photos_after_sku`／`hit_standby` コメント `[tmp_sku:…]`。**反映は HIRIO 再起動**（Web撮影は :8790）。  
**2026-11-29（再起動確認）:** 本体 commit `4b484d8`（16:33）のあと HIRIO を **16:35 起動済み**。**:8790 HTTP 200**。  
**2026-11-29（スタンバイキュー取込）:** Web送信は従来どおりキューへ。ネット仕入タブを開いた／表示したときに自動取込（`showEvent`／サブタブ切替／仕入管理タブ表示）。開いたままのときは従来どおり約5秒ごと。関連: `widget._drain_standby_on_visible`／`main_window._on_inventory_dev_subtab_changed`。**HIRIO 再起動済**（案内文は :8790）。  
**2026-11-29（行編集OK高速化）:** OK押下時、証憑スロット未変更なら自動OCR・ローカル再保存・GCSをスキップ。証憑を変えた場合も取引ID／ユーザー名が入っていればOCRしない。既存証憑URLがあればGCS再アップロードしない。行オープン時のWeb証憑取込もOCRしない。関連: `row_edit_dialog._commit_evidence_panel`／`hit_standby.apply_web_evidence_to_inventory_row(enrich_ocr=)`。**HIRIO 再起動済**。  
**2026-12-06（出品CSV→購入一覧SKU反映）:** 仕入管理の「出品CSV生成」（仕入データ／ネット仕入とも）保存成功後、SKU付き行を ASIN＋仕入れ日±3日で購入台帳と突合し `mark_amazon_registered`。購入一覧の通常表示から外れ「SKU登録済み」へ。関連: `hit_amasearch_match.register_purchases_from_listing_rows`／`listing_mixin.export_listing_csv`。単体 `test_hit_amasearch_match` OK。**反映は HIRIO 再起動**（購入一覧UIは :8790 再起動＋F5）。  
**2026-11-29（ネット仕入一覧の保持）:** 再起動してもネット仕入一覧を残す。出品CSV作成後にクリアするか確認。クリア／オールクリアで消える。関連: `inventory_work_snapshot.save_session_records`。**HIRIO 再起動済**。  
**2026-11-29（仕入れ日＝メルカリ購入日時）:** スタンバイ→ネット仕入へ送るとき、`evidence_purchase_datetime`（無ければ取引画面OCR）を仕入れ日にする。台帳の `at`（入力日）は使わない。**HIRIO 再起動済**。  
**2026-11-29（Web証憑3枚＋古物メタ取込）:** スタンバイ送信時と行の編集オープン時（空欄のみ）に Web 証憑をネット仕入行へ載せる。拡張は出品者・購入日時・商品IDも送る。関連: `hit_standby.apply_web_evidence_to_inventory_row`／`row_edit_dialog._fill_web_evidence_if_empty`／拡張 1.0.9。**HIRIO 再起動済**（撮影メタは :8790＋エージェント＋拡張）。  
**2026-11-29（Webスタンバイ取込先の修正）:** Web送信キューが非表示の「旧仕入管理」ネット仕入へ入っていた。取込は画面の「仕入管理」(dev_mode) 側だけにする。関連: `widget._should_drain_standby_queue`。**HIRIO 再起動済**。  
**2026-11-29（スタンバイ送済の再送）:** デスクトップスタンバイで送済でもチェック→再送可。関連: `standby_dialog.py`／`hit_standby.unmark_imported`／`widget.drain_standby_send_queue`。**反映は HIRIO 再起動**。  
**2026-11-29（証憑キューは:8790担当）:** 購入一覧の証憑撮影は状況画面ワーカーへ移管。ネット仕入側の drain は無効化（二重起動防止）。情報撮影ボタン自体は従来どおり。**反映は :8790 再起動**（HIRIO再起動は任意）。  
**2026-11-28（情報撮影 SHOP=2／CSV関所）:** メルカリSHOPは商品ページ2枚のみ（拡張 **1.0.8** `skip_transaction`）。個人は従来3枚。撮影成功で購入台帳へ証憑OK同期。出品CSVは未登録の対応購入が検品／証憑不足なら**その行だけ除外**。`normalize_mercari_item_url` が shops URL対応。関連: `mercari_capture_mixin.py`／`mercari_evidence_capture.py`／`listing_mixin.py`／拡張 `background.js`。**反映は HIRIO 再起動**＋ chrome://extensions で拡張再読み込み。  
**2026-11-26（スタンバイ AI判定 ON/OFF）:** 左上に「AI判定ON」チェック。OFFで Keepa／Gemini の自動・手動判定を停止（状態「AIオフ」）。設定は shared 側。**反映は HIRIO 再起動**。  
**2026-11-26（スタンバイ TP0〜TP3・失敗・再判定）:** 右ペインに TP0〜TP3。失敗は一覧「失敗」＋理由。再度判定ボタン（`--token`）。送信時に TP1〜3 も仕入行へ。`purchase_to_inventory_row` が tp1〜3 引数対応。試験 `test_hit_standby.py` 等 OK。**反映は HIRIO 再起動**（AI消化は watcher 側）。  
**2026-11-26（スマホ・スタンバイキュー自動取込）:** Web `:8790/standby` が書いた `shared/hit_standby_send_queue.jsonl` を、ネット仕入タブが起動時＋約5秒ごとに `drain_all` → `append_single_purchase_row`。スタンバイダイアログを開く直前／閉じた後も drain。実装: `ui/inventory/widget.py`（本番 online・非devのみ）。試験: `tests/test_hit_standby_queue.py` 2件 OK。**反映は HIRIO 再起動**。  
**2026-11-25（電脳仕入れ・TP0〜TP3 引き継ぎ）:** 仕入れ確認の TP をスタンバイ→ネット仕入一覧→仕入DBへ渡す。  
- `hit_standby.purchase_to_inventory_row` が `TP0`〜`TP3` を行へ載せる  
- ネット仕入の隠し列＋DB保存列に TP を追加  
- 仕入DB保存時の hirio.db upsert に `tp0`〜`tp3`  
- **反映は HIRIO 再起動**（:8789 再起動＋仕入れ確認 F5）  
**2026-11-25（電脳仕入れ・月別30日刻み引き継ぎ）:** 仕入れ確認で保存した `ladder_enabled`／`ladder_rules`／`repricing_enabled` をスタンバイ→ネット仕入一覧→仕入DBへ渡す。  
- `hit_standby.purchase_to_inventory_row` が台帳の月別を行へ載せる  
- ネット仕入の隠し列＋DB保存列に `ladder_*`／`repricing_enabled`  
- 仕入DB保存時に `purchase_history_db`（hirio.db）へ月別も upsert  
- **反映は HIRIO 再起動**（:8789 も再起動＋仕入れ確認 F5）  
**2026-11-21（スタンバイ拡張＋届くまでKeepa→AI）:** ネット仕入「スタンバイ」を強化。  
- **最大化**／**削除**／**選**チェック送信／**3／6／9・TP0**（送信時コメント先頭＋行）  
- **AIは即時不要**: 仕入れ確定で `ai_plan_status=pending`。届くまでの数日で Keepa **本取得**→Gemini→台帳へ（自動で仕入一覧へは送らない）  
- 定時: `HIRIO_purchase_ai_plan`（6時間ごと）。手動: スタンバイ「準備中を今すぐ消化」または `watcher\process_purchase_ai_plans.cmd`  
- 状態表示: 準備中／判定済／送済。「提案を反映」で入力欄へ  
- 実装: `standby_dialog.py` / `hit_standby.py` / `shared/hit_snapshot.py`（pending・patch）／`watcher/process_purchase_ai_plans.py`  
- 試験: `test_hit_standby.py` OK。Keepa本取得＋AI 2件実機OK（tokens消費1件ずつ）  
**反映は HIRIO 再起動** → ネット仕入 → スタンバイ。タスク登録済。  

**2026-11-21（電脳仕入れのコンディション説明引き継ぎ）:** `hit_standby.purchase_to_inventory_row` が台帳の `condition_note` → 一覧の「コンディション説明」へ。アマサーチCSV突合（`hit_amasearch_match`）でも空欄なら同じ文を埋める。電脳リサーチ v0.3.9 用。**反映は HIRIO 再起動**。  
**2026-11-20（商品撮影・型番OCR候補）:** ルート商品撮影（`/route/{web_id}/photos`）に「型番を撮る」を追加。箱・本体ラベルを Gemini OCR → 撮影候補の **商品名（タイトル）に型番が含まれる** ものを候補表示。1件なら自動選択。短すぎる型番は除外（watcher と同方針）。型番が取れず JAN だけ読めた場合は既存 JAN 照合へフォールバック。  
- API: `POST /api/route/{web_id}/model-ocr`  
- 実装: `route_web/model_ocr.py` / `route_purchases.lookup_photo_model` / `app.py` / `static/route_photos.html`  
- キー: `watcher/.env` または `store-cam/.env` の `GEMINI_API_KEY`（値札OCRとは別プロンプト）  
- 試験: `python -m unittest route_web.test_model_ocr_match -v`（6件 OK）  
- 仕様追記: `docs/specs/field_route_web_spec.md`  
**反映はルートWeb再起動**＋スマホ再読み込み。実機の型番写真確認は未。  

**2026-11-20（行の編集・コンディション変更）:** 仕入データ／ネット仕入の「行の編集」でコンディションを **プルダウン選択**（手入力も可）に変更。間違い修正用。選択肢は `CONDITION_OPTIONS`（新品／新品(新品)／中古各ランク／コレクター／再生品）。説明呼び出し用の `_get_condition_key` も `新品(新品)` 等を認識。関連: `row_edit_dialog.py` / `support.py` / `listing_mixin.py`。試験 `test_inventory_row_edit_evidence_panel.py`（コンディション変更含む）OK。**反映は HIRIO 再起動**。  

**2026-11-16（商品画像を SKU 付きファイル名に）:** 仕入CSVの撮影候補だけで撮る（仕入管理未処理）ときも `{仮SKU}_1.jpg` にする。保存APIはSKU未送信でも候補／JAN／ASINから仮SKUを解決。候補読込時もSKU空ならTMPを補う。本SKU確定時はファイル名を付け替え（本SKU→TMPは拒否）。ルート日付変更でSKU名を壊さない。関連: `route_web/product_images.py` / `app.py` / `date_rename.py` / `services/online_box.py` / `hit_amasearch_match.py`。試験 `test_product_images_sku.py` 等 OK。**反映はルートWeb再起動**＋HIRIO再起動。  

**2026-11-15（仕入CSV→撮影候補自動）:** `仕入CSV` のアマサーチ仕入れ済み／StockList、または箱直下の出品CSVを検知し、`photo_candidates.json` を自動生成。**複数CSVは合算**（同一ASIN等は本SKU優先で1件に）。HIRIOのDB保存前でもスマホ撮影可。SKU空は `TMP-YYYYMMDD-NNN` 仮付け。画像名は（2026-11-16以降）SKU付き優先。一覧／箱オープン時に同期。関連: `online_box.py` / `online_sync.py` / `route_purchases.py`。**反映はルートWeb再起動**。  

**2026-12-01（撮影リスト・メルカリ1枚目サムネ）:** JANなし／候補一覧の `image_url` を **メルカリ出品の1枚目優先**に変更。`shared/listing_thumb_enrich.py` が hit_purchases＋`hit_snapshots` を突合（SKU→ASIN+仕入額/日付）。ルートWebは `/hit-media` を配信。無いときだけ従来の Amazon メイン画像。サムネ 72px。関連: `route_web/app.py` / `route_photos.html`。unittest `shared/test_listing_thumb_enrich.py` 4件 OK。**フリマ20261130** で 13/13 付与・画像 HTTP 200 確認。**反映はルートWeb再起動済**＋スマホ再読み込み。  

**2026-11-15（撮影リスト・Amazonメイン画像）:** `/api/route/.../purchases` と JAN読取候補に `image_url` を付与（`shared/asin_image_cache.py`・ディスクキャッシュ）。`route_photos.html` でタイトル横にサムネ表示。初回は ASIN 単位で SP-API `get_catalog_item(images)`、以降はキャッシュ。**反映はルートWeb再起動**＋スマホ再読み込み。unittest `shared/test_asin_image_cache.py` 3件 OK。  

**2026-11-13（ネット仕入・撮影候補の Cond.）:** 長いコンディション説明（conditionNote）を出さず、短い Cond.（中古(良い) 等）だけ表示。11／13箱を再生成済み。関連: `online_box.py` / `route_purchases.py`。スマホは箱を開き直し。  

**2026-11-13（ネット仕入・撮影候補の文字化け修正）:** 出品CSVが CP932 なのに UTF-8 で読んで候補が文字化けしていた。自動判定で読み直し、11／13箱の候補を再生成済み。関連: `online_box.py`。スマホは箱を開き直し。  

**2026-11-13（ネット仕入・撮影候補の日付箱紐付け）:** DB保存後の撮影候補が `last_box` 1つだけへ寄る不具合を修正。SKU先頭／仕入れ日の `YYYYMMDD` ごとに `フリマYYYYMMDD` へ書き出す。出品CSV保存の初期フォルダも日付箱優先。箱選択CSV取込で `last_box` を更新。既存の `フリマ20261111`／`フリマ20261113` は出品CSVから候補を再生成済み。関連: `online_box.py` / `workflow_mixin.py` / `listing_mixin.py`。**反映は HIRIO 再起動**＋ルートWeb再起動（スマホは箱を開き直し）。  

**2026-11-02（行編集・コンディション説明）:** コンディション説明欄を複数行表示（折り返し）に変更。保存・出品時は従来どおり1行。欠品・詳細チェック＋その他詳細があるときは「呼び出し」で AI が組み合わせ生成（その他詳細があれば欠品チェックありでも AI）。反映は **HIRIO 再起動**。関連: `row_edit_dialog.py`。

**2026-11-02（CSV突合・登録済みでもURL再入力）:** Amazon登録済みの購入でも、同じCSVを再取込すれば出品URLを何度でも埋める。画像の二重保存はしない。反映は **HIRIO 再起動**。関連: `hit_amasearch_match.py`。

**2026-11-02（ネット仕入・一括情報撮影）:** ファイル操作エリアに「情報撮影」ボタンを復活。出品URLがある全行を Chrome で撮影し、フリマ仕入証憑へ保存（行選択の有無に関係なく全件。既存証憑は上書きしない）。行の編集内の情報撮影と同じ仕組み。反映は **HIRIO 再起動**。関連: `widget.py` / `mercari_capture_mixin.py`。

**2026-11-02（アマサーチCSV統合）:** ネット仕入の CSV 取込後、購入一覧（`hit_purchases.jsonl`）と **同一ASIN・日付±3日** で突合。

1. 出品URLが空の行へ購入側メルカリURLを自動入力
2. 購入側で「画像を使用する」ONなら、採用画像をネット仕入箱の `商品画像/` へ `YYYY-MM-DD-NET-item-NN.jpg` で保存（`route.json` の product_files にも ASIN 付きで追記）
3. 突合した購入を Amazon登録済みにし、状況画面の購入一覧ではカード全体を暗く表示
4. スタンバイ送信候補からは登録済みを除外

箱の決定: 取込CSVが `箱/仕入CSV/` 配下ならその箱、なければ `last_box`。  
主なファイル: `services/hit_amasearch_match.py` / `ui/inventory/csv_import_mixin.py` / `services/hit_standby.py`  
テスト: `tests/test_hit_amasearch_match.py`（5件）／`tests/test_hit_standby_registered.py`（1件）OK。  
**反映は HIRIO 再起動**＋状況画面（:8790）再起動。実機確認は未。

**2026-11-02（実機確認OK）:** 仕入DB行削除の巻き込み復旧・SKUの MERCARI 欠落・情報撮影の応答改善をユーザー確認済み。コードを `feature/sp-api` へ commit / push。

**2026-10-31（仕入DB行削除の巻き込み）:** `_row_id` が多数行で重複していたため、1行削除で同じIDの別商品まで消えていた（例: 12件選択相当で242件消失）。削除をSKU基準に変更し、読み込み時にIDを一意化。消失分はスナップショット1269（1612件）から復旧スナップを作成済み → **仕入DB再読込**。**2026-11-02 実機で復旧確認済み。**

主なファイル: `python/desktop/ui/product/purchase_edit_mixin.py` / `purchase_table_mixin.py`

**2026-10-31（ネット仕入SKU・MERCARI欠落）:** 仕入チャネルが「メルカリ」なのにSKUが `20261031-3500-6P-001` のようになり `MERCARI` が入らない。原因は店舗マスタに「メルカリ」が誤登録されており、フリマコード（接頭辞 MERCARI）より先に使われ、日本語がSKU整形で消えていたこと。名称一致のフリマ／ECを店舗より優先するよう修正。**2026-11-02 実機OK。**

主なファイル: `python/desktop/database/store_db.py` / `python/desktop/tests/test_resolve_supplier_for_sku.py`

**2026-10-31（ネット仕入・情報撮影の応答改善）:** 仕入管理 → ネット仕入 → 行の編集で、出品URL入力後の「情報撮影」が不安定だった件を修正。

症状: Chrome側の撮影が終わったあと「撮影しました」まで数分かかる／ダイアログが白く固まる。

原因:
1. 撮影後にフル画面PNG×3の GCS 同期アップロードとフル解像度 OCR を待ってから完了ダイアログを出していた
2. 行の編集でフル解像度画像をメモリに載せ、あわせて一覧テーブル全体を再描画していた

対応:
1. 先にローカル保存し、GCSは最大約45秒・OCRは縮小＋最大約60秒（超えたら待たず完了）
2. 証憑サムネは縮小デコード。行の編集から撮ったときは一覧の全再描画をしない
3. 拡張 **1.0.7**: JPEG撮影・白画面なら1回撮り直し

反映: **HIRIO 再起動** ＋ chrome://extensions で「HIRIO メルカリ撮影」を再読み込み。**2026-11-02 実機OK。**

主なファイル: `python/desktop/ui/inventory/mercari_capture_mixin.py` / `flea_evidence_panel.py` / `mercari_capture_extension/background.js` / `manifest.json`

**2026-10-28（レシート／保証書の撮影分離）:** 店舗ルートWebで「レシートを撮る」と「保証書を撮る」を分離。保証書は `レシート画像/YYYY-MM-DD-war-CODE-NN.jpg`。証憑管理の種別判定はファイル名 `-war-` を最優先し、新形式レシート名は OCR で保証書扱いにしない。ルートWeb再起動済み。スマホは再読み込み、HIRIOデスクトップは再起動。

主なファイル: `route_web/receipts.py` / `route_web/app.py` / `route_web/static/route.html` / `desktop/ui/receipt/support.py` / `table_mixin.py` / `rename_mixin.py` / `linkage_mixin.py`

**2026-10-28（Discord購入 Cond.→スタンバイ）:** 購入台帳の Cond. をネット仕入行の「コンディション」に渡す（旧レコードは従来どおり「中古(良い)」）。反映は **HIRIO 再起動**。

主なファイル: `python/desktop/services/hit_standby.py` / `python/desktop/tests/test_hit_standby.py`

**2026-10-28（ルート時刻Web・店舗名タップでMaps案内）:** 巡回画面の店舗名をタップすると、現在地→その店の Google マップ車案内が開く。座標は GET 時に店舗マスタから補完（既存ルートも作り直し不要）。無い店は住所→店名の順。新規 `route.json` にも座標があれば保存。ルートWeb再起動済み。スマホは画面を再読み込み。

主なファイル: `route_web/static/route.html` / `route_web/store_notes_sync.py` / `route_web/schema.py` / `route_web/app.py`

**2026-10-28（BOOKOFF PLUS→BO／仁戸名店ダブルネーム）:**  
原因: BO対応パターンが `BOOKOFF SUPER BAZAAR` / `BOOK OFF` 等だけで、`BOOKOFF PLUS` が未一致→その他用 `EN` に流れていた。  
対応（本番 `hirio.db`）:
1. チェーン店コードマッピング BO に `BOOKOFF PLUS` と `BOOKOFF` を追加
2. PLUS 16店を `EN-02`〜`EN-18` → `BO-32`〜`BO-47` に付け直し
3. **千葉仁戸名店だけ** 新表記 `BO-43`、旧 `EN-13` を `supplier_code` に残す（既存仕入SKU・レシート照合用）。`get_store_by_code("EN-13")` / `resolve_supplier_for_sku("EN-13")` で同一店舗に解決  
店舗一覧は再読み込み（必要なら HIRIO 再起動）。コード変更なし（データのみ）。

**2026-10-27（画像管理・1枚目チェック初期OFF）:** JANグループ1枚目の「登録しない」チェックの初期値を **OFF（登録する）** に変更。バーコード写真だけ除外したいとき手動／一括でON。反映には **HIRIO 再起動**。

主なファイル: `python/desktop/ui/image_manager/tree_mixin.py` / `python/desktop/ui/image_manager/widget.py`

**2026-10-26（設定画面・Discord通知の実機確認）:** 詳細設定の行潰れと Webhook テスト送信（`hit_actions` 未検出）を修正。ユーザー実機で **潰れ改善・テスト送信成功** を確認済み。shared は上へ辿って `hit_actions.py` を探す（無ければ `requests` 直送）。詳細設定は `QScrollArea`＋最小高さ維持。

主なファイル: `python/desktop/ui/settings_widget.py` / `python/desktop/services/reprice_discord_notify.py`

**2026-10-26（価格改定 Discord 通知）:** 無人ジョブ（追従・週次）の完了／一部失敗／エラーを Discord Webhook へ1通通知。設定 → 詳細設定 → 「価格改定 Discord 通知」で URL 入力・表示切替・テスト送信。空なら送らない。dry-run / smoke は送らない。QSettings キー `reprice/discord_webhook_url`。試験: `python/desktop/tests/test_reprice_discord_notify.py`（ALL OK）。

主なファイル: `python/desktop/services/reprice_discord_notify.py` / `python/desktop/scripts/run_sp_api_reprice_job.py` / `python/desktop/ui/settings_widget.py` / `python/desktop/utils/settings_helper.py`

**2026-10-26（Feeds一括価格送信）:** 価格反映の既定を Listings PATCH 連打から **`JSON_LISTINGS_FEED`** に切替。計算・追従帯排他はそのまま。失敗SKUは PATCH フォールバック。CLI に `--transport feed|patch`（既定 feed）。

- shared: `create_feed_document` / `upload_feed_document` / `create_feed` / `wait_feed_done` / `submit_json_listings_feed`（ネット切れは数回リトライ）
- sedori: `build_json_listings_price_feed` / `parse_listings_feed_result` / `apply_price_patches(transport=...)`
- 単体: shared `test_sp_api_client_reprice.py` 12件 OK。sedori の Feed 組み立て・結果パース・feed+patch フォールバックテスト OK（pytest 未導入のため関数直接実行）
- 実機: SKU `20251220-used1-014` → 3364、`feedId=656189020752`、`transport=feed`、success 1 / failed 0（フォールバック無し）
- 追従全件PATCHは3回とも完走済み（239/239・224/224・225/225、いずれも失敗0・`end code=0`）

主なファイル: `C:\HIRIO\shared\sp_api_client.py` / `python/desktop/services/sp_api_reprice.py` / `python/desktop/scripts/run_sp_api_reprice_job.py` / `python/desktop/services/sp_api_follow_reprice.py`

**2026-10-26（ルート撮影SKU単位＋とりあえず撮影）:** 同JANの別SKUが、1点の撮影終了でまとめて「撮影済み」になっていた。完了・画像不要・再撮影・撮影済み一覧のキーを **SKU優先**（無ければJAN→ASIN）に変更。写真保存時もSKUを書く。あわせて、ルート／商品リストなしで写真だけ残す「とりあえず撮影」を追加（`/quick-photos`、保存先 `D:\せどり総合\中古画像一時\日付\`）。ルート一覧ホームから入れる。ルートWeb再起動済み。スマホは画面を再読み込み。試験: `python/route_web/test_product_images_sku.py`（同JAN2SKUで1点だけ確定）。

主なファイル: `route_web/product_images.py` / `route_web/app.py` / `route_web/quick_photos.py` / `static/route_photos.html` / `static/route_photos_done.html` / `static/quick_photos.html` / `static/index.html`。

**2026-10-26（FBA受領日と朝の同期）:** 毎朝9時のタスク `HIRIO_sp_api_daily_sync`（サインイン中だけ、打ち切り8時間）。ログは `python/desktop/logs/sp_api_daily_sync.log`。手動実行は `python\desktop\scripts\run_sp_api_daily_sync_job.py`。

- 出品日は、倉庫に残っている個数の一番古い受領日。自己発送・在庫0・受領の合計が現在庫より少ないSKUは上書きしない。空または出品可能だけ販売中にする。
- 出品レポートの「在庫数」はFBAだと空。倉庫数は `GET_FBA_MYI_UNSUPPRESSED_INVENTORY_DATA` の `afn-warehouse-quantity`。10/26 15:25 時点で在庫あり 415 SKU。
- 旧受領レポート `GET_FBA_FULFILLMENT_INVENTORY_RECEIPTS_DATA` は Amazon が拒否（report type 2607）。代わりに在庫台帳 `GET_LEDGER_DETAIL_VIEW_DATA`（`eventType=Receipts`）。このロールは Amazon Fulfillment。古いリフレッシュトークンでは 403。新しいトークンで 10/26 15:24 に一覧が通った。
- 初回は過去約18か月を月ごと。結果は `python/desktop/logs/fba_receipts_cache.json`。10/26 は 2025-05-04〜2026-04-30 の 1,976件まで保存し、2026-05 の作成で 429（QuotaExceeded）。途中まででは出品日を書かない（新しい受領が欠けると日付が古くずれる）。`covered_through` は `2026-04-30`。明日9時は続きから取る。作成間隔は約75秒。429 のときは待って少数回だけやり直す。
- 同じ朝に、注文は直近2日、返品は直近14日。個数が仕入数以上なら販売済み、残があれば一部販売済み。販売がすべて全額返金のときだけ仕入を `refunded`（表示「返金」）。一部返金は返金総額だけ。販売DBは返金総額が0でない行を赤文字（黄背景は外した）。反映は **HIRIO再起動**。
- 10/26 の実行で、販売の追加と「販売済み」「返金」への更新は入っている。財務イベントAPIは未接続で、返金金額の新規取込は販売価格からの推定のまま。
- 価格改定の経過日数は、仕入DBの出品日があればそれを使う。空なら今までどおりSKU先頭の日付。週次と追従の両方。

主なファイル: `services/sp_api_receipt_date.py` / `services/sp_api_sales_sync.py` / `scripts/run_sp_api_daily_sync_job.py` / `scripts/install_sp_api_reprice_tasks.ps1`（`-DailySyncOnly` なら日次タスクだけ。全実行は追従の次回時刻をずらす）。テストは `tests/test_sp_api_receipt_date.py` と `tests/test_sp_api_sales_sync.py`（pytest は未導入。`PYTHONPATH=python` で関数を直接実行して通過）。

**2026-10-26（追従の全件）:** 件数上限なしの1回目は 10/26 1:11 に 239/239、失敗0、`end code=0`。2回目は 7:13 に 224/224、失敗0。3回目は 14:17開始→**17:14完了**で 225/225、失敗0、`end code=0`。条件達成後に Feeds 一括を実装済み（本節先頭）。

**2026-10-25（SP-API無人価格改定）:** 当時は SKU ごとの Listings PATCH。追従タスクが `--max-patch 1` で `20251220-used1-014` → **3448**（10-24 06:26 / 10-25 06:22 / 10-25 14:26。失敗0）。Seller Central の販売価格も 3448 で目視確認済み。HIRIO 画面の 3364 は 3-6-9 プレビュー（週次は追従帯を送らない）。法人価格 3452 は未更新のことがある。週次3-6-9は 10-25 04:00 に対象7件・変更0。出品レポート待ちは安定化済み（直近90分のDONE再利用、進行中は新規作成せず待つ、作成1回再試行、タイムアウト後DONE再利用、ログは状態変化＋約1分ごと、待ち上限30分）。コードは `feature/sp-api` `4b098b0`、shared `e9de1fb` まで push 済み。**現在の書き込み既定は Feeds**（本節先頭）。

**2026-10-25（件数上限を外した）:** `--max-patch 1` だと先頭の1件しか送らず、同じSKUが繰り返される。追従・週次とも上限なしで、変わったSKUを先頭から順に全部 PATCH する。1件あたり数十秒あるので、追従250件前後なら数時間になり得る。タスクの打ち切りは4時間から8時間に延ばした。次回の追従は今日 22:17、週次は 11/1 4:00。サインイン中だけ動く。

**2026-10-25（売り切り）:** 6ルールの271–300日と301–330日をアクション「売り切り」にした。この期間の6ルール商品は、日曜の週次で330日までに最終500円へ1段ずつ下がる。仕入値や赤線では止めない。500円以下にはしない。331–360日は「維持」。最終価格はルール画面の「売り切り最終価格(円)」。追従（8時間）はこの期間を送らない。3ルールと9ルールは今まで通り。反映は **HIRIO再起動** 後に設定画面で確認。週次ジョブはJSONを直接読むので、次の日曜4時からこのルールで動く。

**次に実装:** 明日9時の日次同期が受領の続きを取り切り、出品日が入ったことをログで確認する。無人ジョブの次回追従／週次が `--transport feed` で完走するかログ（`feedId` / summary）を見る。通信が悪い日は `--transport patch` で切り戻し可。

**2026-10-23（デスクトップ常時起動）:** 本体GUIに番人が無かったため、放置や夜の再起動失敗で落ちたままになっていた。`python/desktop/watch_hirio_desktop.ps1` を追加し、タスク `HIRIO_desktop`（ログオン／起動／5分）を登録済み。落ちたら約20秒周期で `start_hirio.bat` を起こす。夜の再起動中は `logs/nightly_restart.busy` があるあいだ（最大15分）触らない。意図的に止めたいときは `pause_desktop_watchdog.cmd`（`desktop.paused`）。再開は `resume_desktop_watchdog.cmd`。夜の再起動は待ちタイムアウト・起動確認・失敗時の busy 解除を強化。`hirio_boot_recover` の番人一覧にも desktop を追加（watcher 側）。反映は **いまの HIRIO を一度閉じて開き直す**（番人は既に稼働中）。ログ: `python/desktop/logs/desktop_watchdog.log` / `nightly_restart.log`。

**2026-10-21（ネット仕入・スタンバイ）:** 仕入管理 → ネット仕入に「スタンバイ」ボタン。Discord審査通過の候補（`C:\HIRIO\shared\hit_purchases.jsonl` ＋画像スナップショット）を一覧表示。購入入力済みを「仕入一覧に送る」でネット仕入一覧へ追加（出品CSV生成と同じ列）。未購入は表示のみ。送済は `hit_purchases_imported.jsonl` で記録。関連: `services/hit_standby.py` / `ui/inventory/standby_dialog.py` / `widget.py`。反映は **HIRIO 再起動**。Web一覧は従来どおり `:8790/purchases`。  
**2026-10-21（スタンバイ選択バグ）:** 開いた直後に詳細を消してしまい、同じ行をクリックしても「仕入一覧に送る」が押せなかった。選択／クリックで詳細を更新するよう修正。反映は **HIRIO 再起動**。  
**2026-10-23（スタンバイ一覧）:** 未購入は出さない。購入済みにチェックを付けて複数まとめて「仕入一覧に送る」。未送信の全選択／チェック解除あり。反映は **HIRIO 再起動**。

**2026-10-20（コンディション説明・1行化）:** Amazon は改行が反映されないため、仕入管理「コンディション説明」の各スタイル／詳細説明／呼び出し／AI生成／保存／出品CSV／SP-API 連携をすべて1行に統一。旧・段落保存分も表示・保存時に空白へ潰す。反映は **HIRIO 再起動**。既存テンプレはタブを開いて「保存」すると1行で書き直される。

**2026-10-18（画像撮影リスト）:** 時刻・撮影の商品リストは商品名とJANだけだった。コンディションとSKUも出す。撮影済みの一覧も同じ。仕入を保存した一覧の「コンディション」を使い、無いときは仕入データのメモか番号から名前にする。ネット仕入で候補ファイルにコンディションが無くても、同じSKUの一覧から補う。2026-10-18 にルートWeb（`:8792`）を再起動済み。スマホは画面を再読み込みする。

**2026-10-17（ルート日付）:** 時刻・撮影のWebに「日付」を追加。変えて確認すると、仕入帳の箱フォルダ、Excel、レシート、商品画像、日付の入ったCSV、ルート保険の同じ箱、`route.json` の日付とファイル名が新しい日付になる。画面のURL（web_id）はそのまま。反映は **ルートWeb再起動**（`:8792`。番人 `python\route_web\watch.ps1`）。仕入データのルート情報は、付け替え後の箱を「ルート箱から取込」で開き直す。一覧の仕入れ日は変わらない。

**2026-10-17（SKU・ECコード）:** SKU生成は店舗マスタとフリマコードだけを見ていた。設定 → 店舗コード設定 → ECコードに「オフモール」があっても「仕入先コードが見つからない」と出ていた。仕入チャネルの名称・コード・短縮名をECコードと照合し、SKUには短縮名（例: `OFM`）を入れる。反映は **HIRIO 再起動**のあと、もう一度「SKU生成」。

**2026-10-16（API接続テスト）:** 画面下が「FastAPIサーバー起動完了」でも、設定の接続テストが失敗していた。起動時に一度 `/health` が成功したあとも表示は緑のまま残り、その後サーバーがログ出力で止まるとテストだけ失敗する。デスクトップから起動する API はログを `python/logs/api_server.log` へ書き、自動リロードを切る。終了時は子プロセスも止める。失敗時のダイアログには、タイムアウトなどの本当の理由を出す。反映は **HIRIO を完全に終了して起動し直す**。

**2026-10-12（ネット仕入・単品仕入）:** 出品URLがメルカリなら画像を3枚取り込む。取り込んだ3枚は画面下に表示（クリックで開く）。下段に出品URL・ASIN・仕入れ価格・販売予定価格を固定し、上の欄と同じ内容になる。ASINは SP-API で商品名・JAN・販売手数料・FBA配送料。価格で利益を自動計算。「保存」はネット仕入一覧へ足し、画面は開いたまま次の1件を入れる。反映は **HIRIO 再起動**。

**2026-10-12（スマホ撮影・ASIN紐付け）:** 撮影・巡回の「JANなし」で選んだ、JANが空の商品の写真が、画像管理のスキャンで JAN不明になっていた。スキャンは `ASIN: …` を残す。反映は **HIRIO 再起動**。スマホ側が古いプロセスのままならルートWebも再起動。

**2026-10-12（TOP・ネット仕入の画像未登録）:** TOPの未実装タスクに、出品CSVまで終わって画像登録がまだのネット仕入を出す。箱名は `フリマ20261007` のように日付がうしろ。表示例は `2026-10-07　ネット仕入 フリマ20261007　画像　未実装です。` Amazon用ファイルを書くと画像チェックが付き、行は消える。反映は **HIRIO 再起動**のあと TOP の「更新」。

**2026-10-12（画像管理・仕入候補）:** JAN不明の写真を仕入DBへ付けるとき、最初は撮影日の過去31日と先7日を表示する。「過去呼び込み」で過去をさらに約1か月ずつ広げる。JANが空の行はASINで紐付け、左の一覧も `ASIN: …` にまとめる。反映は **HIRIO 再起動**。

**2026-10-10（古物台帳・ネット仕入）:** ネット仕入の「古物台帳生成」でフリマの取込一覧を表示する。出品URL・伝票番号・受取都道府県を台帳へ保存し、空のフリマ行は仕入データから埋める（受取都道府県がそれでも空なら東京都）。一括登録で同じSKUがすでにあるときは「上書きする」か「スキップする」。反映は **HIRIO 再起動**。

**2026-10-08（情報撮影・最小化／受取都道府県）:** 情報撮影が終わると、使っていたChromeを最小化する。拡張 **1.0.6**。ネット仕入で受取都道府県が空の行は「東京都」を入れる（行の編集を開いたときと、DB保存のとき）。設定画面は未作成。値の置き場所は `online_purchase/receive_prefecture`（空なら東京都）。反映は **HIRIO 再起動**＋ chrome://extensions で拡張再読み込み。

**2026-10-08（仕入一覧スナップ）:** 仕入データ／ネット仕入の補助ボタンに「スナップ保存」「スナップ呼出」。いまの一覧を名前つきで保存し、あとから丸ごと置き換え、またはうしろへ追加できる。タブごとに別保存（混ざらない）。ストック保存（出品まとめ用）とは別。反映には **HIRIO 再起動**。

**2026-10-07（情報撮影・ユーザー名）:** 取引IDは取れるがユーザー名が空になる件を修正。拡張が取引画面の DOM から出品者名を送る。OCRは「よう本人確認済」のように名前とバッジが同一行でも切り出す。拡張 **1.0.5**。反映は **HIRIO 再起動**＋ chrome://extensions で拡張再読み込み。

**2026-10-07（情報撮影・最大化／速度）:** 真正の全画面（F11相当）はやめ、ウィンドウの**最大化**（タイトルバー等の外周が残る）で撮る。ページ待ち・ショット間待ちを少し短縮。反映は拡張の再読み込み。

**2026-10-07（CSV取込・追記）:** 仕入データ／ネット仕入の「CSV取込」は、既存一覧があるとき消さず末尾へ追記。ダイアログでCSVを複数選択可。「ルート箱からCSV取込」も追記。入れ直すときは先に「クリア」。反映には **HIRIO 再起動**。

**2026-10-07（詳細説明・カスタム無制限）:** 仕入管理「コンディション説明＞詳細説明」で、上段欠品3種は固定のまま、下段カスタムを「行を追加／選択行を削除」で件数無制限に増減できる。行の編集・単品仕入の「欠品・詳細」チェックも保存件数に追従。反映には **HIRIO 再起動**。

**2026-10-07（ネット仕入・情報撮影）:** 撮影前に画像読み込み待ちを追加。ウィンドウが全画面でなければ一時的に全画面にして撮る（終了後は元に戻す）。拡張機能 **1.0.3** を chrome://extensions で再読み込み。反映には **HIRIO 再起動**＋拡張の再読み込み。

**2026-10-07（ネット仕入・情報撮影・配置）:** 「情報撮影」をメインから「行の編集」へ移動。既存証憑は上書きしない（空枠だけ保存）。

**2026-10-07（ネット仕入・行の編集）:** 「出品URL」を「仕入れ日」の直前へ移動（必須入力を上に）。表の列順は変更なし。反映には **HIRIO 再起動**。

**2026-10-07（画像管理・1枚目チェック一括切替）:** 左のJANグループに「1枚目チェックをすべてON／OFF」ボタンを追加。各グループ1枚目の登録可否チェックを1クリックで一括切替。反映には **HIRIO 再起動**。（初期ON→OFF は 2026-10-27）

**2026-10-07（画像管理・ASIN紐付け）:** 仕入DBに JAN が無くても ASIN（または SKU）で画像を紐付けできる。画像DBに `asin` 列を追加。左ツリーは ASIN グループを `ASIN: XXXX` と表示。ルートWebの ASIN のみ写真も画像DBへ種まき。反映には **HIRIO 再起動**（ルート撮影も使うならルートWebも再起動）。

**2026-10-06（ルート地図・件数表示／名前変更）:** 左パネルに「ルート数／所属店舗数／未所属店舗数」を表示。「ルート名変更」ボタンで編集中ルートの名前を変更可能。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・線ホバー／選択連動）:** ルート線にマウスを乗せると「ルート名（○店）」とダブルクリック案内を表示。線をダブルクリックすると左のルート一覧でそのルートが青ハイライトされ、見える位置までスクロール。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・範囲囲み安定化）:** 「範囲で囲む」で点線がすぐ消え／「認識できませんでした」になる不具合を修正。マウス追跡強化、点列は title 同期渡し＋`JSON.stringify` バックアップ（`runJavaScript` のオブジェクト変換失敗対策）、小さすぎ判定緩和、店舗0件時も囲みを残す。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・フリーハンド範囲登録）:** 「範囲で囲む」でフリーハンド囲み→内側の店を抽出（併設はまとめて）→スタート／ゴールをクリック→近傍順で仮並び登録。微調整は訪問順序選択。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・ルート新規登録）:** ルートエリアに「ルート新規登録」。名前入力後、地図クリックで店舗を所属登録（クリック順＝訪問順）。他ルートの店は移動で外し、未所属も登録可。再クリックで未所属へ。「登録終了」でモード終了。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・DB削除後もズーム維持）:** 地図ポップアップの「DBから削除」「個別削除」のあと、地図が全体表示へ戻らない（いま見ていた位置・ズームのまま）。反映には **HIRIO 再起動**。

**2026-10-06（ルート地図・店舗エリアからルート外し）:** 左の店舗リストで店を選び「ルートから外す」（右クリック／Deleteキーも可）で、編集中ルートのグループから外せる。店舗自体はDBに残る。反映には **HIRIO 再起動**。

**2026-10-05（ルート地図・併設の個別削除）:** ハードオフ系ピンのポップアップで、併設一覧の各店ごとに「削除」できる。誤登録の1店だけDBから消せる（他の併設は残る）。まとめて消すときは「全店をDBから削除」。反映には **HIRIO 再起動**。

**2026-10-05（ルート地図・訪問順選択で未選択をスキップ）:** 「地図上で訪問順序選択」でクリックしなかったルート登録店は、店舗エリアのチェックが**自動でOFF**（スキップ＝地図グレー＋最後尾から点線）。選んだ店はチェックONのまま先頭に並ぶ。反映には **HIRIO 再起動**。

**2026-10-05（ルート地図・地図からルート選択／解除）:** 店舗ピンまたはルート線の**ダブルクリック**で編集ルートを選択（左パネルのルート名ダブルクリックと同じ）。「ルート選択解除」は編集選択だけ外し、**地図の位置・ズームはそのまま**（全体図へ自動ズームしない。初回タブ表示時のみ全体フィット）。反映には **HIRIO 再起動**。

**2026-10-05（ルート地図・併設ピン統合／訪問順選択）:** 別ルートでも同一付近の HA/HO/OF は地図上で1ピンにまとめる（例: 船橋習志野台の HA-11+HO と HA-60）。「地図上で訪問順序選択」中は**編集中ルートの既存ラインだけ消し**、クリック順の線だけ伸ばす（他ルートの線は残す）。反映には **HIRIO 再起動**。

**2026-10-05（ルート地図・ハードオフ併設確認）:** 店舗マスタ「ルート地図」のハードオフ系ピンに、(1) Google Places で未登録の併設（HA/HO/OF）を自動検索、(2) 候補からそのまま併設店舗登録、(3) 「併設確認済み」チェック（`stores.collocation_checked`）、(4) ピン上の緑✓と凡例表示を追加。未確認かつ不足ブランドがあるピンを開くと自動検索（セッションキャッシュあり）。手動「併設を自動確認」でも再検索可。反映には **HIRIO 再起動**。

**2026-10-05（TWSバッテリー検品）:** ルートWeb（`:8792`）に `C:\HIRIO\tws-battery-check` を `/tws` で静的配信。履歴APIは `/api/tws-battery/*`（SQLite は `tws-battery-check/data/inspections.db`）。撮影・巡回トップにリンク追加。スマホは `https://houseserver.tail0a340c.ts.net/tws/`。詳細は [`tws-battery-check/PROGRESS.md`](../../tws-battery-check/PROGRESS.md)。反映はルートWeb再起動（実施済み）。

**2026-10-04（ルート地図・周回編集／WEBテンプレ）:** 訪問チェックOFF＝行かない（地図iconグレー＋最後尾から薄い点線）。状態は `stores.template_include`（ルート登録の出力チェックと同義）。店舗選択でicon拡大、編集中ルートにスタート／ゴール。訪問順序反転。地図上で訪問順序選択（クリックで順に接続、再クリック解除、戻る／進む／保存）。ルート選択解除で全体マップ。店舗エリアから **WEBテンプレート作成**（最大化可・左右分割・開いた時点でGoogleマップ表示・画面内で訪問順反転可・設定の Maps APIキーで Embed）。反映には **HIRIO 再起動**。

**2026-10-04（ルート地図・左パネル／訪問順）:** 店舗マスタ「ルート地図」の左をダークテーマ（白文字）に統一。ルート一覧・店舗（編集中）・タグ絞り込みを CollapsibleSection＋縦スプリッタにし、畳むとヘッダー高さだけになり余りを他パネルへ配分。左右幅・左3段の高さはドラッグ変更し `QSettings` に保存（畳み状態も記憶）。チェックは枠クリックのみ表示オン／オフ、ルート名ダブルクリックで店舗リスト表示＋地図 fitBounds。店舗リストをドラッグ並べ替え→「訪問順序保存」で `stores.display_order` と最新 `route_summaries` の `store_visit_details.visit_order` を更新し、地図の線順も再描画。反映には **HIRIO 再起動**。

**2026-10-04（店舗マスタ・テキスト貼り付け）:** 店舗一覧の操作に「テキスト貼り付け」を追加。店名を1行ずつ貼ると CSV（Takeout）インポートと同じ処理で未登録店を追加（Mapsで住所・電話・座標、店舗コード自動採番、重複スキップ、HA/HO/OF併設は同ルートへ）。併設のホビーオフ等がハードオフと住所・電話が同じでも別店舗になるよう重複判定を修正。反映には **HIRIO 再起動**。足りないホビーオフは再貼り付けで追加できる（既存ハードオフはスキップ）。

**2026-10-03（巡回Web・店舗備考＋自動保存）:** 撮影・巡回の各店舗カードに、IN/OUT・仕入点数の下へ「備考」を追加。Webテンプレート作成時に店舗マスタ（店舗一覧）の備考を `route.json` の `stores[].notes` として載せ、画面に表示する。スマホで備考を変えて保存（自動保存含む）すると、店舗マスタ `stores.notes`（と custom_fields.notes）も上書き同期。入力フィールドは debounce 約0.7秒で自動 PUT（画面は再描画せずフォーカス維持）。反映には **ルートWeb（:8792）の再起動**。

**2026-10-03（ネット仕入箱）:** 店舗の仕入帳ルートとは別に、ネット仕入用の日付箱を作る（`仕入CSV`／`商品画像`／`証憑スクショ`）。`box_kind=online`・`route_code=NET` の `route.json` を書き、route_web に登録する。ネット仕入の **DB保存** 後に撮影候補（`photo_candidates.json`）を箱へ書き、スマホは既存 https（`https://houseserver.tail0a340c.ts.net/`）の商品撮影画面で撮る（ホームページにネット箱セクション）。証憑専用ボタンは付けない。CSV取込は `仕入CSV/` 内の **任意 `*.csv`**（`StockList_*.csv` 以外のアマサーチ出力も可）。

**2026-10-03（SKU全文編集・即反映）:** 仕入行の編集で SKU 全体を直せる（販売済みはロック）。反映時に仕入DB・商品DB・古物台帳の SKU を同時更新。SKUが変わったときは仕入一覧を `force_full` で再描画し、古物台帳タブも開いていれば再読込（再起動不要）。反映には **一度 HIRIO（と必要ならルートWeb）を再起動**してこのコードを載せる。

**2026-09-27（商品撮影）:** 新品などで写真が不要な商品は、リストを長押しして「画像不要にしますか？」ではいを選ぶと、撮影済みへ「画像不要」バッジ付きで移る。このルートの商品が残らなければ、撮影は終わり。撮影済みの画像不要をタップすると、リストに戻せる。反映にはルートWebの再起動。

**2026-09-26（商品撮影）:** JAN付きの写真は、撮影終了前でも保存と同時に画像DBへ書く。すでに撮った分も画像DBへ入れた。https は Tailscale Serve で有効。スマホは Tailscale をオンにして `https://houseserver.tail0a340c.ts.net/` を開くと、カメラを開いたまま続けて撮れる。縦持ちのまま、保存される写真は中央の横長（4:3）だけ。`http://houseserver:8792` は1枚ずつ。操作は Windows ユーザー hide に戻した。

**2026-09-26（商品撮影・画面）:** 候補は仕入DBの最新スナップショット。撮影終了は商品を選ぶと押せる（写真が1枚あると緑）。押すと選択が外れ、その商品は「撮影済み」ページへ移り、選ぶ一覧からは消える。撮影済みをタップすると「再撮影しますか？」と聞き、はいなら写真を消して選び直す画面に戻る。選んだ商品のボタンは緑になる。JANが仕入DBに無い商品は ASIN で写真を紐付ける。反映にはルートWebの再起動。

**2026-09-26（Notion）:** 仕様書ページへの追記はやめる。開くだけでトークン消費が大きい。方針と進捗は `C:\HIRIO\PROGRESS.md` とこのファイル、`docs/specs/` に書く。

**2026-09-26（整理）:** 枝 `feature/sp-api` に push 済み。`244a26a` 欠品チェック時は詳細説明の文だけ。`6d423f8` ルート保険（Excel と空の仕入CSVだけ。仕入帳は上げない）。手元の残りは、HIRIO を一度閉じて開くこと、ドライブの同期を `D:\せどり総合\店舗せどり仕入リスト入れ\ルート保険` だけにすること。ネット仕入の SKU に `MERCARI` や `YAAU` を入れるときは、設定のフリマコードで名称を仕入先（メルカリ、ヤフオク）に合わせ、接頭辞にその文字を書く。

**2026-09-25（欠品チェック時の説明）:** 行の編集で「取説欠品」などにチェックを入れて「コンディション説明呼び出し」を押すと、良い・非常に良い・可のテンプレートは足さない。詳細説明に保存した文だけを入れる。チェックが無いときは、これまでどおりコンディションのテンプレート。反映には HIRIO を一度閉じてもう一度開く。

**2026-09-25（ルート保険）:** 仕入帳はドライブに上げない（約23GB）。Webテンプレ作成時に Excel と空の `仕入CSV` だけ `D:\せどり総合\店舗せどり仕入リスト入れ\ルート保険\日付＋ルート名` へコピーする。ドライブアプリはこのフォルダだけミラーリングする。帰宅後のルート箱取込は、仕入帳の箱を選ぶとルート保険側の新しい CSV と Excel を読む。反映には HIRIO を一度閉じてもう一度開く。rclone は送らない。

**2026-09-25（行の編集のユーザー名）:** OKを押すと、画像がある行は OCR がもう一度走り、その完了通知がユーザー名を上書きしていた。`row_edit_dialog.py` の OK では通知を切ってから読み、空欄だけ埋める。配送表示に「サイズ」「厚さ」「重さ」「kg以内」「cm以内」を追加し、「サイズ:厚さ7cm以内重さ2kg以内」はユーザー名にしない。反映には HIRIO を一度閉じてもう一度開く。

**2026-09-25（夜の再起動が戻らない）:** 9/25 3:00 の再起動は記録上実行済みだが、朝から本体が落ちたまま。`nightly_restart_done=2026-09-25`。待ちの PowerShell が HIRIO と同じコンソールに付いていて、終了で一緒に消えていた。`schedule_relaunch_after_exit` を `DETACHED_PROCESS` で切り離し、`python/desktop/logs/nightly_restart.log` に結果を残す。反映には、いま開いている HIRIO を一度閉じてもう一度開く。バックアップ先 `Z:\HIRIObackup` は現在見えていない（最終成功は 9/23 16:31）。

**2026-09-23（情報撮影）:** ネット仕入の「情報撮影」は、いま開いているログイン済みChromeでメルカリを3枚撮る。拡張 `python/desktop/mercari_capture_extension`（表示名「HIRIO メルカリ撮影」1.0.2）を一度読み込む。撮影はゆっくり。サムネはダブルクリックで拡大。ユーザー名は「ゆうパケットプラスでお届け」などを飛ばす。行の編集で直したユーザー名・取引ID・出品URLは、OKを押しても空欄のときだけ画像の読み取りで埋める。反映には HIRIO 再起動。拡張の中身を変えたあとは chrome://extensions で再読み込み。ヤフオクは未対応。

**2026-09-23（仕入チャネル）:** ネット仕入の仕入チャネルは、CSVの「仕入れ先」から入れる。コメントは見ない。反映には HIRIO 再起動。

**2026-09-23（夜の再起動）:** データバックアップで「毎日、夜中に一度終了して起動し直す」を追加。初期値は毎日 03:00（その時刻から3時間、PCが起きていれば1回）。終了時バックアップがオンなら、閉じるときに ZIP を作ってから起動し直す。反映には HIRIO 再起動。

**2026-09-23（ストック）:** 仕入データとネット仕入の「統合保存／統合読込」を「ストック保存／ストック読込」に変更。保存はルート名＋仕入一覧＋ルート情報。読込は商品を選んで、いま開いている一覧のうしろに追加する（ルート情報は上書きしない）。反映には HIRIO 再起動。

**2026-09-23（ネット仕入のCSV）:** ネット仕入タブに「ルート箱からCSV取込」。仕入CSVだけ読み、ルート情報・画像・レシートは開かない。店舗の仕入データタブの「ルート箱から取込」はそのまま。反映には HIRIO 再起動。

**2026-09-23（ルート箱取込）:** 仕入データの「ルート箱から取込」でルート情報も開く。時刻・メモ・高速代・仕入点数がある `route.json` を優先。店名だけの JSON や空の JSON は Excel のルートテンプレを開く。反映には HIRIO 再起動が必要。

**2026-09-23（ルート一覧の番人）:** `:8792` が落ちたら `python/route_web/watch.ps1` が約15秒で起動し直す。タスク `HIRIO_route_web`（ログオン時・起動2分後・5分おき）。再起動後は watcher の `HIRIO_boot_recover` もこの番人を起こす。`houseserver` は IPv6 が先に返るので、待ち受けは IPv4 と IPv6 の両方。ホーム画面アイコンは `static/icon.png`（表示名「ルート巡回」）。ログ `python/route_web/logs/route_web_watchdog.log`。

**2026-09-23（先読み・撮影分離）:** 巡回Webは時刻とレシートだけ。商品撮影は `/route/{web_id}/photos`（仕入保存後）。「事前処理」はレシートをリネームせずOCRし、2回目は読み直さない。ルート箱取込は、入力がある `route.json` を Excel より優先する。確定した商品JANは画像DBに先に書き、スキャンはバーコードを読まない。サンドボックス `20260919鎌倉ルートサンドボックス` で、本番鎌倉ルートをコピーして確認（本番フォルダは未変更）。仕入の保存とプライスター送信は自動テストしていない。

**2026-09-22（rclone安定化）:** Drive は Google Drive デスクトップの常時同期不要。Webテンプレ作成後に **バックグラウンドで `rclone copy`**（mkdir 省略・フォルダは copy が作る）。GUI から rclone を探す（WinGet Links／フルパス）。地図埋め込み失敗時は「ブラウザで開く」案内。ホワイトアウト対策済。`config/rclone_route_drive.json` はローカルのみ（gitignore）。

**2026-09-22（現場ルートWeb）:** CSV は Drive 直送が正。Webテンプレで **Excel 同時生成**＋**rclone で Drive 上に箱作成**（未設定時スキップ）。1.5b 見送り。枝 `feature/sp-api`。仕様 [`field_route_web_spec.md`](docs/specs/field_route_web_spec.md)。

**2026-09-22（証憑OCR）:** ミニPCで全件OCRを実機確認。一覧に10件前後が載り、BOOK OFF 等は日付・合計まで入る。Tesseract は動作。日本語レシートは精度が低い行あり（Gemini API 設定で改善可）。一括マッチング以降はユーザー確認済み。

**2026-09-21 夜（証憑OCR）:** 全件OCRが処理せず完了していた。ミニPCに Tesseract 本体と日本語データが無く、失敗を黙って飛ばしていた。導入して開始前点検を入れた。

**方針転換（2026-09-21）:** このリポジトリの**実装をミニPCに置き、開発も日常運用もここで行う。**  
理由: `C:\HIRIO` にある watcher / store-cam / judgment / shared などの資産を、同じワークスペースで使いながらシームレスに進めるため。全体Web化の完了は待たない。

**2026-09-21 夜（画像管理）:** スキャンのJAN照合・複数選択・仕入DB候補紐付けを直した。**中央で選んだ画像だけ**別商品へ付け替える。反映には HIRIO 再起動が必要。

- ブランチ: **`feature/sp-api`**（旧作業枝 `feature/route-web-template` はマージ済・同コミット）
- 起動: `start_hirio.bat` または `.venv\Scripts\python.exe python\desktop\main.py`
- ルート時刻Web: 番人 `python\route_web\watch.ps1`（`:8792`。落ちたら起動し直す）。手動は `start_route_web.bat`
- Python: 3.13.15 / venv はこのマシンで作り直し済み
- FastAPI: デスクトップ起動時に自動起動（失敗しても仕入画面は動く）

---

## 2026-10-26 ルート撮影をSKU単位にし、とりあえず撮影を追加

同JANの商品が複数あるとき、1点の「撮影終了」や「画像不要」で、同じJANの別点までリストから消えていた。完了判定がJAN優先だったため。あわせて、仕入リストに載せる前でも中古写真だけ先に残したい場面用の簡易画面を追加した。

### 動き

1. 写真保存・撮影終了・画像不要・再撮影・撮影済み一覧は **SKU** で1点を特定する（SKUが無いときだけJAN→ASIN）
2. 以前JANだけで確定した古い記録は、互換のためJANキーでも「済み」と見る
3. ホームページに「とりあえず撮影」を追加。`/quick-photos` でカメラ／アルバムから送ると `D:\せどり総合\中古画像一時\YYYY-MM-DD\` に保存
4. メモ（任意）はファイル名に入る。ルートやJANは不要

### 追加・変更

| 何 | 場所 |
|----|------|
| SKUキー・確定／不要／破棄 | `python/route_web/product_images.py` |
| API（skuフォーム／ConfirmBody） | `python/route_web/app.py` |
| 撮影画面 | `python/route_web/static/route_photos.html` |
| 撮影済み画面 | `python/route_web/static/route_photos_done.html` |
| とりあえず撮影 | `python/route_web/quick_photos.py` / `static/quick_photos.html` |
| ホーム導線 | `python/route_web/static/index.html` |
| 試験 | `python/route_web/test_product_images_sku.py` |

### 確認

- 同JAN・別SKUの仮データで、1点だけ確定してもう1点の未確定が残ること
- `http://127.0.0.1:8792/health` と `/quick-photos` が 200。テスト送信で日付フォルダへJPEG保存

### 次の一手

スマホを再読み込みし、同JANの2点で1点だけ撮影終了してもう1点が残るか、とりあえず撮影が中古画像一時に入るかを見る。

---

## 2026-10-18 画像撮影のリストにコンディションとSKU

時刻・撮影の「画像撮影」で商品を選ぶリストは、商品名とJAN（またはASIN）だけだった。どれを撮るか見分けやすいよう、コンディションとSKUも出す。

### 動き

1. リストの1行目は商品名とJANまたはASIN
2. 2行目はコンディションとSKU
3. 3行目はルート名と日付
4. JANありの候補、JANなしの商品一覧、選んだあとの表示、撮影済み一覧が同じ並び
5. コンディションは、仕入を保存した一覧の「コンディション」列。空なら仕入データのメモ、それも空なら番号（1〜11）を画面と同じ名前にする
6. ネット仕入の候補ファイルにコンディションが無いときは、同じSKUの最新一覧から補う

### 追加・変更

| 何 | 場所 |
|----|------|
| リストの文言 | `python/route_web/static/route_photos.html` |
| 撮影済みの文言 | `python/route_web/static/route_photos_done.html` |
| 仕入行へコンディションを載せる | `python/route_web/route_purchases.py` |
| 撮影済みAPI | `python/route_web/app.py` |
| ネット仕入の候補 | `python/desktop/services/online_box.py` |
| 試験 | `python/desktop/tests/test_online_box.py` の `test_photo_candidate_keeps_condition_and_sku` |

### 確認

- 仮の仕入行で、SKU・JAN・コンディション「中古(非常に良い)」が候補に残ること、番号3が「中古(良い)」になることを確認
- 2026-10-18 にルートWebを再起動し、`http://127.0.0.1:8792/health` が 200

### 次の一手

スマホの画像撮影を再読み込みし、リストの2行目にコンディションとSKUが出るか見る。

---

## 2026-10-17 ルート日付を変えると保存ファイル名も付いてくる

仕入データのルート時間は、ルート箱の `route.json` に入っている。日付を間違えたとき、時刻・撮影のWebから直せる。確認ダイアログのあと、日付の入った名前をまとめて付け替える。

### 動き

1. 時刻・撮影の「全体」の一番上に「日付」がある。変えると確認が出る
2. 仕入帳の箱フォルダ名（先頭または末尾の `YYYYMMDD`）を新しい日付にする
3. 箱の中の Excel・レシート・商品画像・日付の入った CSV・`prep_status.json` などの日付も付け替える
4. `route.json` の `route_date` と、中に書いてあるファイル名を新しい日付にする
5. ルート保険に同じ名前の箱があれば、同じように付け替える
6. Excel の1行目が「日付」なら、そのセルも新しい日付にする
7. 画面のアドレス（web_id）は変えない。index.json のフォルダパスだけ新しい箱を指す
8. 変更先に同じ名前のフォルダやファイルがすでにあるときは、何も変えずにエラーを出す

変わるのはパソコン上の仕入帳の箱とルート保険。Googleドライブへすでにコピーしたファイルは、この操作では名前が変わらない。仕入一覧の「仕入れ日」列も変わらない。

### 追加・変更

| 何 | 場所 |
|----|------|
| 日付の付け替え | `python/route_web/date_rename.py` |
| 保存API | `python/route_web/app.py` |
| index のフォルダパス更新 | `python/route_web/registry.py` |
| 時刻画面の日付入力 | `python/route_web/static/route.html` |
| 試験 | `python/desktop/tests/test_route_date_rename.py` |

### 確認

- 仮の箱 `20261016千葉幕張習志野ルート` で、レシート・商品画像・CSV・Excel・prep_status・ルート保険を `20261017` に付け替え、JAN は変わらないことを確認
- 画面はルートWeb再起動後。時刻画面で日付を変え、箱のフォルダ名と画像ファイル名が変わるか

### 次の一手

ルートWebを再起動し、対象ルートの時刻画面を開き直す。日付を変えたあと、仕入データは新しいフォルダ名で「ルート箱から取込」する。

---

## 2026-10-17 ネット仕入のSKUがECコードを見る

設定の店舗コード設定 → ECコードにオフモール（コード `OFM`、名称 `オフモール`）を入れても、SKU生成は「オフモール」を店舗マスタから探して警告していた。

### 動き

1. SKU生成の仕入先解決は、実店舗 → 電脳店舗 → フリマコード → ECコードの順
2. 仕入チャネルが「オフモール」、またはコード・短縮名と一致すれば、SKUの仕入先部分は短縮名（無ければコード）
3. 「電脳:オフモール」のようにコロンのうしろの名称でも同じ
4. 見つからないときの案内は、店舗マスタに加えてECコード／フリマコードを見るよう変えた

### 追加・変更

| 何 | 場所 |
|----|------|
| ECコードの照合 | `python/desktop/database/store_db.py` の `resolve_supplier_for_sku` |
| 警告文 | `python/desktop/ui/inventory/listing_mixin.py` |
| 試験 | `python/desktop/tests/test_resolve_supplier_for_sku.py` |

### 確認

- 名称「オフモール」が短縮名 `OFM` になること、コードと短縮名が違うときは短縮名になること、JAN相当の数字は触らないことを仮DBで確認
- 画面は HIRIO 再起動後。ネット仕入で「SKU生成」を押し、警告が出ず短縮名が入るか

### 次の一手

HIRIOを再起動し、オフモールの行でSKU生成する。すでに入っているSKUは、そのときに作り直される。

---

## 2026-10-16 API接続テストが「起動完了」のまま失敗する

設定の「接続テスト」は `http://localhost:8000/health` が 200 を返すかを見ている。画面下の「起動完了」は、起動した瞬間に一度応答した記録で、その後止まっても緑のままになる。

### 原因

デスクトップが FastAPI を起動するとき、ログの受け口（標準出力）を開いたまま、誰も読んでいなかった。ログが溜まるとサーバー本体がそこで止まり、ポート 8000 は開いたまま `/health` がタイムアウトする。接続テストは失敗理由を捨てて「接続失敗」とだけ出していた。

確認時、PID が 8000 で待ち受けているのに `http://127.0.0.1:8000/health` と `http://localhost:8000/health` の両方がタイムアウトした。止まっていたプロセスは終了済み。

### 動き

1. アプリから起動する API は、ログを `python/logs/api_server.log` へ書く（このファイルは `*.log` で Git 対象外）
2. アプリから起動するときは自動リロードを切る（環境変数 `HIRIO_API_RELOAD=0`）。自分で `python app.py` したときは、これまでどおりリロードする
3. アプリを閉じるとき、Windows では `taskkill /T` で子プロセスも止める。ポート 8000 を掴んだまま残さない
4. 接続テストは `127.0.0.1` を先に試し、プロキシは通さない。失敗したときはタイムアウトなどの文言をダイアログに出す

### 追加・変更

| 何 | 場所 |
|----|------|
| ログをファイルへ書く／子プロセスも止める | `python/desktop/ui/main_window.py` |
| アプリ起動時はリロードしない | `python/app.py` |
| 接続先の順番と、失敗理由の保持 | `python/desktop/api/client.py` |
| 失敗ダイアログに本当の理由を出す | `python/desktop/utils/api_test_helper.py` |
| 試験 | `python/desktop/tests/test_api_health_urls.py` |

### 確認

- 試験関数を直接実行し、localhost は `127.0.0.1` を先に試すこと、タイムアウト時の説明に再起動案内があることを確認
- `HIRIO_API_RELOAD=0` で `app.py` を起動し、`/health` が `{"status":"ok"}` を返すこと、続けて localhost へ 15 回問い合わせてすべて 200 になることを確認。確認後そのプロセスは停止し、ポート 8000 は空けた
- 画面は、いま開いている HIRIO を完全に終了して起動し直し、設定の「接続テスト」が成功するか

### 次の一手

HIRIO を完全終了して起動し直し、設定タブの「接続テスト」を押す。まだ失敗するときは、ダイアログのエラー内容と `python/logs/api_server.log` の末尾を見る。

---

## 2026-10-12 ネット仕入・単品仕入（SP-APIと画像3枚）

仕入管理のネット仕入で「単品仕入」を開いたときの入力画面。仕入データタブの単品仕入は、これまでどおり Keepa と手数料OCRのまま。

### 動き

1. 出品URLにメルカリのアドレスを入れると、情報撮影と同じように画像を3枚取り込む（ヤフオクは未対応）。取り込んだ3枚は画面の下に出る。クリックするとその画像を開く。「画像を3枚取り込む」は下段の出品URLの右
2. 下段に出品URL・ASIN・仕入れ価格・販売予定価格を固定。上の入力欄と同じ内容で、どちらを変えても両方変わる
3. ASINを入れると SP-API で商品名と JAN を取る。販売予定価格が入っていれば、販売手数料と FBA配送料も取る
4. 販売予定価格と仕入れ価格が変わると、損益分岐点・見込み利益・利益率・ROI をその場で計算する（在庫保管手数料は含めない。一覧と同じ式）。計算結果は下段に出る
5. 「保存」でネット仕入一覧のうしろに1件足す。画面は閉じず、次の商品を続けて入力できる
6. 「FBA料金シミュレーターを開く」と「貼り付けOCRで手数料読込」は、この画面では出さない

保存先は別リストにせず、ネット仕入一覧へ直接足す。出品CSV・古物台帳・商品撮影が、この一覧を見ているため。あとからまとめて出したい分は、これまでどおりストック保存を使う。

### 追加・変更

| 何 | 場所 |
|----|------|
| 入力画面 | `python/desktop/ui/inventory/single_purchase_dialog.py` |
| 一覧へ1件追加 | `python/desktop/ui/inventory/widget.py` |
| SP-APIの読み取り | `python/desktop/services/single_purchase_sp_api.py` |
| 画像3枚（失敗時に画面を戻す） | `python/desktop/ui/inventory/mercari_capture_mixin.py` |
| 試験 | `python/desktop/tests/test_single_purchase_sp_api.py` |

### 確認

- 通信なしで、カタログから商品名とJAN、手数料応答から販売手数料とFBA配送料が分かれることを確認
- 画面は HIRIO 再起動後。ネット仕入の単品仕入で、メルカリURL → 画像3枚、ASIN → 商品名、価格 → 利益、保存で一覧に足るか

---

## 2026-10-12 スマホ撮影の写真を ASIN で画像管理へ

撮影・巡回の「JANなし」で商品を選ぶと、スマホは JAN が空なら ASIN を写真に書いている。画像管理のスキャンは、数字の JAN だけを「もう付いている」とみなし、`asin:…` を捨ててバーコードを読み直していた。商品写真にはバーコードが無いので、JAN不明（未紐付け）になっていた。

### 動き

1. 画像管理でスキャンする前に、その箱の `route.json` から JAN / ASIN を画像DBへ写す
2. すでに ASIN が付いている写真は、バーコードを読み直さない
3. パスの表記が違っても、同じファイルの ASIN を戻す
4. JAN不明として保存し直すとき、付いている ASIN は消さない

### 追加・変更

| 何 | 場所 |
|----|------|
| ASIN をスキャンで残す | `python/desktop/services/image_service.py` |
| スキャン前に route.json を読む | `python/desktop/ui/image_manager/scan_mixin.py` |
| 箱フォルダの見つけ方 | `python/desktop/services/route_product_seed.py` |
| 試験 | `python/desktop/tests/test_image_asin_link.py` |

### 確認

- 一時フォルダの写真に ASIN だけを付け、スキャンがバーコードを読まず `asin:B08XYZ1234` のままになることを確認
- 画面は HIRIO 再起動後。撮影・巡回で JAN が無い商品を選び、画像管理でその箱の「商品画像」をスキャンすると左が `ASIN: …` になるか

---

## 2026-10-12 TOP・ネット仕入の画像未登録

店舗ルートの未完了だけが未実装タスクに出ていた。ネット仕入の箱はルートサマリーに残らないことが多く、出品CSVが済んでも TOP に出なかった。

### 動き

1. ネット仕入れリストの箱で、ファイル名に「出品」がある CSV を探す（例: `20261007_出品用CSV.csv`）
2. その箱をルートサマリーへ残す（ルートコード `NET`、表示名は箱フォルダ名）
3. TOP には `日付　ネット仕入 箱名　画像　未実装です。` と出す。証憑は出さない
4. 出品CSV生成をネット仕入で保存したときも、同じ箱に出品完了を付ける
5. 画像登録で Amazon 用ファイルを書くと、これまでの画像チェックが付き、TOP から消える

### 追加・変更

| 何 | 場所 |
|----|------|
| 箱の検出とサマリー追加 | `python/desktop/services/online_purchase_progress.py` |
| TOP の出し分け | `python/desktop/services/top_dashboard_service.py` |
| 出品CSV保存時 | `python/desktop/ui/inventory/listing_mixin.py` |
| 箱フォルダ名（日付がうしろ） | `python/desktop/utils/route_utils.py` |
| 試験 | `python/desktop/tests/test_online_purchase_progress.py` |

### 確認

- 一時フォルダに `フリマ20261007/仕入CSV/20261007_出品用CSV.csv` を置き、未実装タスクが「画像」だけになることを確認
- 画像チェックを付けると、その行が消えることを確認
- 画面は HIRIO 再起動後、TOP の「更新」で実在の箱が出るか見る

---

## 2026-10-12 画像管理・仕入候補の期間とASIN紐付け

JAN不明の写真を「仕入DB候補紐付け」するとき、候補が撮影日の前後7日だけだった。

### 動き

1. 最初の一覧は、撮影日の過去31日と先7日
2. 「過去呼び込み」を押すたびに、過去をさらに31日広げる。いちばん古い仕入まで届くとボタンは押せなくなる
3. 1か月以内に候補が無くても、仕入データがあればダイアログは開く。そこから過去呼び込みができる
4. JANが空でASINがある行は、ASINで紐付ける。JAN不明の写真は左の一覧が `ASIN: …` になる
5. すでに別のJANが付いているグループを付け替えるときだけ、グループ更新の確認を出す

### 追加・変更

| 何 | 場所 |
|----|------|
| 過去／先の日数 | `python/desktop/ui/product/purchase_edit_mixin.py` |
| 候補ダイアログ・過去呼び込み | `python/desktop/ui/image_manager/support.py` |
| 紐付けとASINグループ移動 | `python/desktop/ui/image_manager/purchase_link_mixin.py` |
| 試験 | `python/desktop/tests/test_purchase_candidates_merge.py` / `test_image_asin_link.py` |

### 確認

- 日付の窓は一時データで確認（過去31日に入り、62日では8月1日は出ず、93日で出る）
- 画面は HIRIO 再起動後。JAN不明の写真で候補が約1か月分か、「過去呼び込み」でさらに前が出るか
- JANが空の行を選ぶと ASIN で付き、左が `ASIN: …` になるか

---

## 2026-10-10 ネット仕入から古物台帳

### 動き

1. 相手区分が「フリマ」のときも、取込プレビュー（ネット仕入リスト）を表示する
2. 一括登録で出品URL・伝票番号・受取都道府県を `ledger_entries` に保存する
3. 閲覧・出力を開くと、空のフリマ行は仕入DBの最新スナップショット（と開いている仕入一覧）から同じSKUで埋める。受取都道府県が空なら既定（東京都）
4. 同じSKUがすでに台帳にある一括登録は確認する。上書きする＝既存行を更新（新規行は作らない）。スキップする＝そのSKUは変更しない。空SKUと「未実装」は対象外
5. 行の詳細編集でも出品URL・伝票番号・受取都道府県を直せる

### 追加・変更

| 何 | 場所 |
|----|------|
| 一覧表示・保存・重複確認 | `python/desktop/ui/antique_widget.py` |
| 台帳の列 | `python/desktop/database/ledger_db.py` |
| 詳細編集 | `python/desktop/ui/ledger_entry_edit_dialog.py` |
| 試験 | `python/desktop/tests/test_ledger_update_entry.py` |

### 確認

- 台帳DBへの保存とSKU照合は一時DBで確認
- 画面は HIRIO 再起動後に、古物台帳の閲覧・出力で出品URLと受取都道府県が出るか見る
- 同じSKUの再登録は、上書きとスキップの両方が選べるか見る

---

## 2026-10-08 情報撮影後の最小化と受取都道府県

### 動き

1. 情報撮影の全ジョブが終わったあと（失敗で終わったときも含む）、撮影に使った Chrome を最小化する
2. ネット仕入の「行の編集」で受取都道府県が空なら「東京都」を入れる（手入力済みは上書きしない）
3. DB保存のときも、ネット仕入で空なら同じ既定を書く
4. 設定欄はまだ無い。あとで `online_purchase/receive_prefecture` に値を書けばそちらを使う

### 追加・変更

| 何 | 場所 |
|----|------|
| 最小化 | `mercari_capture_extension/background.js`（1.0.6） |
| 既定の都道府県 | `utils/settings_helper.py` の `get_default_receive_prefecture` |
| 行の編集 | `ui/inventory/row_edit_dialog.py` |
| DB保存 | `ui/inventory/persistence_mixin.py` |

### 確認（実機）

1. HIRIO 再起動
2. chrome://extensions で「HIRIO メルカリ撮影」を再読み込み（1.0.6）
3. 情報撮影のあと Chrome が最小化されるか
4. 行の編集の受取都道府県が空なら東京都になるか

---

## 2026-10-08 仕入一覧の作業スナップショット

CSVを何本か足した作業中の一覧を、アプリを閉じても戻せるようにする。既存の「ストック保存」は出品をまとめる用なので、そのまま残す。

### 動き

1. 仕入データ／ネット仕入の「スナップ保存」→ 名前（初期値は日時＋件数）→ いまの一覧を保存
2. 「スナップ呼出」→ 一覧から選ぶ → いまの一覧が空ならそのまま表示
3. すでに行があるときは「置き換える」か「うしろに追加」
4. 仕入データとネット仕入は別々（片方の呼出に、もう片方は出ない）
5. ダイアログの「削除」で不要なスナップを消せる。古いものは40件を超えると自動で捨てる

### 追加・変更

| 何 | 場所 |
|----|------|
| 保存先 | `python/desktop/data/inventory_work_snapshots/`（Git対象外） |
| 保存処理 | `python/desktop/services/inventory_work_snapshot.py` |
| 呼出ダイアログ | `python/desktop/ui/inventory/work_snapshot_dialog.py` |
| ボタンと連携 | `widget.py` / `persistence_mixin.py` |
| 試験 | `python/desktop/tests/test_inventory_work_snapshot.py` |

### 確認（実機）

1. HIRIO 再起動
2. ネット仕入で一覧がある状態で「スナップ保存」
3. オールクリアしたあと「スナップ呼出」で同じ行が戻るか
4. 仕入データタブの呼出一覧に、ネット仕入のスナップが出ないか

---

## 2026-10-07 情報撮影・ユーザー名（拡張 1.0.5）

取引IDは入るがユーザー名が空になる。最大化で画面が少し低く、出品者欄がスクショ外になる／OCRで「よう本人確認済」とくっつく、が主因。

### 動き

1. 取引画面撮影前に DOM から出品者名を取得し、結果 JSON の `seller_name` で HIRIO へ送る
2. HIRIO は DOM 名を優先し、無ければ OCR
3. OCR はスキップ文言を除いた残りを名前にする（同一行の本人確認バッジ対策）
4. 「本人確認済」の直前行からも候補を取る

### 追加・変更

| 何 | 場所 |
|----|------|
| DOM取得・結果送信 | `mercari_capture_extension/background.js` |
| 版 1.0.5 | `mercari_capture_extension/manifest.json` |
| hint 反映 | `ui/inventory/mercari_capture_mixin.py` |
| OCR切り出し強化 | `services/flea_market_evidence_ocr.py` |
| 試験 | `tests/test_flea_market_evidence_ocr.py` |

### 確認（実機）

1. HIRIO 再起動
2. chrome://extensions → 「HIRIO メルカリ撮影」再読み込み（1.0.5）
3. 行の編集で情報撮影 → ユーザー名が入るか

---

## 2026-10-07 情報撮影・最大化＋待ち短縮（拡張 1.0.4）

真正の全画面だと外周が消えて操作感が重い、という要望に合わせる。

### 動き

1. 撮影時は Chrome を **最大化**（`state: maximized`）。全画面（`fullscreen`）にはしない
2. もともと全画面だった場合も最大化へ戻してから撮る
3. 終了後は撮影前のウィンドウ状態へ戻す
4. ページ表示待ち・画像待ち・ショット間待ちを少し短縮（白飛び対策は残す）

### 追加・変更

| 何 | 場所 |
|----|------|
| 最大化・待ち時間 | `python/desktop/mercari_capture_extension/background.js` |
| 版（当時） | `manifest.json`（現在は 1.0.5） |

### 確認（実機）

1. 拡張再読み込み後、タイトルバーが残った最大化になるか
2. 3枚撮れるか／以前より少し速いか

---

## 2026-10-07 CSV取込・既存へ追記（複数選択）

これまで CSV 取込のたびに一覧を差し替えていたため、続けて別CSVを読むと前のデータが消えていた。

### 動き

1. 「CSV取込」でファイルを複数選べる
2. すでに一覧があるときは末尾へ追記（仕入データ／ネット仕入とも）
3. 「ルート箱からCSV取込」も同様に追記
4. 消して入れ直すときは先に「クリア」

### 追加・変更

| 何 | 場所 |
|----|------|
| 複数選択＋追記 | `python/desktop/ui/inventory/csv_import_mixin.py` |
| ツールチップ | `python/desktop/ui/inventory/widget.py` |

### 確認（実機）

1. HIRIO 再起動
2. CSV取込 → 別CSVをもう一度取込 → 行が足し算になっているか
3. ダイアログで2ファイル同時選択 → 両方入るか

---

## 2026-10-07 詳細説明タブ・カスタム無制限

これまでカスタムは `custom1`〜`custom3` の3件固定だった。よく使う定番説明を増やしたい要望に合わせ、件数上限を外した。

### 動き

1. 仕入管理 → コンディション説明 → **詳細説明**
2. 上段3行（取説欠品／内箱欠品／取説・内箱欠品）は名称固定のまま
3. **行を追加** でカスタム行を末尾に追加（`custom4`, `custom5`… 件数上限なし）
4. カスタム行を選んで **選択行を削除**（上段3種は削除不可）
5. **保存** で `missing_keywords.json` の `keywords` / `custom_labels` に反映
6. 行の編集・単品仕入の「欠品・詳細」チェックは、保存されたカスタム件数・名称に合わせて表示

### 追加・変更

| 何 | 場所 |
|----|------|
| 行追加／削除UI・動的行 | `python/desktop/ui/condition_template_widget.py` |
| customN ヘルパー／呼び出し | `python/desktop/ui/inventory/support.py` |
| 行編集の動的チェック | `python/desktop/ui/inventory/row_edit_dialog.py` |
| 単品仕入の動的チェック | `python/desktop/ui/inventory/single_purchase_dialog.py` |
| 試験 | `python/desktop/tests/test_custom_detail_templates.py` |

### 確認（実機）

1. HIRIO 再起動
2. 詳細説明で「行を追加」→名称・コメント入力→保存
3. 行の編集を開き、追加した名称のチェックが出るか
4. チェックして「コンディション説明呼び出し」で文が入るか

### 次の一手

1. 上記の実機確認（再起動後）

---

## 2026-10-06 ルート地図・フリーハンド範囲登録（＋安定化）

歪な範囲をペンで囲んで、まとめてルートに入れる。

### 動き

1. 編集中ルート（またはルート新規登録中）で「範囲で囲む」ON
2. ドラッグで囲む → 内側のピンを拾う（併設はメンバー全部）
3. スタート地点をクリック → ゴール地点をクリック
4. スタートから近い順に仮並び（ゴールは最後）→ 所属移動＋訪問順保存
5. 微調整は「地図上で訪問順序選択」

### 不具合と修正（点線がすぐ消える）

- **症状:** 囲んでも点線がすぐ消え、スタート案内が出ず、0件ルートだけ残る
- **原因候補:** マウス追跡不足／長い `document.title` が切れて commit 失敗／描画中のフルHTML再読込
- **修正:** Leaflet `mousemove`/`mouseup`＋document バックアップ、点列は `__HIRIO_LASSO_PENDING` 経由、小さすぎ判定緩和、店舗0件時も囲みを残す、描画中のフル再読込回避

### 追加・変更

| 何 | 場所 |
|----|------|
| フリーハンド描画 | `route_map_widget.py`（Leaflet / `HIRIO_LASSO` / `__HIRIO_LASSO_PENDING`） |
| 点内判定・近傍順 | 同上（`_point_in_polygon` / `_order_groups_nearest_neighbor`） |
| テスト | `test_route_map_collocation_register.py` |

### 確認（実機）

1. HIRIO 再起動
2. ルート編集中に「範囲で囲む」→ **ゆっくり大きく**囲む → 「スタート地点をクリック」と出るか
3. スタート／ゴール → 店舗が並ぶか
4. 併設ピンがまとめて入るか

### 次の一手

1. 上記の実機確認（再起動後）

---

## 2026-10-06 ルート地図・ルート新規登録（地図クリック編成）

2本のルート＋未所属を、地図上でクリックして3本などに組み直せるようにする。

### 動き

1. ルートエリア「ルート新規登録」→ ルート名入力 → `routes` に追加（R###）
2. 地図の店をクリック → そのルートへ所属移動（他ルートからは外す）＋訪問順に追加
3. 未所属も同じ操作で登録
4. 再クリック → 未所属へ戻す（元ルートへは戻さない）
5. 「登録終了」でモード終了（ズーム維持）

### 追加・変更

| 何 | 場所 |
|----|------|
| 新規登録ボタン／登録終了 | `python/desktop/ui/store_master/route_map_widget.py` |
| クリック編成モード | 同上（`_build_route_mode` / `move_store_to_route`） |

### 確認（実機）

1. HIRIO 再起動
2. 「ルート新規登録」→ 名前 → 地図で数店クリック → 店舗エリアに並ぶか
3. 他ルートの店をクリック → 元ルートから外れるか
4. 「登録終了」後もズームが動かないか

### 次の一手

1. 上記の実機確認

---

## 2026-10-06 ルート地図・DB削除後も地図ズームを維持

近くの店を続けて直しているときに、削除のたびに全体図へ飛ばないようにする。

### 動き

1. 「DBから削除」または併設の個別「削除」→ 確認 → 削除
2. 地図の中心・ズームはそのまま（全体表示へ自動で戻らない）

### 追加・変更

| 何 | 場所 |
|----|------|
| 削除後の fit_all をやめる | `python/desktop/ui/store_master/route_map_widget.py` |

### 確認（実機）

1. HIRIO 再起動
2. 地図をあるルート付近に拡大したまま、未所属店を「DBから削除」
3. 視点が動かず、その付近のままか

### 次の一手

1. 上記の実機確認

---

## 2026-10-06 ルート地図・店舗エリアからルート（グループ）外し

店舗リストから、編集中ルートに入れたくない店を外せるようにする。

### 動き

1. ルートをダブルクリックして店舗エリアを開く
2. 店を選んで「ルートから外す」（右クリックメニュー／Deleteキーでも可）
3. 確認後、そのルートのグループから外れる（DBの店舗データは残る）

### 追加・変更

| 何 | 場所 |
|----|------|
| ルートから外すボタン／右クリック／Delete | `python/desktop/ui/store_master/route_map_widget.py` |

### 確認（実機）

1. HIRIO 再起動
2. 店舗エリアで店を選び「ルートから外す」→ リストと地図から消えるか
3. 店舗一覧（マスタ）には店が残っているか

### 次の一手

1. 上記の実機確認

---

## 2026-10-05 ルート地図・併設店舗の個別削除

ハードオフ系の併設ピンで、実在しない1店だけを地図ポップアップから消せるようにする。

### 動き

1. 併設が2店以上のピンを開く → 各店の横に「削除」
2. 「削除」→ 確認ダイアログ → その1店だけDB削除（他の併設は残る）
3. まとめて消すときは「全店をDBから削除」

### 追加・変更

| 何 | 場所 |
|----|------|
| 併設一覧＋個別削除UI | `python/desktop/ui/store_master/route_map_widget.py` |
| `members` 配列（id/code/name） | 同上（`_member_entry_from_store`） |
| `delete_one` アクション | 同上 |

### 確認（実機）

1. HIRIO 再起動
2. H3ピン（例: コーナン港北センター南）を開き、ハードオフだけ「削除」
3. ホビーオフ／オフハウスが残り、ピンが H2 になるか

### 次の一手

1. 上記の実機確認

---

## 2026-10-05 ルート地図・訪問順選択で未選択店を自動スキップ

地図クリックで周回順を決めるとき、選ばなかった店のチェックを手動で外す手間をなくす。

### 動き

1. 「地図上で訪問順序選択」でクリックした店 → 先頭に並び・チェックON（行く）
2. ルートに登録されていてもクリックしなかった店 → 末尾に残り・チェックOFF（スキップ）
3. 保存時はそのチェック状態が `template_include` に反映される

### 追加・変更

| 何 | 場所 |
|----|------|
| 未選択＝チェックOFF | `python/desktop/ui/store_master/route_map_widget.py`（`_rows_for_pick_order`） |
| テスト | `python/desktop/tests/test_route_map_collocation_register.py` |

### 確認（実機）

1. HIRIO 再起動
2. ルートを編集対象にして「地図上で訪問順序選択」
3. 一部の店だけクリック → 未選択店のチェックがOFFになり、地図でグレー／点線になるか

### 次の一手

1. 上記の実機確認

---

## 2026-10-05 ルート地図・地図ダブルクリック選択と選択解除時のズーム維持

地図上からルートを選びやすくし、選択解除で視点が飛ばないようにする。

### 動き

1. 店舗ピン／ルート線をダブルクリック → 編集ルート選択＋店舗一覧＋地図拡大（左パネルと同じ）
2. 「ルート選択解除」→ 編集選択だけ解除。地図の中心・ズームは維持
3. 訪問順序選択中はダブルクリックでのルート切替なし（誤操作防止）

### 追加・変更

| 何 | 場所 |
|----|------|
| ピン／線のダブルクリック | `python/desktop/ui/store_master/route_map_widget.py` |
| 選択解除の fit_all 制御 | 同上（`clear_editing_route_focus`） |

### 確認（実機）

1. HIRIO 再起動
2. 地図のピンまたは線をダブルクリックしてルートが選ばれるか
3. 「ルート選択解除」で画面位置が動かないか

### 次の一手

1. 上記の実機確認

---

## 2026-10-05 ルート地図・クロスルート併設ピン統合と訪問順選択時の線消し

別ルートの同一地点ハードオフ系が H1/H2 に分裂しないようにし、訪問順クリック選択中は編集ルートの線だけ消す。

### 動き

1. 表示中の複数ルートで近接（既定80m）の HA/HO/OF ピンを1つに合流（片方は線用スタブ）
2. 「地図上で訪問順序選択」ON 時: 編集中ルートの既存周回線を非表示。クリックした順だけ線が伸びる
3. 他ルートの線・スキップ点線はそのまま

### 追加・変更

| 何 | 場所 |
|----|------|
| クロスルート併設ピン統合 | `python/desktop/ui/store_master/route_map_widget.py`（`_merge_cross_route_hardoff_markers`） |
| 訪問順選択時の線制御 | 同上（Leaflet `editing_route_code`） |
| テスト | `python/desktop/tests/test_route_map_collocation_register.py` |

### 確認（実機）

1. HIRIO 再起動
2. 船橋習志野台付近で HA-11/HO と HA-60 が1ピン（H3）になるか
3. ルートを編集対象にして「地図上で訪問順序選択」ON → そのルートの線だけ消え、他ルートの線が残るか

### 次の一手

1. 上記の実機確認

---

## 2026-10-05 ルート地図・ハードオフ併設自動確認と確認済み

ハードオフ系ピンで、近くの未登録併設を Google で探し、確認済みを地図上一目で分かるようにする。

### 動き

1. ハードオフ系ピンを開く → 「併設確認済み」チェックと「併設を自動確認」ボタン
2. 未確認かつ HA/HO/OF が不足しているとき、ピンオープンで Places 近傍検索（150m）を1回実行（セッションキャッシュ）
3. 候補の「登録」→ 既存の併設店舗登録ダイアログへ店名・住所・電話・座標をプリフィルして DB 保存
4. 確認済みON → `stores.collocation_checked=1`（併設メンバーまとめて更新）→ ピンに緑✓、凡例に表示

### 追加・変更

| 何 | 場所 |
|----|------|
| DBフラグ・CRUD | `python/desktop/database/store_db.py`（`collocation_checked`） |
| Places 近傍検索 | `python/desktop/services/google_maps_service.py`（`search_nearby_hardoff_collocations`） |
| ポップアップ・✓・ハンドラ | `python/desktop/ui/store_master/route_map_widget.py` |
| テスト | `python/desktop/tests/test_route_map_collocation_register.py` |

### 確認（実機）

1. HIRIO を再起動（設定タブに Google Maps APIキーがあること）
2. データベース管理 → 店舗マスタ → ルート地図
3. H1 ピンを開き、自動検索または「併設を自動確認」で候補が出るか
4. 候補「登録」で DB 追加 → ピンが H2/H3 になるか
5. 「併設確認済み」にチェック → ピンに ✓ が付くか

### 次の一手

1. 上記の実機確認

---

## 2026-10-04 ルート地図・周回編集と WEBテンプレート作成

訪問スキップ・地図クリック順・スタート／ゴール・WEBテンプレ作成までをルート地図から一連でできるようにした。

### 動き

1. 店舗リストのチェックOFF＝行かない。地図はグレーicon、最後の訪問店から薄い点線。保存は `template_include`
2. 店舗をクリックすると地図iconが拡大。編集中ルートにスタート／ゴールラベル
3. 「訪問順序反転」で周回順を逆にし保存
4. 「地図上で訪問順序選択」ON → 店を順にクリック（再クリックで解除）。戻る／進む／訪問順序保存。ルート選択解除で全体マップ
5. 「WEBテンプレート作成」→ 最大化可能な左右分割ダイアログ。開いた時点で Google マップ表示（ルート選択の再読込相当）。画面内で訪問順反転可。作成で route.json 等を生成

### 追加・変更

| 何 | 場所 |
|----|------|
| ルート地図UI一式 | `python/desktop/ui/store_master/route_map_widget.py` |
| WEBテンプレダイアログ | `python/desktop/ui/store_master/web_template_dialog.py`（新規） |
| WEBテンプレ作成共通処理 | `python/desktop/services/route_web_template_create.py`（新規） |
| display_order＋template_include 並べ替え | `python/desktop/services/store_route_membership_service.py` |

### 確認

1. HIRIO を再起動
2. ルート地図 → ルート名ダブルクリック
3. チェックOFF → グレー＋点線。選択 → icon拡大。スタート／ゴール表示
4. 地図上で訪問順序選択 → クリックで線が伸びる／戻る・進む
5. WEBテンプレート作成 → 地図確認 → 必要なら反転 → 作成

### 次の一手

- 実機で WEBテンプレ作成後のスマホURL・ルート保険コピーを確認
- Embed が出ない場合は設定の Google Maps APIキーと Maps Embed API 有効化を確認


## 2026-10-04 ルート地図・左パネルと訪問順編集

ルート地図を現場で触りやすいUIにし、周回順を地図から直せるようにした。

### 動き

1. 左パネルはルート／店舗／タグの3段。見出しクリックで畳む／開く。畳むと他段が高さを受け取る
2. 左と地図のあいだ、左3段のあいだの区切り線をドラッグ → 幅・高さを変更。次回起動でも同じ
3. チェック枠: 地図への表示オン／オフ。ルート名ダブルクリック: 店舗一覧表示＋地図拡大
4. 店舗をドラッグ並べ替え → 「訪問順序保存」→ マスタ表示順＋最新ルート登録の訪問順を更新

### 追加・変更

| 何 | 場所 |
|----|------|
| 折りたたみセクション | `python/desktop/ui/store_master/collapsible_section.py`（新規） |
| 地図左パネル・訪問順・サイズ保存 | `python/desktop/ui/store_master/route_map_widget.py` |
| 地図からのルート変更を一覧・カンバン同期 | `python/desktop/ui/store_master/widget.py` |
| 最新サマリー取得・訪問順更新 | `python/desktop/database/route_db.py` |

### 確認

1. HIRIO を再起動
2. データベース管理 → 店舗マスタ → ルート地図
3. 左がダーク／白文字か、畳むと他段が広がるか、区切り線のサイズが再起動後も残るか
4. ルート名ダブルクリック → 店舗並べ替え → 訪問順序保存 → 地図の線順と店舗一覧の並び


## 2026-10-04 店舗マスタ・テキスト貼り付け取込

店舗名リストをメモ帳などから貼り付けて、CSVインポートと同じ流れで取り込む。

### 動き

1. 店舗一覧「テキスト貼り付け」→ ダイアログに店名を1行ずつ貼る → 取り込み開始
2. 空行と `#` 行は無視。CSV／テキスト共通で `import_takeout_places`
3. DBに無い店だけ追加。原則未所属。HA/HO/OF が 80m 以内なら既存と同ルート
4. **修正:** ハードオフ系の別ブランド併設は、住所・電話・座標が同じでも重複スキップしない

### 追加・変更

| 何 | 場所 |
|----|------|
| ボタン・ダイアログ | `python/desktop/ui/store_master/store_list.py` |
| テキスト解析・共通取込・併設重複例外 | `python/desktop/services/google_takeout_favorites_import.py` |
| テスト | `python/desktop/tests/test_google_takeout_favorites_import.py` |

### 確認（実機）

1. HIRIO を再起動
2. テキスト貼り付けで `ホビーオフ 埼玉東松山店` / `ホビーオフ 高麗川店` などを取り込む
3. ハードオフと並んでホビーオフが店舗一覧に出るか

### 次の一手

1. 上記の実機確認（併設ホビーオフ追加）

---
## 2026-10-03 巡回Web・店舗備考連携＋自動保存

現場の撮影・巡回画面（`/route/{web_id}`）で、店舗マスタの備考を見ながら追記し、保存忘れを減らす。

### 動き

1. Webテンプレ作成（ルート選択）時、訪問表／店舗マスタの備考が `route.json` の各店 `notes` に入る（既存）
2. 巡回画面の各店カードで、仕入点数の下に備考テキストエリアを表示
3. `GET /api/route/{web_id}` で備考が空なら店舗マスタから補完（古い route.json 向け）
4. `PUT /api/route/{web_id}` で備考が変わった店だけ `StoreDatabase.set_store_notes_by_code` でマスタ上書き
5. 入力／「今の時刻」後に debounce 自動保存（`keepForm` で DOM 再構築しない）。手動「保存」も可

### 追加・変更

| 何 | 場所 |
|----|------|
| 画面・自動保存 | `python/route_web/static/route.html` |
| GET補完・PUT同期 | `python/route_web/app.py` |
| マスタ同期ヘルパー | `python/route_web/store_notes_sync.py`（新規） |
| 仕様 | `docs/specs/field_route_web_spec.md` |

### 確認（実機）

1. ルートWebを再起動（番人 `watch.ps1` / タスク `HIRIO_route_web`、または `start_route_web.bat`）
2. ルート選択で Webテンプレート作成 → スマホで開く
3. 各店に店舗マスタと同じ備考が出るか
4. 備考を追記 → しばらく待つ／または保存 → データベース管理→店舗マスタ→店舗一覧の備考が更新されるか
5. IN時刻を入れて画面を閉じずに再読込 → 消えていないか（自動保存）

### 次の一手

1. ルートWeb再起動後、実機（スマホ）で備考表示・追記・自動保存を確認
2. 店舗一覧を開き直してマスタ備考の反映を確認

---
## 2026-10-03 ネット仕入箱・SKU全文編集

店舗ルート（仕入帳）とは別系統。親フォルダ例: `D:\せどり総合\ネット仕入れリスト`（設定キー `online_purchase/root_dir`、無ければ既定候補）。

### 動き

1. ネット仕入タブで日付箱を1クリック作成 → `YYYY-MM-DD-フリマ` 等＋ `仕入CSV`／`商品画像`／`証憑スクショ`
2. `route.json` に `box_kind=online`・`route_code=NET`。`ensure_online_route_registration` で route_web 登録
3. **DB保存** 後に `write_photo_candidates` → 箱内 `photo_candidates.json`。専用の「スマホ用ボタン」はサイト側に置かない
4. スマホは https でトップ → ネット箱 → `/route/{web_id}/photos`（既存商品撮影UI）
5. CSV取込: `find_stocklist_csv` が `StockList_*.csv` のあと任意 `*.csv` も探す
6. 仕入行の編集: SKU全文編集 → purchases／products／ledger の rename。一覧は SKU変更時フル再描画

### 追加・変更

| 何 | 場所 |
|----|------|
| 箱作成・候補書込 | `python/desktop/services/online_box.py` |
| サーバ側 online 同期 | `python/route_web/online_sync.py` |
| DB保存後の準備 | `python/desktop/ui/inventory/workflow_mixin.py` |
| 設定 | `python/desktop/utils/settings_helper.py`（`online_purchase/*`） |
| CSV任意名 | `python/desktop/services/route_folder_import.py` |
| SKU全文＋台帳同期 | `purchase_row_edit/dialog.py` / `fee_channel_mixin.py` |
| 一覧即反映 | `python/desktop/ui/product/purchase_edit_mixin.py` |
| route_web UI/API | `app.py` / `registry.py` / `route_purchases.py` / `schema.py` / `server_helper.py` / `static/index.html` / `route_photos.html` |
| テスト | `python/desktop/tests/test_online_box.py`（＋ `test_route_web_phase235.py` 追記） |

### 確認コマンド

```text
cd C:\HIRIO\repo\sedori-app.github
.venv\Scripts\python.exe -m pytest python/desktop/tests/test_online_box.py -q
```

### 次の一手（実機）

1. HIRIO とルートWebを一度再起動
2. ネット仕入で箱作成 → CSV投入 → DB保存 → https で候補が出るか
3. 仕入行の編集で SKU を直し「反映」→ 一覧と古物台帳がすぐ変わるか

---

## 2026-09-27 商品撮影（ルート単位）

仕入を保存したあとの `/route/{web_id}/photos` で撮る。店舗は選ばない。画面にはルート名と日付を出す。

### 動き

1. 候補は、そのルートの仕入DB。同じJANが無ければDB全体。それでも無ければ、日付が近いルート（21日以内を優先。無ければ近い順に3ルート）
2. 写真は `{ルート箱}/商品画像/`。ファイル名は `{route_date}-{route_code}-item-{連番}.jpg`
3. JAN付きの写真は、撮影終了を待たずに画像DBへ書く。ASINだけの写真は画像DBのJAN欄には入らない
4. 撮影終了を押すと、その商品は「撮影済み」へ移る。タップすると再撮影を聞き、はいなら写真を消して一覧に戻す
5. 新品など写真が不要な商品は、リストを長押しして「画像不要」。撮影済みへバッジ付きで移る。リストが空ならそのルートの撮影は終わり。撮影済みからタップすると一覧に戻せる
6. スマホは Tailscale をオンにして `https://houseserver.tail0a340c.ts.net/` を開くと、カメラを開いたまま続けて撮れる。縦持ちのまま、保存は中央の横長（4:3）。`http://houseserver:8792` は1枚ずつ

### 追加・変更

| 何 | 場所 |
|----|------|
| 画面 | `python/route_web/static/route_photos.html` / `route_photos_done.html` |
| API | `python/route_web/app.py`（`POST /api/route/{web_id}/products`、確定、画像不要、撮影済み） |
| 保存と確定 | `python/route_web/product_images.py` |
| 候補の探し方 | `python/route_web/route_purchases.py` |
| 画像DBへの先書き | `python/desktop/services/route_product_seed.py` |
| https | `python/route_web/enable_https.ps1`（Tailscale Serve。実行は Tailscale を掴んでいるユーザー） |
| 仕様 | `docs/specs/field_route_web_spec.md` |

反映にはルートWebの再起動。仕様書の Notion ページは更新しない（2026-09-26 の方針）。

---

## 2026-09-23 情報撮影（メルカリ証憑）

ネット仕入で、出品URL（`https://jp.mercari.com/item/m...`）がある行を、ログイン済みの普段のChromeで3枚撮る。新しい空のChromeは使わない（ログインが切れるため）。パスワードは保存しない。

### 動き

1. 行を選んで「情報撮影」（未選択なら、メルカリURLがある行全部）
2. HIRIO が `127.0.0.1:8765` で待ち、いまの Chrome にそのページを開く
3. 拡張が商品の上、説明までスクロール、取引画面の3枚を撮る
4. 証憑フォルダへ保存し、取引IDが空なら入れ、ユーザー名が空か配送表示なら入れ直す
5. ログインを求められたら「続ける／中止」。人がログインしてから続ける

### 追加・変更

| 何 | 場所 |
|----|------|
| ボタン | `python/desktop/ui/inventory/widget.py`（ネット仕入のときだけ） |
| 待ち受けと保存 | `python/desktop/ui/inventory/mercari_capture_mixin.py` |
| 拡張 | `python/desktop/mercari_capture_extension`（manifest 1.0.2） |
| URLの正規化 | `python/desktop/services/mercari_evidence_capture.py` |
| 出品者名 | `python/desktop/services/flea_market_evidence_ocr.py`（配送表示を飛ばす） |
| サムネ拡大 | `python/desktop/ui/inventory/flea_evidence_panel.py` |
| 手入力を残す | `python/desktop/ui/inventory/row_edit_dialog.py`（OK時は OCR 通知を切る。空欄だけ埋める。「取引画面をOCRして入力」は上書き） |

### 使う前

1. HIRIO を終了して起動し直す
2. `chrome://extensions` で「HIRIO メルカリ撮影」を読み込む（更新したあとは再読み込み。サイトへのアクセスを許可）
3. 出品URLが空の行は撮らない

### 試験

- ログイン済みChromeで3枚保存できた（商品・説明・取引画面）
- 出品者「よう」の前に「ゆうパケットプラスでお届け」があっても、読み取りは「よう」
- 行の編集でユーザー名を直してOKすると、その名前が残る（2026-09-25: OK時の再OCRが上書きしていたのを止めた。再起動後に画面で確認）
- 「サイズ:厚さ7cm以内重さ2kg以内」は出品者名にしない（テストで「よう」になることを確認）

---

## 2026-09-23 ルート一覧の番人とアイコン

### 追加・変更

| 何 | 場所 |
|----|------|
| 番人 | `python/route_web/watch.ps1`（15秒ごとに 8792 を見る） |
| タスク | `HIRIO_route_web`（ログオン・起動2分後・5分おき）。登録は `watch.ps1 -Install` |
| 再起動後 | watcher の `hirio_boot_recover.ps1` がこの番人も起こす |
| 待ち受け | `app.py` の `main()` が IPv4 と IPv6 の両方で 8792 を待つ（`houseserver` は IPv6 が先） |
| アイコン | `python/route_web/static/icon.png`（表示名「ルート巡回」） |
| ログ | `python/route_web/logs/`（gitignore） |

### 試験

- プロセスを止めると、約9秒後に `http://127.0.0.1:8792/health` が戻った
- `http://houseserver:8792/health` は IPv4 と IPv6 の両方で 200
- `/icon.png` `/apple-touch-icon.png` `/manifest.webmanifest` が 200
- スマホのホームに既にある場合は、一度外して追加し直すとアイコンが変わる

---

## パス（このマシン）

| 何 | 場所 |
|----|------|
| リポジトリ | `C:\HIRIO\repo\sedori-app.github` |
| 起動 | `start_hirio.bat` または `.venv\Scripts\python.exe python\desktop\main.py` |
| 本番DB | `python\desktop\data`（`hirio.db` / `hirio_product_purchase.db` / `hirio_inventory_route.db` など） |
| 設定 | `config` |
| 画像・CSV | `D:\せどり総合`（USB SSD。パス置換しない） |
| NASバックアップ | `Z:`（HIRIOから直接開かない） |
| 直下の `data` | 本番DBではない |

---

## 2026-09-21 夜にやったこと（証憑・全件OCR）

### 症状

証憑管理 → レシート・領収書・保証書 でフォルダ選択して全件OCRすると、**中身を読まずに完了**していた。

### 原因（ミニPC移植）

1. **Tesseract OCR 本体が未導入**（`pytesseract` だけ入っていて `tesseract.exe` が無い）
2. 入れた直後は **日本語データ `jpn.traineddata` も無かった**（英語だけ）
3. 全件OCRは失敗してもダイアログを出さず次へ進み、最後に「完了」と出していた
4. Windows 版 Tesseract は `TESSDATA_PREFIX` を tessdata **フォルダ自体**にする（親フォルダだと言語を読めない）

### このPCに入れたもの

| 何 | 場所 |
|----|------|
| Tesseract 5.4.0 | `C:\Program Files\Tesseract-OCR\tesseract.exe` |
| 日本語（tessdata_fast） | 同じ `tessdata\jpn.traineddata` |
| 予備コピー | `C:\HIRIO\tools\tessdata` |
| pillow-heif | venv（iPhone の HEIC 用） |

### コードの直し

| ファイル | 役割 |
|----------|------|
| `python/desktop/utils/ocr_runtime.py` | exe / tessdata 自動検出、画像収集、日本語データ補完 |
| `python/desktop/services/ocr_service.py` | 開始前点検、無効な前PCパスを捨てる |
| `python/desktop/ui/receipt/ocr_mixin.py` | 失敗を隠さない。進捗ラベル。HEIC対応 |
| `python/desktop/ui/receipt/support.py` | QThread の `finished` 衝突を回避（`result_ready`） |
| `python/desktop/utils/image_processor.py` | 長辺1920へ縮小（ミニPCのメモリ対策） |
| `python/desktop/services/receipt_service.py` | 保存先を `python/desktop/data/receipts` に修正 |

### 試験

```
ok collect_top / collect_recursive / prefix / limit
ok smoke_ocr_digits  → TOTAL 1234 を Tesseract が読めた
ok receipt parse tests
```

**2026-09-22 実機:** フォルダ選択→全件OCR OK。レシート一覧に反映。一部は日付・合計が空（OCR精度）。

### 次（実機）

1. **一括マッチング** → 手動調整 → 一括リネーム → GCS → 確定
2. 精度を上げたい行は設定の **Gemini APIキー** を入れる（レシート解析は Gemini 優先）

---

## 2026-09-21 夜にやったこと（画像管理・FastAPI）

### 症状と直し

1. **スキャンが仕入JANに紐付かない**  
   ミニPCに Java / pyzbar が無く、バーコードが読めなかった。  
   → `zxing-cpp`（Java不要）を優先。`requirements.txt` に追加。

2. **スキャン中に RecursionError**  
   Qt の `eventFilter` が再入していた。  
   → `python/desktop/utils/event_filter_safety.py` でガード。

3. **Ctrl 複数選択が重い**  
   選択のたびに一覧を作り直していた。  
   → 選択ロジックを軽くした（`compute_image_multi_select`）。

4. **仕入DB候補が今のJANしか出ない**  
   → 撮影日時±7日の他JANも出し、今のJANを先頭にする。

5. **選んだ写真だけでなく JANグループ全部が別商品に付く**  
   → 中央リストの選択画像だけ `update_image_paths_for_jan` / `assign_image_to_jan`。  
   元の仕入レコードからはそのパスを外す。  
   左ツリーのJANグループ右クリックは、今までどおりグループ全体。

6. **FastAPI**  
   起動時に静かに自動起動。閉じるときは確認ダイアログを出さない。

### 主なファイル

| ファイル | 役割 |
|----------|------|
| `python/desktop/services/image_service.py` | zxing-cpp でJAN読取 |
| `python/desktop/ui/image_manager/scan_mixin.py` | スキャン時の安全化 |
| `python/desktop/ui/image_manager/purchase_link_mixin.py` | 選択画像だけ紐付け |
| `python/desktop/ui/image_manager/support.py` | `resolve_link_image_paths` |
| `python/desktop/ui/product/purchase_edit_mixin.py` | 候補マージ＋旧レコードからパス解除 |
| `python/desktop/ui/main_window.py` | FastAPI 自動起動 |
| `python/desktop/utils/event_filter_safety.py` | eventFilter 再入防止 |
| `requirements.txt` | `zxing-cpp` |

### 試験

venv に pytest は無いので関数を直接実行。

```
ok test_resolve_link_image_paths_uses_selected_subset
ok test_resolve_link_image_paths_falls_back_to_group_when_empty
ok test_remove_image_paths_leaves_other_sku_images
ok test_merge_keeps_other_jans_and_puts_current_first
```

複数選択・eventFilter・zxing-cpp 名のテストも同系統。

実機（選んだ写真だけ別商品へ移る）は **HIRIO 再起動後**に確認。古いプロセスのままでは直っていない。

### 次（実機）

1. 今動いている HIRIO を閉じて `start_hirio.bat` で開き直す
2. 画像管理で JANグループを開き、中央で数枚だけ選ぶ（緑枠）
3. **仕入DB候補紐付け** → 別商品を選ぶ
4. 選んだ枚数だけ新しいJANグループ／仕入レコードへ移り、残りは元のグループに残ること
5. 左のJANグループを右クリックしたときは、グループ全体の紐付けのままであること

---

## 2026-09-21 午後にやったこと（環境）

1. `feature/sp-api` を `git pull`（進捗ログ取り込み含む）
2. Python 3.13 が無かったので winget で 3.13.15 を導入
3. 壊れた `.venv`（メインPCの Python313 を指していた）を `.venv_old` にリネーム
4. `py -3.13 -m venv .venv` → pip → 依存関係導入
   - `PySide6-WebEngine` という独立パッケージは無い → `PySide6`（Addons に WebEngine 含む）を入れた
   - `google-generativeai` は他 Google 系と同時解決すると止まるので、あとから単独インストール
5. HIRIO 画面起動。仕入DB表示OK。`start_hirio.bat` 作成（デスクトップショートカットからも起動可）

---

## 2026-09-22 現場ルートWeb Phase 1

### 追加したもの

| 何 | 場所 |
|----|------|
| 仕様書 | `docs/specs/field_route_web_spec.md` |
| 時刻Web | `python/route_web/`（`:8792`） |
| **固定URL** | `http://houseserver:8792/`（一覧。スマホはこれだけブックマーク） |
| 起動 | 番人 `python/route_web/watch.ps1`（タスク `HIRIO_route_web`）。手動は `start_route_web.bat`。Webテンプレ作成時も自動起動 |
| ボタン | ルート選択「テンプレート生成」の右隣「Webテンプレート作成」 |

### 試験

```
ok route_web schema/registry
ok phase1-api-verify（GET/PUT departure_time・HTMLに今の時刻）
```

### ユーザー確認（残り）

1. スマホで **一度だけ** `http://houseserver:8792/` をブックマーク（Tailscale ON）
2. HIRIO 再起動 → ルート選択で「Webテンプレート作成」
3. 固定URLを開き、日付＋ルート名をタップ →「今の時刻」→ 保存
4. 既存「テンプレート生成」で xlsx が今までどおりできること

---

## 次

0. **★仕入DB再読込（2027-01-02）**  
   HIRIO 仕入管理で **先に「仕入DB保存」せず**「仕入DB再読込」。商品名が Amazon カタログタイトルになっていること、取込行の出品日、件数（画面は DBのみ行込みで 1767）を確認。  
0. **★実機確認（2026-11-29）**  
   1. :8790 再起動後、スタンバイ「中古を撮る」→ 仮SKU表示 → 購入一覧にも出る  
   2. ネット仕入へ送る → SKU生成 → 日付箱 `商品画像/` ＋画像管理で箱を開いて見える  
   3. ネット仕入を閉じて送信→開き直し取込／行編集OK速さ  
   4. 任意: Web証憑3枚＋古物メタ／仕入れ日／Amazon登録解除  
1. **行の編集・コンディション** … 仕入データ／ネット仕入でコンディションを選び直してOK→一覧反映を実機確認
2. HIRIO とルートWebを再起動し、巡回画面に商品撮影が無いこと、事前処理、撮影画面を実機で見る
2. 次の仕入で、CSV送信 → 事前処理 → 帰宅後の箱取込 → 照合 → プライスター → 商品撮影
3. 不具合は都度 `feature/sp-api` で修正
4. 証憑管理いじり時: `purchase_item_count` vs アマサーチ件数の差異チェック
5. 1.5b 撮影直後OCRは当面やらない
6. rclone は停止済み。ドライブが同期するのは `ルート保険` だけ。HIRIO 再起動後に Webテンプレ作成で箱ができること、出かける前に同期完了を見ること

---

## 2026-09-22 rclone 安定化（ホワイトアウト対策）

### 症状と対処

| 症状 | 原因 | 対処 |
|------|------|------|
| Drive スキップ | GUI の PATH に rclone 無し | `find_rclone_exe` が WinGet Links／Packages も探す。`rclone_exe` フルパス可 |
| Webテンプレ後に白画面 | UI スレッドで `rclone mkdir`（60s×2）が固まる | **バックグラウンド QThread**＋**mkdir 省略・copy のみ** |
| 地図が真っ黒／切断 | WebEngine 内 Google Maps | 失敗時プレースホルダ＋「ブラウザで開く」案内 |

### 触ったファイル

- `python/desktop/services/rclone_route_drive.py`
- `python/desktop/ui/route_summary/template_mixin.py`（`_RclonePushWorker`）
- `python/desktop/ui/route_summary/map_mixin.py`
- `config/rclone_route_drive.example.json`
- `python/desktop/tests/test_rclone_route_drive.py`

### 運用の理解

- **ローカル仕入帳を Google Drive アプリで常時同期する必要はない**
- HIRIO がテンプレ作成時に **必要な箱だけ rclone で送る**（一方向・そのタイミング）

---

## 2026-09-22 現場ルートWeb Phase 2 / 3 / 5

### 追加

| 何 | 場所 |
|----|------|
| CSV受信箱 | `python/route_web/csv_inbox.py` … `D:\…\仕入CSV_受信` |
| 商品画像 | `python/route_web/product_images.py` |
| API | `python/route_web/app.py` v0.2.0 |
| UI | `python/route_web/static/route.html`（仕入CSV＋商品撮影） |
| ルート箱取込 | `python/desktop/services/route_folder_import.py` + 仕入「ルート箱から取込」 |
| 試験 | `python/desktop/tests/test_route_web_phase235.py` |

### 運用メモ

1. Webテンプレ作成 → ローカル箱＋Excel。**rclone 有効なら裏で Drive にも同じ箱**（完了時ダイアログ）
2. CSV はスマホから Drive の `仕入CSV\` へ直送
3. ミニPC生存時: ルートWebで IN/OUT・レシート・商品撮影
4. ミニPCダウン時: Drive 上の Excel で滞在時刻
5. 帰宅後: 仕入タブ「ルート箱から取込」

rclone 初回: `python\route_web\check_rclone.bat` → example を `config\rclone_route_drive.json` にコピーして enabled（フルパス推奨）

### やらない（確定）

- 1.5b 撮影直後OCR
- スマホのバーコード自動読取（Phase 5 第1弾）
- Tailscale 共有で受信箱パスを固定する運用（技術的に不可）
- rclone mount（配布は **copy のみ**。mkdir は使わない）
- 仕入帳全体のドライブ同期はしない（約23GB）。同期するのは `ルート保険` だけ

---

## やらないこと

- メインPCとミニPCで同じ本番DBを同時に開く
- メインPCの `.venv` を再度コピーする
- `python\desktop\data` を空のDBで上書きする
- SQLite を `Z:` に置く
- `HIRIOold/`・`.bak_phase*`・DBバックアップ・レシートスナップショットを Git に載せない

---

## 一時停止メモ（事務PWA）

- 枝 `feature/server-pwa` / 到達点 `12e3240`（仕入 ルートテンプレ＋DB保存まで）
- 再開時の次手: ⑦古物台帳生成
- 2026-09-21 以降、PWA は後回し。先にミニPC上のデスクトップで開発・運用する
