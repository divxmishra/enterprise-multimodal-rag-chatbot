"""Build frontend/samples/Nimbus_Employee_Handbook.pdf: a fictional 3-page handbook for testers.

No dependencies: writes a minimal valid PDF with Helvetica text.  python scripts/make_demo_pdf.py
"""
from pathlib import Path

PAGES = [
    ("NIMBUS TECHNOLOGIES - EMPLOYEE HANDBOOK 2026", [
        "FICTIONAL DEMO DOCUMENT - not a real company. For testing the RAG chatbot only.",
        "",
        "Page 1: Working hours and attendance",
        "",
        "Standard working hours are 9:30 am to 6:30 pm, Monday to Friday.",
        "Core hours, when every employee must be available, are 11 am to 4 pm.",
        "Employees may work from home on Mondays and Fridays.",
        "Wednesday is the all-hands office day; the company lunch is served at 1 pm.",
        "Late arrival more than 3 times in a month must be explained to your manager.",
        "",
        "Probation lasts 6 months for all new joiners.",
        "During probation the notice period is 15 days; after confirmation it is 60 days.",
    ]),
    ("Page 2: Pay, bonus and benefits", [
        "Salaries are credited on the 28th of every month.",
        "If the 28th is a holiday, salary is credited on the previous working day.",
        "The annual performance bonus is paid in June and is up to 15 percent of base salary.",
        "",
        "Health insurance covers the employee, spouse, two children and parents,",
        "with a family cover of 7 lakh rupees per year.",
        "The learning budget is 40000 rupees per employee per year, for courses and books.",
        "The internet allowance for remote days is 1000 rupees per month.",
        "Employees can refer friends: the referral bonus is 50000 rupees after the",
        "new hire completes 3 months.",
    ]),
    ("Page 3: Leave, IT and contacts", [
        "Annual leave: 20 days per year. Sick leave: 10 days per year.",
        "Up to 5 unused annual leave days can be carried into the next year.",
        "Every employee gets one paid day off on their birthday.",
        "",
        "Laptops: a MacBook or ThinkPad is issued on day one and refreshed every 4 years.",
        "Lost devices must be reported to it-help@nimbus.example within 2 hours.",
        "",
        "HR contact: hr@nimbus.example. Payroll questions: payroll@nimbus.example.",
        "The office is at 4th floor, Orbit Tower, Hyderabad.",
        "The office is closed on 26 January, 15 August, 2 October and Diwali.",
    ]),
]


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build() -> bytes:
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    n = len(PAGES)
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(n))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode())
    font_id, bold_id = 3 + n * 2, 4 + n * 2
    for i, (heading, lines) in enumerate(PAGES):
        ops = [f"BT /F2 15 Tf 60 760 Td ({_escape(heading)}) Tj ET", "BT /F1 11 Tf 60 728 Td 16 TL"]
        for line in lines:
            ops.append(f"({_escape(line)}) Tj T*")
        ops.append("ET")
        ops.append(f"BT /F1 9 Tf 60 40 Td (Nimbus Technologies handbook - page {i + 1} of {n} - fictional) Tj ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + i * 2} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R /F2 {bold_id} 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "frontend" / "samples" / "Nimbus_Employee_Handbook.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(build())
    print(target)
