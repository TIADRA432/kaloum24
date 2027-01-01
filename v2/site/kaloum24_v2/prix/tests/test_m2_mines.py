"""Tests du Sprint M2 : cours mondiaux des matières premières minières (World Bank Pink Sheet)."""
from datetime import date
from decimal import Decimal
import io
import tempfile
import zipfile

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.prix.mines import (
    extraire_url_pink_sheet,
    importer_pink_sheet_xlsx,
    parser_pink_sheet_xlsx,
)
from kaloum24_v2.prix.models import Observation, Pays, Produit, TauxChange


def _fabriquer_pink_sheet_xlsx_minimal() -> bytes:
    """Construit un classeur .xlsx minimal en mémoire simulant 'Monthly Prices'."""
    shared = [
        "Monthly Prices",
        "Crude oil, Brent",
        "Aluminum",
        "Iron ore, cfr spot",
        "Copper",
        "Nickel",
        "Zinc",
        "Gold",
        "Silver",
        "2021M12",
        "2025M11",
        "2026M10",
        "2026M11",
    ]
    idx = {s: i for i, s in enumerate(shared)}

    def s_cell(ref, val):
        return f'<c r="{ref}" t="s"><v>{idx[val]}</v></c>'

    def n_cell(ref, val):
        return f'<c r="{ref}"><v>{val}</v></c>'

    sheet_rows = [
        f'<row r="1">{s_cell("A1", "Monthly Prices")}</row>',
        (
            '<row r="5">'
            + s_cell("B5", "Crude oil, Brent")
            + s_cell("BK5", "Aluminum")
            + s_cell("BL5", "Iron ore, cfr spot")
            + s_cell("BM5", "Copper")
            + s_cell("BP5", "Nickel")
            + s_cell("BQ5", "Zinc")
            + s_cell("BR5", "Gold")
            + s_cell("BT5", "Silver")
            + "</row>"
        ),
        (
            '<row r="7">'
            + s_cell("A7", "2021M12")
            + n_cell("B7", "74.0")
            + n_cell("BK7", "2690")
            + n_cell("BL7", "110.5")
            + n_cell("BR7", "1780")
            + "</row>"
        ),
        (
            '<row r="8">'
            + s_cell("A8", "2025M11")
            + n_cell("B8", "80.0")
            + n_cell("BK8", "2800")
            + n_cell("BL8", "100.0")
            + n_cell("BM8", "9500")
            + n_cell("BP8", "16000")
            + n_cell("BQ8", "3000")
            + n_cell("BR8", "2600")
            + n_cell("BT8", "31.0")
            + "</row>"
        ),
        (
            '<row r="9">'
            + s_cell("A9", "2026M10")
            + n_cell("B9", "125.0")
            + n_cell("BK9", "3061")
            + n_cell("BL9", "90.8")
            + n_cell("BM9", "14508")
            + n_cell("BP9", "15436")
            + n_cell("BQ9", "3818")
            + n_cell("BR9", "4105")
            + n_cell("BT9", "57.0")
            + "</row>"
        ),
        (
            '<row r="10">'
            + s_cell("A10", "2026M11")
            + n_cell("B10", "95.3")
            + n_cell("BK10", "3093")
            + n_cell("BL10", "90.6")
            + n_cell("BM10", "13109")
            + n_cell("BP10", "15646")
            + n_cell("BQ10", "3735")
            + n_cell("BR10", "3821")
            + n_cell("BT10", "47.4")
            + "</row>"
        ),
    ]

    ss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{s}</t></si>" for s in shared)
        + "</sst>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        '<sheet name="Mismatch Details" sheetId="1" r:id="rId1"/>'
        '<sheet name="Monthly Prices" sheetId="2" r:id="rId2"/>'
        "</sheets></workbook>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="x" Target="worksheets/sheet2.xml"/>'
        "</Relationships>"
    )
    sheet2_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(sheet_rows)}</sheetData></worksheet>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", ss_xml)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet/>")
        zf.writestr("xl/worksheets/sheet2.xml", sheet2_xml)
    return buf.getvalue()


class MinesM2Tests(TestCase):
    def test_extraire_url_pink_sheet_anti_ssrf(self):
        bon_html = (
            '<a href="https://thedocs.worldbank.org/en/doc/abc123/related/CMO-Historical-Data-Monthly.xlsx">DL</a>'
        )
        self.assertEqual(
            extraire_url_pink_sheet(bon_html),
            "https://thedocs.worldbank.org/en/doc/abc123/related/CMO-Historical-Data-Monthly.xlsx",
        )
        mauvais_html = '<a href="https://evil.example/CMO-Historical-Data-Monthly.xlsx">DL</a>'
        self.assertIsNone(extraire_url_pink_sheet(mauvais_html))

    def test_parser_et_importer_pink_sheet_xlsx_idempotent(self):
        xlsx = _fabriquer_pink_sheet_xlsx_minimal()
        items = parser_pink_sheet_xlsx(xlsx, depuis_annee=2022)
        dates = sorted({i["date"] for i in items})
        self.assertEqual(dates, [date(2025, 11, 1), date(2026, 10, 1), date(2026, 11, 1)])
        self.assertEqual(len(items), 24)  # 8 séries * 3 mois

        aj1 = importer_pink_sheet_xlsx(xlsx, depuis_annee=2022)
        self.assertEqual(aj1, 24)
        aj2 = importer_pink_sheet_xlsx(xlsx, depuis_annee=2022)
        self.assertEqual(aj2, 0)

        wld = Pays.objects.get(iso3="WLD")
        or_prod = Produit.objects.get(code="wb_gold")
        self.assertEqual(or_prod.categorie, "mines")
        self.assertEqual(or_prod.niveau_defaut, "international")
        obs = Observation.objects.get(produit=or_prod, date=date(2026, 11, 1))
        self.assertEqual(obs.pays, wld)
        self.assertEqual(obs.niveau_prix, "international")
        self.assertEqual(obs.devise, "USD")
        self.assertEqual(obs.prix, Decimal("3821.00"))

    def test_vue_mines_api_et_commande_cli(self):
        xlsx = _fabriquer_pink_sheet_xlsx_minimal()
        TauxChange.objects.create(
            date=date(2026, 11, 1),
            devise_base="GNF",
            devise="USD",
            cours=Decimal("8700"),
        )
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(xlsx)
            tmp_path = tmp.name

        out = io.StringIO()
        call_command(
            "importer_horus_mondial",
            "--source",
            "pink_sheet_xlsx",
            "--fichier",
            tmp_path,
            "--depuis",
            "2022",
            stdout=out,
        )
        self.assertIn("24 nouveau(x)", out.getvalue())

        # Seconde exécution = idempotente
        out2 = io.StringIO()
        call_command(
            "importer_horus_mondial",
            "--source",
            "pink_sheet_xlsx",
            "--fichier",
            tmp_path,
            "--depuis",
            "2022",
            stdout=out2,
        )
        self.assertIn("0 nouveau(x)", out2.getvalue())

        # Vue publique /prix/mines/
        r = self.client.get(reverse("prix_mines"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertNotIn('style="', main_part)
        self.assertIn("Or (LBMA / Banque mondiale)", main_part)
        self.assertIn("Minerai de fer CFR spot", main_part)
        self.assertIn("Aluminium LME", main_part)
        self.assertIn("bauxite brute", main_part)
        self.assertIn("<polyline", main_part)
        self.assertIn("GNF", main_part)

        # API publique /api/horus/v1/mines/
        r_api = self.client.get(reverse("horus_api_mines"))
        self.assertEqual(r_api.status_code, 200)
        self.assertIn("max-age=300", r_api["Cache-Control"])
        payload = r_api.json()
        self.assertEqual(payload["niveau_prix"], "international")
        self.assertEqual(payload["count"], 7)  # 7 séries minières (Brent reste dans categorie=energie)
        self.assertTrue(all(s["niveau_prix"] == "international" and s["pays"] == "WLD" for s in payload["results"]))
        self.assertIn("bauxite", payload["avertissement_methodologique"].lower())

        # Index API liste bien l'endpoint mines
        r_idx = self.client.get(reverse("horus_api_index"))
        self.assertIn("mines", r_idx.json()["endpoints"])
