"""Regenerate the synthetic eval invoices in eval/samples.

Every company, address, person, number and identifier here is invented; IBANs, VAT and tax
numbers are zero placeholders. TIFs are rendered as 200 dpi 1-bit Group 4 "scans" (slightly
skewed, with speckle) so the OCR path is exercised; the Australian invoice stays a born-digital PDF.

    python3 eval/generate_samples.py        # needs PyMuPDF and Pillow
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import fitz
from PIL import Image, ImageFilter

OUT = Path(__file__).parent / "samples"
A4 = (595, 842)
NUM = ' class="n"'

FREIBURG = ["Contoso Analytics GmbH", "Kaiser-Joseph-Straße 210", "79098 Freiburg", "Germany"]

INVOICES = [
    {
        "file": "01-en-tailspin-parts.tif",
        "title": "INVOICE",
        "vendor": ["Tailspin Parts Ltd", "Unit 4, Riverside Trading Estate", "Reading RG1 8AA",
                   "United Kingdom", "accounts@tailspin-parts.example"],
        "buyer_label": "Bill to",
        "buyer": FREIBURG,
        "meta": [("Invoice No.", "58210447"), ("Customer No.", "C-1180"),
                 ("Invoice date", "2026-03-04"), ("Payment terms", "30 days net")],
        "cols": ["Description", "Qty", "Unit price", "Amount"],
        "lines": [("Hydraulic pump seal kit", "4", "86.00", "344.00"),
                  ("Pressure gauge 0-16 bar", "2", "142.50", "285.00"),
                  ("Service labour (hours)", "3", "95.00", "285.00")],
        "totals": [("Net amount", "914.00 USD"), ("VAT 0% (reverse charge)", "0.00 USD"),
                   ("Total due", "914.00 USD")],
        "footer": "Please pay to IBAN GB00 TEST 0000 0000 0000 00, quoting invoice number 58210447.",
    },
    {
        "file": "02-es-suministros-lucerna.tif",
        "title": "FACTURA",
        "vendor": ["Suministros Lucerna S.L.", "Calle del Prado 14", "28014 Madrid", "España",
                   "CIF B00000000"],
        "buyer_label": "Cliente",
        "buyer": ["Contoso Analytics Iberia S.L.", "Calle de Alcalá 120", "28009 Madrid", "España"],
        "meta": [("Nº Factura", "B/40377"), ("Fecha", "12/02/2026"),
                 ("Forma de pago", "Transferencia a 60 días")],
        "cols": ["Concepto", "Cant.", "Precio", "IMPORTE EUR"],
        "lines": [("Papel A4 80 g (caja 5 paquetes)", "40", "21,50", "860,00"),
                  ("Tóner negro alta capacidad", "12", "74,90", "898,80")],
        "totals": [("Base imponible", "1.758,80"), ("IVA 21%", "369,35"),
                   ("TOTAL FACTURA", "2.128,15")],
        "footer": "Suministros Lucerna S.L. · IBAN ES00 0000 0000 0000 0000 0000",
    },
    {
        "file": "03-fr-ch-atelier-proseware.tif",
        "title": "FACTURE",
        "vendor": ["Atelier Proseware SA", "Rue du Rhône 48", "1204 Genève", "Suisse",
                   "TVA CHE-000.000.000"],
        "buyer_label": "Adresse de facturation",
        "buyer": ["Contoso Analytics Suisse Sàrl", "Avenue de la Gare 3", "1003 Lausanne", "Suisse"],
        "meta": [("Facture N°", "20460913"), ("Date", "28.01.2026"),
                 ("Échéance", "30 jours net")],
        "cols": ["Désignation", "Qté", "Prix unitaire", "Montant CHF"],
        "lines": [("Maintenance annuelle serveurs", "1", "4 800,00", "4 800,00"),
                  ("Licence logicielle (poste)", "5", "620,00", "3 100,00")],
        "totals": [("Sous-total HT", "7 900,00"), ("TVA 8,1 %", "639,90"),
                   ("Montant Total TTC CHF", "8 539,90")],
        "footer": "Merci de votre confiance. IBAN CH00 0000 0000 0000 0000 0",
    },
    {
        "file": "04-de-woodgrove-elektro.tif",
        "title": "RECHNUNG",
        "vendor": ["Woodgrove Elektrotechnik GmbH", "Bahnhofstraße 17", "35037 Marburg",
                   "Deutschland", "rechnung@woodgrove-elektro.example"],
        "buyer_label": "Rechnungsempfänger",
        "buyer": FREIBURG,
        "meta": [("Rechnungsnummer", "RE-2026-0193"), ("Rechnungsdatum", "16.02.2026"),
                 ("Zahlungsziel", "14 Tage netto")],
        "cols": ["Leistung", "Menge", "Einzelpreis", "Gesamt"],
        "lines": [("Installation LED-Beleuchtung Büro", "1", "2.340,00", "2.340,00"),
                  ("Material und Kleinteile", "1", "1.185,50", "1.185,50")],
        "totals": [("Nettobetrag", "3.525,50 EUR"), ("MwSt. 19 %", "669,85 EUR"),
                   ("Gesamtbetrag", "4.195,35 EUR")],
        "footer": "Bankverbindung: IBAN DE00 0000 0000 0000 0000 00 · USt-IdNr. DE000000000",
    },
    {
        "file": "05-el-litware-hellas.tif",
        "title": "ΤΙΜΟΛΟΓΙΟ",
        "vendor": ["Litware Hellas A.E.", "Λεωφ. Συγγρού 150", "17671 Αθήνα", "Ελλάδα",
                   "ΑΦΜ 000000000"],
        "buyer_label": "Πελάτης",
        "buyer": ["Contoso Analytics Hellas", "Οδός Ερμού 25", "10563 Αθήνα", "Ελλάδα"],
        "meta": [("Τιμολόγιο Αρ.", "7734"), ("Ημερομηνία", "03/02/2026")],
        "cols": ["Περιγραφή", "Ποσ.", "Τιμή", "Αξία"],
        "lines": [("Αναλώσιμα γραφείου", "1", "214,00", "214,00"),
                  ("Μεταφορικά", "1", "82,40", "82,40")],
        "totals": [("Καθαρή αξία", "296,40 €"), ("ΦΠΑ 24%", "71,14 €"),
                   ("Σύνολο", "367,54 €")],
        "footer": "Ευχαριστούμε για την προτίμηση.",
    },
    {
        "file": "06-nl-wingtip-autoverhuur.tif",
        "title": "FACTUUR",
        "vendor": ["Wingtip Autoverhuur B.V.", "Stationsplein 9", "3511 ED Utrecht", "Nederland",
                   "BTW NL000000000B00"],
        "buyer_label": "Factuuradres",
        "buyer": ["Contoso Analytics B.V.", "Keizersgracht 300", "1016 EZ Amsterdam", "Nederland"],
        "meta": [("Factuurnummer", "731204-01"), ("Factuurdatum", "22-01-2026"),
                 ("Huurovereenkomst", "Volkswagen Golf, 3 dagen")],
        "cols": ["Omschrijving", "Aantal", "Prijs", "Bedrag"],
        "lines": [("Huur Volkswagen Golf (per dag)", "3", "51,00", "153,00"),
                  ("Extra kilometers", "120", "0,25", "30,00")],
        "totals": [("Subtotaal", "183,00"), ("BTW 21%", "38,43"),
                   ("Factuurtotaal in EUR", "221,43")],
        "footer": "Gelieve binnen 14 dagen te betalen op IBAN NL00 TEST 0000 0000 00.",
    },
    {
        "file": "07-sv-nordvind-kyla.tif",
        "title": "FAKTURA",
        "vendor": ["Nordvind Kyla AB", "Industrigatan 5", "212 14 Malmö", "Sverige",
                   "Org.nr 000000-0000"],
        "buyer_label": "Faktureringsadress",
        "buyer": FREIBURG,
        "meta": [("Fakturanummer", "30918"), ("Fakturadatum", "2026-02-09"),
                 ("Avser", "Reparation av kylaggregat")],
        "cols": ["Beskrivning", "Antal", "À-pris", "Belopp"],
        "lines": [("Reparation kylaggregat (timmar)", "6", "850,00", "5 100,00"),
                  ("Köldmedium R32 (kg)", "2", "640,00", "1 280,00")],
        "totals": [("Netto", "6 380,00 SEK"), ("Moms 0 % (omvänd skattskyldighet)", "0,00 SEK"),
                   ("Summa att betala", "6 380,00 SEK")],
        "footer": "Betalningsvillkor 30 dagar. Bankgiro 000-0000.",
    },
    {
        "file": "08-pl-serwis-fabrikam.tif",
        "title": "FAKTURA VAT",
        "vendor": ["Serwis Fabrikam Sp. z o.o.", "ul. Jasnogórska 41", "42-200 Częstochowa",
                   "Polska", "NIP 000-000-00-00"],
        "buyer_label": "Nabywca",
        "buyer": ["Contoso Analytics Polska Sp. z o.o.", "ul. Prosta 51", "00-838 Warszawa",
                  "Polska"],
        "meta": [("Faktura VAT nr", "FS/118/2026"), ("Data wystawienia:", "2026-02-17"),
                 ("Zamówienie nr", "4500002231")],
        "cols": ["Nazwa", "Ilość", "Cena netto", "Wartość netto"],
        "lines": [("Naprawa drukarki kodów kreskowych", "1", "420,00", "420,00"),
                  ("Głowica drukująca 203 dpi", "1", "290,00", "290,00")],
        "totals": [("Razem netto", "710,00 PLN"), ("VAT 23%", "163,30 PLN"),
                   ("Razem do zapłaty:", "873,30 PLN")],
        "footer": "Termin płatności: 14 dni, przelew. Konto PL00 0000 0000 0000 0000 0000 0000",
    },
    {
        "file": "09-pl-adventure-works.tif",
        "title": "FAKTURA VAT",
        "vendor": ["Adventure Works Polska Sp. z o.o.", "ul. Mostowa 12", "61-854 Poznań",
                   "Polska", "NIP 000-000-00-00"],
        "buyer_label": "Nabywca",
        "buyer": ["Contoso Analytics Polska Sp. z o.o.", "ul. Prosta 51", "00-838 Warszawa",
                  "Polska"],
        "meta": [("Faktura VAT nr", "211/02/2026"), ("Data wystawienia:", "2026-02-24"),
                 ("ZAMÓWIENIE NR.", "4500718840")],
        "cols": ["Nazwa", "Ilość", "Cena netto", "Wartość netto"],
        "lines": [("Worki do odkurzacza (op. 10 szt.)", "60", "18,50", "1 110,00"),
                  ("Filtr HEPA do odkurzacza", "8", "45,00", "360,00")],
        "totals": [("Razem netto", "1 470,00 PLN"), ("VAT 23%", "338,10 PLN"),
                   ("Do zapłaty:", "1 808,10 PLN")],
        "footer": "Termin płatności: 21 dni, przelew.",
    },
    {
        "file": "10-en-au-northwind-industries.pdf",
        "title": "TAX INVOICE",
        "vendor": ["Northwind Industries Pty Ltd", "22 Harbour Street", "Sydney NSW 2000",
                   "Australia", "ABN 00 000 000 000"],
        "buyer_label": "Bill to",
        "buyer": ["Contoso Analytics Pty Ltd", "88 Collins Street", "Melbourne VIC 3000",
                  "Australia"],
        "meta": [("Invoice No.", "10452"), ("Date", "2 March 2026"), ("Terms", "14 days")],
        "cols": ["Description", "Qty", "Unit price", "Amount"],
        "lines": [("Conveyor belt, 12 m modular", "1", "1,950.00", "1,950.00"),
                  ("On-site installation", "1", "700.00", "700.00")],
        "totals": [("Subtotal", "2,650.00"), ("GST 10%", "265.00"), ("Total AUD", "2,915.00")],
        "footer": "Thank you for your business. BSB 000-000 Account 00000000",
    },
]

CSS = """
* { font-family: sans-serif; font-size: 10pt; }
h1 { font-size: 20pt; margin: 0 0 12pt 0; }
table { border-collapse: collapse; width: 100%; }
td, th { padding: 3pt 5pt; text-align: left; }
.lines th { border-bottom: 1pt solid black; }
.lines td.n, .lines th.n, .totals td.n { text-align: right; }
.totals td { padding: 2pt 5pt; }
.strong { font-weight: bold; }
"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;")


def cells(tag: str, values) -> str:
    return "".join(f"<{tag}{NUM if i else ''}>{esc(v)}</{tag}>" for i, v in enumerate(values))


def html(inv: dict) -> str:
    vendor = [f"<b>{esc(inv['vendor'][0])}</b>"] + [esc(x) for x in inv["vendor"][1:]]
    buyer = "<br>".join(esc(x) for x in inv["buyer"])
    meta = "<br>".join(f"<b>{esc(k)}</b> {esc(v)}" for k, v in inv["meta"])
    rows = "".join(f"<tr>{cells('td', r)}</tr>" for r in inv["lines"])
    last = len(inv["totals"]) - 1
    totals = "".join(
        "<tr" + (' class="strong"' if i == last else "") + f"><td></td><td>{esc(k)}</td>"
        f"<td{NUM}>{esc(v)}</td></tr>"
        for i, (k, v) in enumerate(inv["totals"])
    )
    return f"""
<h1>{esc(inv['title'])}</h1>
<table><tr>
  <td style="width:45%;vertical-align:top">{'<br>'.join(vendor)}</td>
  <td style="vertical-align:top">{meta}</td>
</tr></table>
<p><b>{esc(inv['buyer_label'])}</b><br>{buyer}</p>
<table class="lines"><tr>{cells('th', inv['cols'])}</tr>{rows}</table>
<p></p>
<table class="totals"><tr><td style="width:40%"></td><td></td><td></td></tr>{totals}</table>
<p></p><p>{esc(inv['footer'])}</p>
"""


def render_pdf(inv: dict) -> fitz.Document:
    doc = fitz.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_htmlbox(fitz.Rect(50, 50, A4[0] - 50, A4[1] - 50), html(inv), css=CSS)
    return doc


def to_scan(doc: fitz.Document, seed: int) -> Image.Image:
    rng = random.Random(seed)
    pix = doc[0].get_pixmap(dpi=200, colorspace=fitz.csGRAY)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    img = img.rotate(rng.uniform(-0.8, 0.8), resample=Image.BICUBIC, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    px = img.load()
    w, h = img.size
    for _ in range(1500):
        px[rng.randrange(w), rng.randrange(h)] = rng.choice((0, 90))
    return img.point(lambda v: 255 if v > 150 else 0).convert("1")


def main() -> None:
    for i, inv in enumerate(INVOICES):
        doc = render_pdf(inv)
        target = OUT / inv["file"]
        if target.suffix == ".pdf":
            doc.save(target, garbage=4, deflate=True)
        else:
            to_scan(doc, seed=i).save(target, compression="group4", dpi=(200, 200))
        print(target.name)


if __name__ == "__main__":
    main()
