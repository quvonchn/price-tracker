"""The Excel file behind the Download button: latest prices, Investing.com, exchange prices by day and month, relationship."""
import pandas as pd
from openpyxl.styles import Alignment, Font


def number_format(column):
    if column.endswith("/t") or column == "Price":
        return "#,##0.00"
    if column.endswith("change") or column == "Change in a year":
        return "0.00%"
    return {
        "Date": "yyyy-mm-dd",
        "Price date": "yyyy-mm-dd",
        "Month": "mmm yyyy",
        "Fetched at (Tashkent)": "yyyy-mm-dd hh:mm",
        "Same direction": "0%",
    }.get(column, "General")


def latest_sheet(investing, exchange, fetched_at):
    """The Investing.com prices first, then the exchange prices."""
    rows = [(m, "Investing.com", row, pd.Timestamp(row["fetched_at"])) for m, row in investing.items()]
    rows += [(m, row["source"], row, fetched_at) for m, row in exchange.items()]
    return pd.DataFrame(
        [
            {
                "Material": material,
                "Source": source,
                "Price": row["price"],
                "Currency": row["currency"],
                "Unit": "tonne",
                "Price date": pd.Timestamp(row["date"]),
                "Daily change": None if row["change"] is None else row["change"] / 100,
                "Change in a year": row["year_change"] / 100 if "year_change" in row else None,
                "Fetched at (Tashkent)": fetched.tz_localize(None).floor("s"),
            }
            for material, source, row, fetched in rows
        ]
    ).set_index("Material")


def investing_sheet(pages, currency):
    """Every daily price read from the two Investing.com pages."""
    table = pd.DataFrame({f"{m}, {currency[m]}/t": pd.Series(page["daily"]) for m, page in pages.items()})
    table.index = pd.to_datetime(table.index)
    return table.sort_index(ascending=False).rename_axis("Date")


def daily_sheet(prices, changes, switched, currency):
    columns = {}
    for material in prices:
        columns[f"{material}, {currency[material]}/t"] = prices[material]
        columns[f"{material} change"] = changes[material]
    table = pd.concat(columns, axis=1, sort=True)
    table["PVC contract switched"] = switched.reindex(table.index).map({True: "yes"})
    return table[::-1].rename_axis("Date")


def monthly_sheet(months, currency):
    columns = {}
    for material, table in months.items():
        for column, label in (("mean", "average"), ("min", "lowest"), ("max", "highest"), ("last", "last")):
            columns[f"{material} {label}, {currency[material]}/t"] = table[column]
        columns[f"{material} change"] = table["change"]
    table = pd.concat(columns, axis=1, sort=True)
    table.index = table.index.to_period("M").to_timestamp()
    return table[::-1].rename_axis("Month")


def relationship_sheet(link):
    return pd.DataFrame(
        [
            {
                "Changes compared": step.capitalize(),
                "Number of changes": row["n"],
                "Correlation": row["r"],
                "Same direction": row["same_direction"] / 100,
                "Reading": row["reading"],
            }
            for step, row in link.items()
        ]
    ).set_index("Changes compared")


def write(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "B2"
            for header, *cells in sheet.columns:
                header.font = Font(bold=True)
                header.alignment = Alignment(wrap_text=True, vertical="top")
                shown_as = number_format(header.value)
                longest = max([len(shown_as)] + [len(c.value) for c in cells if isinstance(c.value, str)])
                sheet.column_dimensions[header.column_letter].width = max(14, longest + 2)
                for cell in cells:
                    cell.number_format = shown_as
