"""Portable, definition-only Ethogram schema. No event/identity data is exchanged."""
import csv
import json
from dataclasses import asdict,dataclass,fields
from pathlib import Path
from .ethogram import EthogramDefinition

COLUMNS=tuple(f.name for f in fields(EthogramDefinition))
REQUIRED=("code","name","definition","dimension")
MAX_ROWS=20000
MAX_BYTES=25*1024*1024

@dataclass(frozen=True)
class ImportRow:
    number:int
    spec:EthogramDefinition|None
    error:str|None=None


def _csv_text(value):
    if value is None:return ""
    if isinstance(value,bool):return "true" if value else "false"
    if isinstance(value,(list,dict)):return json.dumps(value,ensure_ascii=False)
    # Protect spreadsheet users from formulas and keep this writer's round-trip lossless.
    if value.startswith("'") or value.lstrip().startswith(("=","+","-","@","\t","\r")):return "'"+value
    return value


def _csv_unescape(value):
    if isinstance(value,str) and value.startswith("'") and (value[1:].startswith("'") or value[1:].lstrip().startswith(("=","+","-","@","\t","\r"))):
        return value[1:]
    return value


def parse_records(records):
    seen=set();out=[]
    for n,row in enumerate(records,2):
        if len(out)>=MAX_ROWS:raise ValueError("Too many definitions")
        try:
            if not isinstance(row,dict) or set(row)-set(COLUMNS):raise ValueError("Unexpected columns")
            if any(row.get(k) in (None,"") for k in REQUIRED):raise ValueError("Required code, name, definition and dimension")
            v=dict(row)
            for k in ("exclusive_group","shortcut","operational_profile"):
                v[k]=v.get(k) or None
            if v.get("color") in (None,""):v["color"]="#3498DB"
            active=v.get("is_active",True)
            if active is None or active=="":active=True
            elif isinstance(active,str):active={"true":True,"false":False}.get(active.strip().lower())
            v["is_active"]=active
            v["parent_code"]=v.get("parent_code") or None
            v["event_kind"]=v.get("event_kind") or "any"
            for k,default in (("alternate_shortcuts",[]),("custom_fields",{})):
                item=v.get(k)
                v[k]=default if item is None or item=="" else json.loads(item) if isinstance(item,str) else item
            spec=EthogramDefinition(**v)
            if spec.code in seen:raise ValueError("Duplicate code in file")
            seen.add(spec.code);out.append(ImportRow(n,spec))
        except (ValueError,TypeError) as exc:out.append(ImportRow(n,None,str(exc)))
    return tuple(out)


def validate_mapping(headers, mapping=None):
    """Map unique source headers to canonical fields; None explicitly ignores a column."""
    headers=tuple(headers)
    if not headers or any(not isinstance(h,str) or not h.strip() for h in headers) or len(set(headers))!=len(headers):
        raise ValueError("Headers must be unique nonempty text")
    if mapping is None:
        mapping={h:h for h in headers}
    if not isinstance(mapping,dict) or set(mapping)!=set(headers):
        raise ValueError("Map every source column (or explicitly ignore it)")
    targets=[v for v in mapping.values() if v is not None]
    if any(v not in COLUMNS for v in targets) or len(set(targets))!=len(targets) or not set(REQUIRED)<=set(targets):
        raise ValueError("Map required columns and avoid duplicate destinations")
    return dict(mapping)


def _workbook(path):
    from openpyxl import load_workbook
    from zipfile import ZipFile
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>100*1024*1024:
            raise ValueError("Workbook too large")
    return load_workbook(path,read_only=True,data_only=False,keep_links=False)


def _size(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError("Definition file too large")
    return path


def file_headers(path):
    """Inspect only the first row of CSV/Excel for the mapping dialog."""
    path=_size(path)
    if path.suffix.lower()==".csv":
        with path.open(encoding="utf-8-sig",newline="") as stream:
            headers=next(csv.reader(stream),[])
    elif path.suffix.lower()==".xlsx":
        book=_workbook(path)
        try:
            sheet=book["Ethogram"] if "Ethogram" in book.sheetnames else book.active
            cells=next(sheet.iter_rows(),())
            if any(c.data_type=="f" for c in cells):raise ValueError("Formula headers not allowed")
            headers=[c.value for c in cells]
        finally:book.close()
    else:raise ValueError("Mapping is available for CSV and Excel")
    if not headers or any(not isinstance(h,str) or not h.strip() for h in headers) or len(set(headers))!=len(headers):
        raise ValueError("Headers must be unique nonempty text")
    return tuple(headers)


def read_file(path, *, mapping=None):
    path=_size(path)
    suffix=path.suffix.lower()
    if suffix==".json":
        if mapping is not None:raise ValueError("JSON uses canonical schema")
        obj=json.loads(path.read_text(encoding="utf-8-sig"))
        from .ethogram_templates import SCHEMA,verify_template
        if isinstance(obj,dict) and obj.get("schema")==SCHEMA:
            return tuple(ImportRow(i+2,s) for i,s in enumerate(verify_template(obj)))
        if not isinstance(obj,dict) or set(obj)!={"schema","definitions"} or obj["schema"]!="ubaas-ethogram-v1" or not isinstance(obj["definitions"],list):
            raise ValueError("Expected UBAAS ethogram v1 JSON")
        return parse_records(obj["definitions"])
    if suffix==".csv":
        with path.open(encoding="utf-8-sig",newline="") as stream:
            reader=csv.reader(stream)
            headers=next(reader,[])
            mapped=validate_mapping(headers,mapping)
            def records():
                for cells in reader:
                    if not cells:yield {};continue
                    if len(cells)!=len(headers):yield {"invalid-row-width":True};continue
                    yield {mapped[k]:_csv_unescape(v) for k,v in zip(headers,cells) if mapped[k] is not None}
            return parse_records(records())
    if suffix==".xlsx":
        book=_workbook(path)
        try:
            sheet=book["Ethogram"] if "Ethogram" in book.sheetnames else book.active
            stream=sheet.iter_rows()
            cells=next(stream,())
            if any(c.data_type=="f" for c in cells):raise ValueError("Formula headers not allowed")
            headers=[c.value for c in cells]
            mapped=validate_mapping(headers,mapping)
            def records():
                for cells in stream:
                    # Keep blank rows in the result to preserve worksheet row numbers.
                    if any(c.data_type=="f" for c in cells):yield {"formula-not-allowed":True};continue
                    yield {mapped[k]:c.value for k,c in zip(headers,cells) if mapped[k] is not None}
            return parse_records(records())
        finally:book.close()
    raise ValueError("Choose .json, .csv or .xlsx")


def write_file(path,specs):
    path=Path(path);suffix=path.suffix.lower();rows=[asdict(x) for x in specs]
    if suffix==".json":
        path.write_text(json.dumps({"schema":"ubaas-ethogram-v1","definitions":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    elif suffix==".csv":
        with path.open("w",encoding="utf-8-sig",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=COLUMNS);writer.writeheader()
            writer.writerows({k:_csv_text(v) for k,v in row.items()} for row in rows)
    elif suffix==".xlsx":
        from openpyxl import Workbook
        book=Workbook();sheet=book.active;sheet.title="Ethogram";sheet.append(COLUMNS)
        for row in rows:
            sheet.append([json.dumps(row[k],ensure_ascii=False) if isinstance(row[k],(list,dict)) else row[k] for k in COLUMNS])
            for c in sheet[sheet.max_row]:
                if isinstance(c.value,str):c.data_type="s"
        sheet.freeze_panes="A2";sheet.auto_filter.ref=sheet.dimensions
        book.save(path)
    else:raise ValueError("Choose .json, .csv or .xlsx")
