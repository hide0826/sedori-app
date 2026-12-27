#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""返品・返金パーサの単体テスト。"""

from __future__ import annotations

from desktop.services.sp_api_refunds import (
    apply_refund_to_sale,
    estimate_refund_amount,
    fba_return_row_to_refund,
    fetch_refund_records_from_sp_api,
    flat_return_row_to_refund,
    merge_refund_records,
    parse_finance_refund_events,
    parse_finance_transactions,
    parse_tsv_text,
    wait_report_done,
)


def test_parse_tsv_text_fba_header():
    text = (
        "return-date\torder-id\tsku\tquantity\treason\n"
        "2026-08-01T00:00:00+00:00\t503-111-222\tSKU-A\t1\tUNWANTED\n"
    )
    rows = parse_tsv_text(text)
    assert len(rows) == 1
    rec = fba_return_row_to_refund(rows[0])
    assert rec is not None
    assert rec["order_id"] == "503-111-222"
    assert rec["sku"] == "SKU-A"
    assert rec["return_quantity"] == 1
    assert rec["refund_amount"] is None


def test_flat_return_with_refunded_amount():
    row = {
        "Order ID": "503-999-888",
        "Merchant SKU": "SKU-B",
        "Return quantity": "1",
        "Refunded Amount": "3,980",
        "Return request status": "Approved",
        "Return Reason": "Damaged",
    }
    rec = flat_return_row_to_refund(row)
    assert rec is not None
    assert rec["refund_amount"] == 3980


def test_parse_finance_refund_events():
    body = {
        "payload": {
            "FinancialEvents": {
                "RefundEventList": [
                    {
                        "AmazonOrderId": "503-1-2",
                        "PostedDate": "2026-08-01T00:00:00Z",
                        "ShipmentItemAdjustmentList": [
                            {
                                "SellerSKU": "SKU-C",
                                "QuantityShipped": 1,
                                "ItemChargeAdjustmentList": [
                                    {
                                        "ChargeType": "Principal",
                                        "ChargeAmount": {"CurrencyAmount": "-2500"},
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        }
    }
    rows = parse_finance_refund_events(body)
    assert len(rows) == 1
    assert rows[0]["sku"] == "SKU-C"
    assert rows[0]["refund_amount"] == 2500


def test_parse_finance_transactions_skips_deferred_and_keeps_released():
    body = {
        "payload": {
            "transactions": [
                {
                    "transactionType": "Refund",
                    "transactionStatus": "DEFERRED",
                    "description": "Refund",
                    "postedDate": "2026-08-01T00:00:00Z",
                    "relatedIdentifiers": [
                        {"relatedIdentifierName": "ORDER_ID", "relatedIdentifierValue": "503-d"}
                    ],
                    "items": [
                        {
                            "contexts": [
                                {"contextType": "ProductContext", "sku": "SKU-D", "quantityShipped": 1}
                            ],
                            "breakdowns": [
                                {
                                    "breakdownType": "ProductCharges",
                                    "breakdowns": [
                                        {
                                            "breakdownType": "OurPricePrincipal",
                                            "breakdownAmount": {"currencyAmount": -900},
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
                {
                    "transactionType": "Refund",
                    "transactionStatus": "Released",
                    "description": "Refund",
                    "postedDate": "2026-08-02T00:00:00Z",
                    "relatedIdentifiers": [
                        {"relatedIdentifierName": "ORDER_ID", "relatedIdentifierValue": "503-r"}
                    ],
                    "items": [
                        {
                            "totalAmount": {"currencyAmount": -700},
                            "contexts": [
                                {"contextType": "ProductContext", "sku": "SKU-R", "quantityShipped": 1}
                            ],
                            "breakdowns": [
                                {
                                    "breakdownType": "ProductCharges",
                                    "breakdownAmount": {"currencyAmount": -1000},
                                    "breakdowns": [
                                        {
                                            "breakdownType": "OurPricePrincipal",
                                            "breakdownAmount": {"currencyAmount": -1000},
                                        }
                                    ],
                                },
                                {
                                    "breakdownType": "Tax",
                                    "breakdowns": [
                                        {
                                            "breakdownType": "OurPriceTax",
                                            "breakdownAmount": {"currencyAmount": -100},
                                        }
                                    ],
                                },
                                {
                                    "breakdownType": "AmazonFees",
                                    "breakdownAmount": {"currencyAmount": 300},
                                },
                            ],
                        }
                    ],
                },
                {
                    "transactionType": "Shipment",
                    "transactionStatus": "RELEASED",
                    "description": "Order Payment",
                    "relatedIdentifiers": [
                        {"relatedIdentifierName": "ORDER_ID", "relatedIdentifierValue": "503-s"}
                    ],
                    "items": [
                        {
                            "contexts": [
                                {"contextType": "ProductContext", "sku": "SKU-S", "quantityShipped": 1}
                            ]
                        }
                    ],
                },
            ]
        }
    }
    rows = parse_finance_transactions(body)
    assert len(rows) == 1
    assert rows[0]["order_id"] == "503-r"
    assert rows[0]["sku"] == "SKU-R"
    # 手数料差引後の -700 ではなく、商品代金1000＋税100
    assert rows[0]["refund_amount"] == 1100


def test_fetch_refunds_pages_transactions_and_resends_posted_after():
    calls = []

    class _Client:
        def list_transactions(self, **kwargs):
            calls.append(kwargs)
            if kwargs.get("next_token") == "n2":
                return {"payload": {"transactions": []}}
            return {
                "payload": {
                    "nextToken": "n2",
                    "transactions": [
                        {
                            "transactionType": "Refund",
                            "transactionStatus": "DEFERRED_RELEASED",
                            "postedDate": "2026-08-03T00:00:00Z",
                            "relatedIdentifiers": [
                                {
                                    "relatedIdentifierName": "ORDER_ID",
                                    "relatedIdentifierValue": "503-p",
                                }
                            ],
                            "items": [
                                {
                                    "contexts": [
                                        {
                                            "contextType": "ProductContext",
                                            "sku": "SKU-P",
                                            "quantityShipped": 1,
                                        }
                                    ],
                                    "breakdowns": [
                                        {
                                            "breakdownType": "OurPricePrincipal",
                                            "breakdownAmount": {"currencyAmount": -450},
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            }

        def list_financial_events(self, **kwargs):
            raise AssertionError("新APIが成功したら従来APIは呼ばない")

        def create_report(self, *args, **kwargs):
            raise RuntimeError("report skipped")

    result = fetch_refund_records_from_sp_api(_Client(), days=7)
    assert len(calls) == 2
    assert calls[0]["posted_after"]
    assert calls[1]["posted_after"] == calls[0]["posted_after"]
    assert calls[1]["next_token"] == "n2"
    assert result["finances_available"] is True
    assert result["refunds"][0]["sku"] == "SKU-P"
    assert result["refunds"][0]["refund_amount"] == 450


def test_merge_and_estimate_and_apply():
    merged = merge_refund_records(
        [
            {"order_id": "1", "sku": "A", "return_quantity": 1, "refund_amount": None, "source": "fba"},
            {"order_id": "1", "sku": "A", "return_quantity": 1, "refund_amount": 1000, "source": "flat"},
        ]
    )
    assert len(merged) == 1
    assert merged[0]["return_quantity"] == 2
    assert merged[0]["refund_amount"] == 1000

    sale = {
        "sale_price": 5000,
        "quantity": 1,
        "platform_fee": 500,
        "shipping_fee": 300,
        "fba_fee": 0,
        "storage_fee": 0,
        "other_fees": 0,
        "refund_total": 0,
        "net_profit": 2200,  # 5000-500-300-2000
    }
    assert estimate_refund_amount(sale, {"return_quantity": 1}) == 5000
    out = apply_refund_to_sale(sale, {"return_quantity": 1, "refund_amount": 5000})
    assert out["refund_total"] == 5000
    assert out["net_profit"] == -2800  # 2200 - 5000


def test_wait_report_done_logs_status_once_until_done():
    class _Client:
        def __init__(self) -> None:
            self.calls = 0

        def get_report(self, report_id: str):
            self.calls += 1
            if self.calls == 1:
                return {"processingStatus": "IN_PROGRESS", "reportId": report_id}
            return {
                "processingStatus": "DONE",
                "reportId": report_id,
                "reportDocumentId": "doc-1",
            }

    logs: list[str] = []
    client = _Client()
    done = wait_report_done(
        client,
        "r-1",
        poll_sec=0.01,
        timeout_sec=5,
        log_interval_sec=60,
        on_progress=logs.append,
    )
    assert done["reportDocumentId"] == "doc-1"
    assert client.calls == 2
    assert any("IN_PROGRESS" in msg for msg in logs)
    assert any("DONE" in msg for msg in logs)
