#!/usr/bin/env python3
"""Bundle du module SD8 Control natif et paquet pour l'installateur.

    python3 make_bundle.py --dll build/sd8_natif.dll --icone build/sd8_icone.png --sortie build

Produit :
  build/bundle/SD8 Control.bundle/  arborescence telle qu'installée dans
                                    %ProgramData%\\Waves Audio\\SoundGrid IO Modules
  build/sd8_paquet.bin              mêmes fichiers, concaténés pour setup.c :
                                    (u32 longueur, chemin UTF-8, u32 longueur, contenu)...,
                                    puis u32 0

Le .wfi suit le format lu par LV1 : en-tête XML, puis
« \\n\\0 », puis l'image ; CRC32 standard de l'image dans l'en-tête. Versions et
identité : docs/protocols/soundgrid/sd8-tunnel.md. Elles doivent rester égales à celles du
firmware (version annoncée) et de devices/sd8/driver.c (VENDEUR, APPAREIL, TUNNEL_VERSION), sinon
LV1 proposera une mise à jour ou ignorera le module.
"""
import argparse
import pathlib
import struct
import zlib

VENDEUR, APPAREIL = 11, 216
VERSION_MODULE = "1.0.1.1"          # = VERSION_MODULE de devices/sd8/driver.c
VERSION_FIRMWARE = "1.1.1"          # = version annoncée par le firmware IDENTITY_SD8
TUNNEL = 1                          # = TUNNEL_VERSION de devices/sd8/driver.c
# Versions des services annoncées par le firmware (fw/sg.c).
NOEUDS = [(0, "1.5"), (1, "1.16"), (2, "1.17"), (4, "1.6"), (6, "1.7"), (9, "1.4"), (10, "1.2"), (16, "1.1")]
BUNDLE = "SD8 Control.bundle"


def wfi(version, image):
    noeuds = "".join(f'<node number="{n}" version="{v}"/>\n' for n, v in NOEUDS)
    tete = (
        '<package version="1.0">\n<index>\n'
        f'<item crc32="{zlib.crc32(image):08X}">{len(image)}</item>\n'
        '</index>\n<meta-data version="1.1">\n<comment version="1.0.0.0"/>\n'
        f'<protocol-version>\n{noeuds}</protocol-version>\n'
        '<device-list>\n<device description="SD8 ">\n'
        f'<vendor_id value="{VENDEUR}"/>\n<device_id value="{APPAREIL}"/>\n'
        f'<bank value="program"/>\n<version value="{version}"/>\n'
        '<fpga_micro_protocol_version value="0"/>\n'
        f'<fpga_tunnel_protocol_version value="{TUNNEL}"/>\n'
        '<header path="SD8/Firmware/Prog.yml"/>\n<image path="SD8.bin"/>\n'
        '</device>\n</device-list>\n</meta-data>\n</package>'
    )
    return tete.encode("ascii") + b"\n\0" + image


def fichiers(dll, icone, image, version):
    f = {
        "Contents/Win64/SD8 Control.dll": dll,
        "Contents/Wfis/SD8.wfi": wfi(version, image),
        "Contents/Resources/VDID/1000": f"{VENDEUR},{APPAREIL}\n".encode(),
        "Contents/Resources/IOM_VERSION/1000": VERSION_MODULE.encode(),
        "Contents/Resources/APPINFO/AppInfoSD8.yaml": b"assignment_priority: 300.2300.80\n",
        "Contents/Resources/extensions.txt": b"PNG_ .png\nPresets .xml\n",
        "Contents/Resources/Presets/DefaultPreset.xml": (
            "common:\n  vendor_id: %d\n  device_id: %d\n  preferred_major_clock_source: 0\n"
            "  preferred_minor_clock_source: 1\n  sample_rate: 48000\n" % (VENDEUR, APPAREIL)).encode(),
        "Contents/Resources/REFLASH/IOBoxSendDelay.xml": (
            '<?xml version="1.0" standalone="yes"?>\n<SendBlockDelays>\n'
            f'\t<{VENDEUR}>\n\t\t<{APPAREIL}>0</{APPAREIL}>\n\t</{VENDEUR}>\n</SendBlockDelays>\n').encode(),
    }
    if icone:
        f["Contents/Resources/PNG_/sd8_inventory_icon.png"] = icone
    return f


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dll", required=True)
    p.add_argument("--icone", help="PNG de l'inventaire (facultatif)")
    p.add_argument("--image", help="image du .wfi (par défaut 4 Ko vides : aucune mise à jour possible)")
    p.add_argument("--version", default=VERSION_FIRMWARE)
    p.add_argument("--sortie", default="build")
    a = p.parse_args()
    image = pathlib.Path(a.image).read_bytes() if a.image else b"\xff" * 4096
    icone = pathlib.Path(a.icone).read_bytes() if a.icone else None
    f = fichiers(pathlib.Path(a.dll).read_bytes(), icone, image, a.version)
    sortie = pathlib.Path(a.sortie)
    paquet = bytearray()
    for chemin, contenu in f.items():
        dest = sortie / "bundle" / BUNDLE / chemin
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(contenu)
        c = chemin.replace("/", "\\").encode("utf-8")
        paquet += struct.pack("<I", len(c)) + c + struct.pack("<I", len(contenu)) + contenu
    paquet += struct.pack("<I", 0)
    (sortie / "sd8_paquet.bin").write_bytes(paquet)
    print(f"{len(f)} fichiers, paquet de {len(paquet)} octets, .wfi version {a.version}")


if __name__ == "__main__":
    main()
