#!/usr/bin/env python3
"""Bundle du module SD8 Control (ou S16 Control) et paquet pour l'installateur.

    python3 make_bundle.py --dll build/sd8_natif.dll --icone build/sd8_icone.png --sortie build
    python3 make_bundle.py --appareil s16 --dll build/s16/s16_natif.dll --icone s16.png --sortie build/s16

Produit (SD8 ; mêmes noms avec S16) :
  build/bundle/SD8 Control.bundle/  arborescence telle qu'installée dans
                                    %ProgramData%\\Waves Audio\\SoundGrid IO Modules
  build/sd8_paquet.bin              mêmes fichiers, concaténés pour setup.c :
                                    (u32 longueur, chemin UTF-8, u32 longueur, contenu)...,
                                    puis u32 0

Le .wfi suit le format lu par LV1 : en-tête XML, puis
« \\n\\0 », puis l'image ; CRC32 standard de l'image dans l'en-tête. Versions et
identité : docs/protocols/soundgrid/sd8-tunnel.md et s16-tunnel.md. Elles doivent rester égales à celles du
firmware (version annoncée) et de devices/<appareil>/driver.c (VENDEUR, APPAREIL, TUNNEL_VERSION), sinon
LV1 proposera une mise à jour ou ignorera le module.
"""
import argparse
import pathlib
import struct
import zlib

VENDEUR = 11
# Par appareil : (numéro d'appareil, version du module, version annoncée par le firmware, version du
# tunnel) = APPAREIL, VERSION_MODULE et TUNNEL_VERSION de devices/<appareil>/driver.c. Les valeurs
# du S16 sont une proposition : aucun firmware ne les annonce encore.
APPAREILS = {
    "sd8": (216, "1.1.1.0", "1.1.1", 1),
    "s16": (217, "1.0.0.0", "1.1.1", 1),
}
# Versions des services annoncées par le firmware (fw/sg.c).
NOEUDS = [(0, "1.5"), (1, "1.16"), (2, "1.17"), (4, "1.6"), (6, "1.7"), (9, "1.4"), (10, "1.2"), (16, "1.1")]


def wfi(nom, version, image):
    appareil, _, _, tunnel = APPAREILS[nom.lower()]
    noeuds = "".join(f'<node number="{n}" version="{v}"/>\n' for n, v in NOEUDS)
    tete = (
        '<package version="1.0">\n<index>\n'
        f'<item crc32="{zlib.crc32(image):08X}">{len(image)}</item>\n'
        '</index>\n<meta-data version="1.1">\n<comment version="1.0.0.0"/>\n'
        f'<protocol-version>\n{noeuds}</protocol-version>\n'
        f'<device-list>\n<device description="{nom} ">\n'
        f'<vendor_id value="{VENDEUR}"/>\n<device_id value="{appareil}"/>\n'
        f'<bank value="program"/>\n<version value="{version}"/>\n'
        '<fpga_micro_protocol_version value="0"/>\n'
        f'<fpga_tunnel_protocol_version value="{tunnel}"/>\n'
        f'<header path="{nom}/Firmware/Prog.yml"/>\n<image path="{nom}.bin"/>\n'
        '</device>\n</device-list>\n</meta-data>\n</package>'
    )
    return tete.encode("ascii") + b"\n\0" + image


def fichiers(nom, dll, icone, image, version):
    appareil, version_module, _, _ = APPAREILS[nom.lower()]
    f = {
        f"Contents/Win64/{nom} Control.dll": dll,
        f"Contents/Wfis/{nom}.wfi": wfi(nom, version, image),
        "Contents/Resources/VDID/1000": f"{VENDEUR},{appareil}\n".encode(),
        "Contents/Resources/IOM_VERSION/1000": version_module.encode(),
        f"Contents/Resources/APPINFO/AppInfo{nom}.yaml": b"assignment_priority: 300.2300.80\n",
        "Contents/Resources/extensions.txt": b"PNG_ .png\nPresets .xml\n",
        "Contents/Resources/Presets/DefaultPreset.xml": (
            "common:\n  vendor_id: %d\n  device_id: %d\n  preferred_major_clock_source: 0\n"
            "  preferred_minor_clock_source: 1\n  sample_rate: 48000\n" % (VENDEUR, appareil)).encode(),
        "Contents/Resources/REFLASH/IOBoxSendDelay.xml": (
            '<?xml version="1.0" standalone="yes"?>\n<SendBlockDelays>\n'
            f'\t<{VENDEUR}>\n\t\t<{appareil}>0</{appareil}>\n\t</{VENDEUR}>\n</SendBlockDelays>\n').encode(),
    }
    if icone:
        f[f"Contents/Resources/PNG_/{nom.lower()}_inventory_icon.png"] = icone
    return f


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--appareil", choices=APPAREILS, default="sd8")
    p.add_argument("--dll", required=True)
    p.add_argument("--icone", help="PNG de l'inventaire (facultatif)")
    p.add_argument("--image", help="image du .wfi (par défaut 4 Ko vides : aucune mise à jour possible)")
    p.add_argument("--version", help="version du .wfi (par défaut celle que le firmware annonce)")
    p.add_argument("--sortie", default="build")
    a = p.parse_args()
    nom, version = a.appareil.upper(), a.version or APPAREILS[a.appareil][2]
    image = pathlib.Path(a.image).read_bytes() if a.image else b"\xff" * 4096
    icone = pathlib.Path(a.icone).read_bytes() if a.icone else None
    f = fichiers(nom, pathlib.Path(a.dll).read_bytes(), icone, image, version)
    sortie = pathlib.Path(a.sortie)
    paquet = bytearray()
    for chemin, contenu in f.items():
        dest = sortie / "bundle" / f"{nom} Control.bundle" / chemin
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(contenu)
        c = chemin.replace("/", "\\").encode("utf-8")
        paquet += struct.pack("<I", len(c)) + c + struct.pack("<I", len(contenu)) + contenu
    paquet += struct.pack("<I", 0)
    (sortie / f"{a.appareil}_paquet.bin").write_bytes(paquet)
    print(f"{len(f)} fichiers, paquet de {len(paquet)} octets, .wfi version {version}")


if __name__ == "__main__":
    main()
