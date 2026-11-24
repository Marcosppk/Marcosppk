#!/usr/bin/env python3
"""
TeclaDance - ferramenta de engenharia reversa de dispositivos USB HID.

Uso:
  python hid_recon.py list                       # lista todos os dispositivos HID
  python hid_recon.py desc  VID:PID [-i N]       # baixa e decodifica o report descriptor
  python hid_recon.py sniff VID:PID [-i N] [-o log.csv]   # captura reports em tempo real
  python hid_recon.py feature VID:PID [-i N] [--ids 0-15] # tenta ler feature reports

Dependência:  pip install hidapi
"""
import argparse
import csv
import sys
import time

try:
    import hid
except ImportError:
    sys.exit("Instale a dependência:  pip install hidapi")


# ---------------------------------------------------------------- utilidades
def hexs(data):
    return " ".join(f"{b:02x}" for b in data)


def parse_vidpid(s):
    vid, pid = s.split(":")
    return int(vid, 16), int(pid, 16)


def find_device(vidpid, interface=None, usage_page=None):
    vid, pid = parse_vidpid(vidpid)
    devs = [d for d in hid.enumerate(vid, pid)]
    if interface is not None:
        devs = [d for d in devs if d["interface_number"] == interface]
    if usage_page is not None:
        devs = [d for d in devs if d["usage_page"] == usage_page]
    if not devs:
        sys.exit(f"Nenhum dispositivo {vidpid} encontrado (com esses filtros).")
    if len(devs) > 1:
        print(f"[!] {len(devs)} interfaces encontradas, usando a primeira. "
              "Use -i N ou --page para escolher:")
        for d in devs:
            print(f"    if={d['interface_number']} page=0x{d['usage_page']:04x} "
                  f"usage=0x{d['usage']:04x} path={d['path']!r}")
    return devs[0]


def open_device(info):
    dev = hid.device()
    try:
        dev.open_path(info["path"])
    except OSError as e:
        sys.exit(
            f"Falha ao abrir: {e}\n"
            "  Linux:   rode com sudo ou crie uma regra udev para /dev/hidraw*\n"
            "  macOS:   dê permissão de 'Monitoramento de Entrada' ao Terminal\n"
            "  Windows: teclados/mouses são bloqueados pelo sistema; use a\n"
            "           interface 'vendor' (page >= 0xff00) ou USBPcap+Wireshark"
        )
    return dev


# ----------------------------------------------------------------- comandos
def cmd_list(args):
    seen = hid.enumerate()
    seen.sort(key=lambda d: (d["vendor_id"], d["product_id"], d["interface_number"]))
    print(f"{'VID:PID':10} {'if':>3} {'page':>6} {'usage':>6}  fabricante / produto")
    for d in seen:
        page = d["usage_page"]
        tag = ""
        if page == 0x01 and d["usage"] == 0x06:
            tag = "  [teclado]"
        elif page == 0x0C:
            tag = "  [consumer/multimídia]"
        elif page >= 0xFF00:
            tag = "  [VENDOR - interessante!]"
        print(f"{d['vendor_id']:04x}:{d['product_id']:04x} {d['interface_number']:>3} "
              f"0x{page:04x} 0x{d['usage']:04x}  "
              f"{d['manufacturer_string'] or '?'} / {d['product_string'] or '?'}{tag}")


def cmd_desc(args):
    info = find_device(args.device, args.interface, args.page)
    dev = open_device(info)
    try:
        raw = bytes(dev.get_report_descriptor())
    except AttributeError:
        sys.exit("Sua versão do hidapi não suporta get_report_descriptor; "
                 "atualize:  pip install -U hidapi")
    finally:
        dev.close()
    print(f"Report descriptor ({len(raw)} bytes):\n{hexs(raw)}\n")
    for line in decode_descriptor(raw):
        print(line)
    if args.save:
        open(args.save, "wb").write(raw)
        print(f"\nSalvo em {args.save}")


def cmd_sniff(args):
    info = find_device(args.device, args.interface, args.page)
    dev = open_device(info)
    dev.set_nonblocking(False)
    writer = None
    if args.output:
        fh = open(args.output, "w", newline="")
        writer = csv.writer(fh)
        writer.writerow(["t", "len", "hex"])
    print("Capturando... aperte as teclas uma por vez. Ctrl+C para sair.\n")
    prev = None
    t0 = time.time()
    try:
        while True:
            data = dev.read(64, timeout_ms=1000)
            if not data:
                continue
            t = time.time() - t0
            # marca os bytes que mudaram em relação ao report anterior
            if prev is not None and len(prev) == len(data):
                diff = " ".join(f"{b:02x}" if b != p else ".."
                                for b, p in zip(data, prev))
            else:
                diff = hexs(data)
            print(f"{t:9.3f}s  [{len(data):2}]  {hexs(data)}\n{'':18}{diff}")
            if writer:
                writer.writerow([f"{t:.4f}", len(data), hexs(data)])
            prev = data
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
        if writer:
            fh.close()
            print(f"\nLog salvo em {args.output}")


def cmd_feature(args):
    info = find_device(args.device, args.interface, args.page)
    dev = open_device(info)
    lo, hi = (int(x, 0) for x in args.ids.split("-"))
    for rid in range(lo, hi + 1):
        try:
            data = dev.get_feature_report(rid, 65)
            if data:
                print(f"feature 0x{rid:02x}: [{len(data)}] {hexs(data)}")
        except (OSError, ValueError):
            pass
    dev.close()


# ------------------------------------------- decodificador de report descriptor
MAIN = {0x8: "Input", 0x9: "Output", 0xB: "Feature", 0xA: "Collection", 0xC: "End Collection"}
GLOBAL = {0x0: "Usage Page", 0x1: "Logical Min", 0x2: "Logical Max", 0x3: "Physical Min",
          0x4: "Physical Max", 0x5: "Unit Exponent", 0x6: "Unit", 0x7: "Report Size",
          0x8: "Report ID", 0x9: "Report Count", 0xA: "Push", 0xB: "Pop"}
LOCAL = {0x0: "Usage", 0x1: "Usage Min", 0x2: "Usage Max", 0x3: "Designator Idx",
         0x7: "String Idx"}
PAGES = {0x01: "Generic Desktop", 0x07: "Keyboard/Keypad", 0x08: "LED", 0x09: "Button",
         0x0C: "Consumer"}
COLL = {0: "Physical", 1: "Application", 2: "Logical", 3: "Report"}


def decode_descriptor(raw):
    i, depth, out = 0, 0, []
    while i < len(raw):
        b = raw[i]
        size = (0, 1, 2, 4)[b & 3]
        typ = (b >> 2) & 3
        tag = b >> 4
        val_bytes = raw[i + 1:i + 1 + size]
        val = int.from_bytes(val_bytes, "little") if size else 0
        item = {0: MAIN, 1: GLOBAL, 2: LOCAL}.get(typ, {}).get(tag, f"?(0x{b:02x})")
        extra = ""
        if item == "Usage Page":
            extra = PAGES.get(val, "Vendor" if val >= 0xFF00 else "")
        elif item == "Collection":
            extra = COLL.get(val, "")
        elif item in ("Input", "Output", "Feature"):
            extra = ",".join([("Const" if val & 1 else "Data"),
                              ("Var" if val & 2 else "Array"),
                              ("Rel" if val & 4 else "Abs")])
        if item == "End Collection":
            depth -= 1
        out.append(f"{hexs(raw[i:i + 1 + size]):15} {'  ' * depth}{item} "
                   f"(0x{val:x}) {extra}".rstrip())
        if item == "Collection":
            depth += 1
        i += 1 + size
    return out


# ----------------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description="TeclaDance - recon de USB HID")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("desc", "sniff", "feature"):
        s = sub.add_parser(name)
        s.add_argument("device", help="VID:PID em hexa, ex. 046d:c31c")
        s.add_argument("-i", "--interface", type=int)
        s.add_argument("--page", type=lambda x: int(x, 0), help="usage page, ex. 0xff00")
        if name == "desc":
            s.add_argument("--save", help="salvar descriptor binário")
        if name == "sniff":
            s.add_argument("-o", "--output", help="salvar log CSV")
        if name == "feature":
            s.add_argument("--ids", default="0-15", help="faixa de report IDs")
    args = p.parse_args()
    {"list": cmd_list, "desc": cmd_desc, "sniff": cmd_sniff, "feature": cmd_feature}[args.cmd](args)


if __name__ == "__main__":
    main()
