"""Report source metadata counts without displaying contributor names or IDs."""
from pathlib import Path
from xml.etree.ElementTree import iterparse,ParseError
ROOT=Path(__file__).resolve().parent
for p in ROOT.glob('*.osm'):
    count=0;personal_tags=0;rows=0
    try:
        for _,el in iterparse(p,events=('end',)):
            if el.tag in ('node','way','relation'):
                rows+=1;count+=int('user' in el.attrib or 'uid' in el.attrib)
            if el.tag=='tag' and el.get('k','').lower() in ('contact:phone','phone','contact:email','email','addr:housenumber','addr:unit'):
                personal_tags+=1
            el.clear()
        print(f'{p.name}: {rows} map elements; {count} contributor metadata fields; {personal_tags} contact/address tags (review necessity and privacy).')
    except (OSError,ParseError) as e:print(f'{p.name}: could not inspect ({type(e).__name__})')
print('No raw values printed. Keep license attribution. Review original assets before final submission.')
