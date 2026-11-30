"""Best-effort local OCR of the page-one address area (macOS only)."""
import io, os, re, subprocess, sys, tempfile
from pathlib import Path
import pypdfium2

def render_page(pdf_bytes, index=0, crop_address=False):
    pdf=pypdfium2.PdfDocument(pdf_bytes)
    image=pdf[index].render(scale=2).to_pil()
    if crop_address:
        w,h=image.size; image=image.crop((int(w*.68),int(h*.06),w,int(h*.14)))
    out=io.BytesIO(); image.save(out,format='PNG'); return out.getvalue()

def corrupted(text):
    # Common broken glyph mapping in mixed Latin PDF text; ordinary accents are fine.
    tokens=re.findall(r'\S+',text)
    bad=sum(bool(re.search(r'[\u0100-\u024f\u0370-\u052f]',t)) and bool(re.search(r'[A-Za-z0-9]',t)) for t in tokens)
    return len(text.strip())<40 or bad>=2 or len(re.findall(r'[\u0100-\u024f]',text))>20 or '\ufffd' in text

def location_from_ocr(text):
    lines=[line.strip(' ,') for line in text.splitlines() if line.strip()]
    # Use only the location fragment after a comma, avoiding names, street and building number.
    for i,line in enumerate(lines):
        if ',' in line and not re.search(r'OUR ADDRESS|VAT|LANDLORD',line,re.I):
            fragment=line.rsplit(',',1)[-1].strip(" ,")
            if re.match(r'^[A-Za-z][A-Za-z\s\'’.-]{2,50}$',fragment) and not re.fullmatch(r'\s*(UAE|UNITED ARAB EMIRATES)\s*',fragment,re.I):
                country=next((x for x in lines[i+1:i+3] if re.search(r'\bUAE\b|UNITED ARAB EMIRATES',x,re.I)), '')
                if country:
                    return fragment+', UAE', line+' / '+country
    return None

def local_location_ocr(image):
    if sys.platform!='darwin': return None
    try:
        with tempfile.TemporaryDirectory(prefix='utility-ocr-') as tmp:
            executable=Path(tmp)/'ocr'; img=Path(tmp)/'page.png'; img.write_bytes(image); img.chmod(0o600)
            subprocess.run(['clang','-fobjc-arc','-framework','Foundation','-framework','Vision','-framework','AppKit',str(Path(__file__).with_name('local_ocr.m')),'-o',str(executable)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
            result=subprocess.run([str(executable),str(img)],check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=30)
            return location_from_ocr(result.stdout.decode('utf-8',errors='replace'))
    except (OSError,subprocess.SubprocessError): return None
