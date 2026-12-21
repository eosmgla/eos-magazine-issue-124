"""Import the ten publicly published EOS magazine issues for 2022 and 2023."""
import concurrent.futures
import hashlib
import io
import json
import time
import urllib.request
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
ISSUES = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))

def fetch_issue(issue):
    result = dict(issue)
    try:
        data = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(issue["source_pdf"], headers={"User-Agent": "EOS-Magazine-Archive/1.0"})
                with urllib.request.urlopen(req, timeout=120) as response:
                    if urllib.parse.urlparse(response.url).hostname not in {"eos.org.eg", "www.eos.org.eg"}:
                        raise ValueError("Unexpected download destination")
                    data = response.read(95 * 1024 * 1024 + 1)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(3 * (attempt + 1))
        if len(data) > 95 * 1024 * 1024:
            raise ValueError("PDF exceeds ordinary Git file size budget")
        if not data.startswith(b"%PDF-"):
            raise ValueError("The server did not return a PDF")
        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)
        if page_count < 20:
            raise ValueError("Unexpectedly short magazine PDF")
        output = ROOT / issue["pdf_path"]
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
        text_output = output.with_suffix(".txt")
        with text_output.open("w", encoding="utf-8") as text_file:
            text_file.write("مجلة مواصفات وجودة — العدد " + str(issue["issue"]) + " — " + str(issue["year"]) + "\n")
            text_file.write("المصدر: " + issue["source_pdf"] + "\n")
            text_file.write("نص مستخرج آليًا؛ راجع PDF عند اضطراب ترتيب الأعمدة أو الحروف العربية.\n")
            for number, page in enumerate(reader.pages, 1):
                text_file.write("\n\n===== PDF PAGE " + str(number) + " =====\n\n")
                text_file.write(page.extract_text() or "[No extractable text on this page]")
        result.update(status="downloaded", pages=page_count, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), text_path=str(text_output.relative_to(ROOT)))
        print("Downloaded", issue["issue"], len(data), "bytes,", page_count, "pages", flush=True)
    except Exception as exc:
        result.update(status="failed", error=str(exc))
        print("Failed", issue["issue"], str(exc), flush=True)
    return result

def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(fetch_issue, ISSUES))
    (ROOT / "import-status.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# الأعداد المحملة", "", "| السنة | العدد | الشهر | PDF | النص | الصفحات | الحالة |", "|---|---|---|---|---|---|---|"]
    for item in results:
        if item["status"] == "downloaded":
            lines.append("| {year} | {issue} | {month} | [PDF]({pdf_path}) | [نص]({text_path}) | {pages} | تم التحقق |".format(**item))
        else:
            lines.append("| {year} | {issue} | {month} | [المصدر]({source_pdf}) | — | — | تعذر التنزيل |".format(**item))
    (ROOT / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if any(item["status"] != "downloaded" for item in results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
