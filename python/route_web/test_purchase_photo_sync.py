# -*- coding: utf-8 -*-
"""撮影・巡回 → 購入一覧の中古画像同期。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SHARED = Path(__file__).resolve().parents[4] / "shared"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import hit_snapshot as hs  # noqa: E402
import hit_studio as studio  # noqa: E402
from route_web.product_images import (  # noqa: E402
    append_route_product_file,
    confirm_route_product_group,
    product_dir,
)
from route_web.purchase_photo_sync import (  # noqa: E402
    sync_route_product_photos_to_purchase,
)


def _tiny_jpeg(tag: bytes = b"A") -> bytes:
    # append_purchase_image は 200 バイト未満を拒否する
    return b"\xff\xd8\xff\xe0" + tag * 300 + b"\xff\xd9"


class PurchasePhotoSyncTest(unittest.TestCase):
    def test_confirm_syncs_to_purchase_and_checks_use_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            purchases = root / "purchases.jsonl"
            snaps = root / "snaps"
            box = root / "box"
            box.mkdir()
            token = "SyncTokSyncTok01"
            asin = "B0SYNCTEST1"
            sku = "TMP-20261203-SYNC-001"
            purchases.write_text(
                json.dumps(
                    {
                        "token": token,
                        "at": "2026-12-03T12:00:00+09:00",
                        "action": "purchased",
                        "asin": asin,
                        "buy_yen": 3000,
                        "image_paths": [],
                        "product_temp_sku": sku,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            raw1 = _tiny_jpeg(b"1")
            raw2 = _tiny_jpeg(b"2")
            (product_dir(box) / f"{sku}_1.jpg").write_bytes(raw1)
            (product_dir(box) / f"{sku}_2.jpg").write_bytes(raw2)

            doc: dict = {
                "box_kind": "online",
                "route_code": "NET",
                "route_date": "2026-12-03",
                "route_name": "フリマ20261203",
                "photo_candidates": [
                    {
                        "sku": sku,
                        "asin": asin,
                        "product_name": "テスト商品",
                        "buy_yen": 3000,
                    }
                ],
                "product_files": [],
            }
            doc = append_route_product_file(
                doc, f"{sku}_1.jpg", asin=asin, sku=sku
            )
            doc = append_route_product_file(
                doc, f"{sku}_2.jpg", asin=asin, sku=sku
            )
            doc = confirm_route_product_group(doc, asin=asin, sku=sku)

            with mock.patch.object(hs, "PURCHASES_PATH", purchases), mock.patch.object(
                hs, "purchases_path", return_value=purchases
            ), mock.patch.object(hs, "SNAPSHOTS_DIR", snaps), mock.patch.object(
                hs, "snapshots_dir", return_value=snaps
            ), mock.patch.object(
                studio, "enqueue_studio", return_value=None
            ):
                result = sync_route_product_photos_to_purchase(
                    box, doc, sku=sku, asin=asin
                )
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["token"], token)
                self.assertEqual(result["added"], 2)

                row = hs.find_purchase(token)
                assert row is not None
                self.assertEqual(len(row.get("image_paths") or []), 2)
                self.assertTrue((snaps / token / "01.jpg").is_file())
                self.assertTrue((snaps / token / "02.jpg").is_file())

                selection = studio.load_image_selection(
                    token, originals=list(row.get("image_paths") or [])
                )
                self.assertTrue(selection.get("use_images"))
                self.assertEqual(
                    len(selection.get("selected_original") or []), 2
                )

                # 同じ内容の再同期は追加しない
                again = sync_route_product_photos_to_purchase(
                    box, doc, sku=sku, asin=asin
                )
                self.assertTrue(again["ok"], again)
                self.assertEqual(again["added"], 0)
                row2 = hs.find_purchase(token)
                assert row2 is not None
                self.assertEqual(len(row2.get("image_paths") or []), 2)

    def test_no_purchase_skips_quietly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            purchases = root / "purchases.jsonl"
            snaps = root / "snaps"
            box = root / "box"
            box.mkdir()
            purchases.write_text("", encoding="utf-8")
            sku = "TMP-20261203-NONE-001"
            (product_dir(box) / f"{sku}_1.jpg").write_bytes(_tiny_jpeg())
            doc = {
                "box_kind": "online",
                "route_code": "NET",
                "route_date": "2026-12-03",
                "photo_candidates": [],
                "product_files": [
                    {"file": f"{sku}_1.jpg", "sku": sku, "confirmed": True}
                ],
            }
            with mock.patch.object(hs, "PURCHASES_PATH", purchases), mock.patch.object(
                hs, "purchases_path", return_value=purchases
            ), mock.patch.object(hs, "SNAPSHOTS_DIR", snaps), mock.patch.object(
                hs, "snapshots_dir", return_value=snaps
            ):
                result = sync_route_product_photos_to_purchase(
                    box, doc, sku=sku
                )
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "no_purchase")


if __name__ == "__main__":
    unittest.main()
