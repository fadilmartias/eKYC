"""Synthetic OCR output for a KTP and a SIM. Geometry copies what the real OCR returned on photographed cards;
the person is invented (NIK 3171011503900002 = Jakarta, 15-03-1990, male)."""

from __future__ import annotations

from app.domain.id_card import TextLine

NIK = "3171011503900002"


def _lines(rows: list[tuple[str, int, int, int, int]]) -> list[TextLine]:
    return [TextLine(text, x0, y0, x1, y1, 0.99) for text, x0, y0, x1, y1 in rows]


def business_card_lines() -> list[TextLine]:
    """Portrait card laid out like a photographed one; the person and company are invented."""
    return _lines(
        [
            ("AGRICULTURE", 124, 106, 514, 197),  # logo wording above the name
            ("Rina Wijaya", 119, 384, 557, 475),  # biggest type on the card
            ("Marketing Manager", 126, 495, 600, 557),
            ("+62 812 5550 0199", 182, 636, 508, 679),
            ("rina @ contoh-maju.co.id", 183, 694, 735, 747),  # OCR spaced the @
            ("PT Contoh Maju Abadi", 129, 815, 724, 853),
            ("Ruko Mawar No 3, JI. Merdeka Raya", 131, 864, 593, 887),  # OCR read "Jl." as "JI."
            ("No.9, RT.01, Cibubur, Kec. Ciracas, Kota Jakarta Timur, DKI Jakarta", 128, 884, 849, 915),
            ("13720", 130, 911, 191, 936),
        ]
    )


def ktp_lines(nik: str = NIK, birth: str = "JAKARTA, 15-03-1990") -> list[TextLine]:
    return _lines(
        [
            ("PROVINSI DKI JAKARTA", 850, 62, 1405, 138),
            ("KOTA JAKARTA PUSAT", 786, 135, 1468, 214),
            ("NIK", 39, 237, 233, 329),
            (nik, 531, 240, 1500, 329),
            ("Nama", 41, 372, 225, 444),
            (":BUDISANTOSO", 558, 373, 1136, 440),  # the tight KTP font often loses the space
            ("Tempat/TgILahir", 41, 435, 522, 512),
            (birth, 555, 438, 1310, 505),
            ("Jenis kelamin", 44, 501, 424, 567),
            (":LAKI-LAKI", 556, 505, 880, 564),
            ("Gol. Darah :O", 1085, 503, 1483, 572),
            ("Alamat", 48, 565, 258, 629),
            (":JL. MERDEKA NO. 1", 554, 565, 1146, 630),
            ("RT/RW", 174, 627, 393, 691),
            (":001/002", 558, 633, 816, 690),
            ("Kel/Desa", 174, 690, 439, 758),
            ("GAMBIR", 578, 693, 1282, 757),
            ("Kecamatan", 175, 757, 503, 822),
            ("GAMBIR", 581, 758, 1145, 820),
            ("Agama", 41, 817, 252, 889),
            (":ISLAM", 558, 822, 780, 882),
            ("Status Perkawinan:BELUMKAWIN", 43, 881, 1022, 948),
            ("Pekerjaan", 39, 942, 335, 1019),
            (":PELAJAR/MAHASISWA", 559, 947, 1276, 1011),
            ("Kewarganegaraan:WNI", 37, 1002, 725, 1083),
            ("26-03-2020", 1767, 1022, 1985, 1067),  # issue date under the photo, not an expiry
            ("Berlaku Hingga", 37, 1061, 476, 1152),
            ("SEUMUR HIDUP", 582, 1073, 1071, 1139),
        ]
    )


def sim_lines(license_class: str = "A", nik: str = NIK, birth: str = "JAKARTA, 15-03-1990") -> list[TextLine]:
    return _lines(
        [
            ("INDONESIA", 664, 102, 1630, 287),
            ("DRIVING LICENSE", 1770, 197, 2461, 272),
            ("SURAT IZIN MENGEMUDI", 687, 280, 1624, 358),
            (license_class, 2165, 312, 2358, 520),
            (nik, 711, 423, 1597, 520),
            ("Nama/Name", 722, 559, 976, 605),
            ("BUDI SANTOSO", 716, 618, 1419, 690),
            ("Mobil Penumpang Pribadi", 2012, 700, 2555, 753),
            ("Tempat, Tgl Lahir/Place, Date of Birth", 722, 714, 1513, 766),
            ("Passenger car/Personal goods", 1968, 750, 2615, 803),
            (birth, 716, 776, 1635, 851),
            ("Gol Darah/Blood type", 724, 870, 1179, 928),
            ("Jenis Kelamin/Sex", 1466, 874, 1856, 924),
            ("B", 722, 935, 786, 1003),  # blood type B must not be read as licence class B
            ("PRIA", 1463, 931, 1663, 1013),
            ("Alamat/Address", 724, 1032, 1060, 1080),
            ("JL. MERDEKA NO. 1", 718, 1091, 1347, 1157),
            ("GAMBIR", 720, 1172, 1341, 1234),
            ("JAKARTA PUSAT", 720, 1247, 1345, 1313),
            ("Pekerjaan/Occupation", 723, 1332, 1192, 1387),
            ("PELAJAR/MAHASISWA", 719, 1391, 1054, 1468),
            ("Diterbitkan Oleh/Issued By", 723, 1486, 1288, 1546),
            ("POLRES JAKARTA PUSAT", 720, 1552, 1636, 1623),
            ("27-12-2029", 2091, 1552, 2491, 1623),
        ]
    )
