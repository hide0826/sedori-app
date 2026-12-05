#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SP-API 実振込パーサの単体テスト。"""

from __future__ import annotations

from desktop.services.sp_api_deposits import parse_financial_event_groups_to_deposits


def test_parse_financial_event_groups_to_deposits():
    body = {
        "payload": {
            "FinancialEventGroupList": [
                {
                    "FinancialEventGroupId": "group-1",
                    "ProcessingStatus": "Closed",
                    "FundTransferStatus": "Succeeded",
                    "OriginalTotal": {"CurrencyCode": "JPY", "CurrencyAmount": "150000"},
                    "FundTransferDate": "2026-11-15T00:00:00Z",
                },
                {
                    # 振込日前（オープン）→ 除外
                    "FinancialEventGroupId": "group-open",
                    "ProcessingStatus": "Open",
                    "FundTransferStatus": "",
                    "OriginalTotal": {"CurrencyCode": "JPY", "CurrencyAmount": "999"},
                },
                {
                    "FinancialEventGroupId": "group-fail",
                    "FundTransferStatus": "Failed",
                    "OriginalTotal": {"CurrencyCode": "JPY", "CurrencyAmount": "100"},
                    "FundTransferDate": "2026-11-20T00:00:00Z",
                },
            ]
        }
    }
    rows = parse_financial_event_groups_to_deposits(body)
    assert len(rows) == 1
    assert rows[0]["settlement_id"] == "group-1"
    assert rows[0]["amount_yen"] == 150000
    assert rows[0]["deposit_date"] == "2026-11-15"
