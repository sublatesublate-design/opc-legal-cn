#!/usr/bin/env python3
"""Calculate simplified OPC tax scenarios with explicit assumptions."""

from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json


CENT = Decimal("0.01")
PIT_RELIEF_CAP = Decimal("2000000")
SMALL_LOW_PROFIT_CAP = Decimal("3000000")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def operating_income_tax(taxable_income: Decimal) -> Decimal:
    if taxable_income <= 0:
        return Decimal("0")
    brackets = (
        (Decimal("30000"), Decimal("0.05"), Decimal("0")),
        (Decimal("90000"), Decimal("0.10"), Decimal("1500")),
        (Decimal("300000"), Decimal("0.20"), Decimal("10500")),
        (Decimal("500000"), Decimal("0.30"), Decimal("40500")),
        (Decimal("Infinity"), Decimal("0.35"), Decimal("65500")),
    )
    for ceiling, rate, quick_deduction in brackets:
        if taxable_income <= ceiling:
            return money(taxable_income * rate - quick_deduction)
    raise AssertionError("unreachable")


def individual_business_tax(taxable_income: Decimal) -> tuple[Decimal, Decimal]:
    full_tax = operating_income_tax(taxable_income)
    relief_base = min(max(taxable_income, Decimal("0")), PIT_RELIEF_CAP)
    relief = money(operating_income_tax(relief_base) * Decimal("0.5"))
    return full_tax, money(full_tax - relief)


def company_result(taxable_income: Decimal, cit_rate: Decimal) -> dict[str, Decimal]:
    cit = money(taxable_income * cit_rate)
    after_cit = money(taxable_income - cit)
    dividend_pit = money(after_cit * Decimal("0.20"))
    return {
        "corporate_income_tax": cit,
        "after_cit_profit": after_cit,
        "dividend_pit_if_all_distributed": dividend_pit,
        "total_income_tax_if_all_distributed": money(cit + dividend_pit),
        "owner_net_if_all_distributed": money(after_cit - dividend_pit),
    }


def decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else f"{money(value):.2f}"


def calculate(
    revenue: Decimal,
    costs: Decimal,
    vat_treatment: str,
) -> dict[str, object]:
    if revenue < 0 or costs < 0:
        raise ValueError("revenue and costs must be non-negative")
    taxable_income = max(revenue - costs, Decimal("0"))
    if vat_treatment == "exempt":
        vat = Decimal("0")
    elif vat_treatment == "small-1-percent":
        vat = money(revenue * Decimal("0.01"))
    else:
        vat = None

    operating_full, individual_after_relief = individual_business_tax(
        taxable_income
    )
    standard_company = company_result(taxable_income, Decimal("0.25"))
    small_company = (
        company_result(taxable_income, Decimal("0.05"))
        if taxable_income <= SMALL_LOW_PROFIT_CAP
        else None
    )

    return {
        "policy_checked_at": "2026-07-24",
        "inputs": {
            "vat_exclusive_revenue": decimal_text(revenue),
            "deductible_costs_before_tax_adjustments": decimal_text(costs),
            "simplified_taxable_income": decimal_text(taxable_income),
            "vat_treatment_selected_by_user": vat_treatment,
        },
        "vat": decimal_text(vat),
        "individual_business": {
            "pit_before_current_relief": decimal_text(operating_full),
            "pit_after_50_percent_relief": decimal_text(
                individual_after_relief
            ),
            "owner_net_after_income_tax": decimal_text(
                taxable_income - individual_after_relief
            ),
        },
        "sole_proprietorship_or_single_partner_simplification": {
            "operating_income_pit_without_individual_business_relief":
                decimal_text(operating_full),
            "owner_net_after_income_tax": decimal_text(
                taxable_income - operating_full
            ),
        },
        "qualified_small_low_profit_company": (
            None
            if small_company is None
            else {key: decimal_text(value) for key, value in small_company.items()}
        ),
        "standard_25_percent_cit_company": {
            key: decimal_text(value) for key, value in standard_company.items()
        },
        "assumptions": [
            "收入为不含增值税金额，成本可税前扣除且暂不考虑纳税调整。",
            "个体工商户为查账征收且没有其他个人所得税减免。",
            "个人独资或单一合伙人行仅作单一自然人经营所得示意。",
            "5%公司结果仅在同时满足小型微利企业全部条件时使用。",
            "公司分红结果假设股东为中国居民自然人且税后利润全部依法分配。",
            "增值税处理由调用者根据计税期间、交易类型和开票选择确认。",
        ],
        "not_included": [
            "城建税及附加",
            "印花税",
            "工资个人所得税和社会保险",
            "地方减免",
            "研发加计扣除和其他专项优惠",
            "以前年度亏损、无票成本和其他纳税调整",
        ],
    }


def self_test() -> int:
    first = calculate(
        Decimal("300000"),
        Decimal("60000"),
        "exempt",
    )
    assert first["vat"] == "0.00"
    assert first["individual_business"]["pit_after_50_percent_relief"] == "18750.00"
    assert first["qualified_small_low_profit_company"][
        "total_income_tax_if_all_distributed"
    ] == "57600.00"

    second = calculate(
        Decimal("1600000"),
        Decimal("1000000"),
        "small-1-percent",
    )
    assert second["vat"] == "16000.00"
    assert second["individual_business"]["pit_after_50_percent_relief"] == "72250.00"
    assert second["qualified_small_low_profit_company"][
        "total_income_tax_if_all_distributed"
    ] == "144000.00"
    print("Tax scenario self-test passed: 2 reference scenarios.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revenue", type=Decimal)
    parser.add_argument("--costs", type=Decimal)
    parser.add_argument(
        "--vat-treatment",
        choices=("exempt", "small-1-percent", "not-calculated"),
        default="not-calculated",
    )
    args = parser.parse_args()
    if args.revenue is None and args.costs is None:
        return self_test()
    if args.revenue is None or args.costs is None:
        parser.error("--revenue and --costs must be provided together")
    result = calculate(args.revenue, args.costs, args.vat_treatment)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
